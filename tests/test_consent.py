"""Tests for the consent gate (#1): issue, settle, refuse, expire and record."""

from __future__ import annotations

import pytest

from consent_signup.consent import (
    ACTION_TTL_SECONDS,
    ActionKind,
    ConsentError,
    ConsentGate,
)
from consent_signup.state import Run, RunState


class FakeClock:
    """A clock a test can move without sleeping."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def tick(self, seconds: float) -> None:
        self.now += seconds


def started() -> Run:
    run = Run()
    run.start()
    return run


def test_ask_binds_one_run_one_step_one_kind() -> None:
    clock = FakeClock()
    gate = ConsentGate(clock=clock)
    run = started()

    action = gate.ask(run=run, step="email", kind=ActionKind.CONTINUE)

    assert action.run_id == run.run_id
    assert action.step == "email"
    assert action.kind is ActionKind.CONTINUE
    assert action.expires_at - action.issued_at == pytest.approx(ACTION_TTL_SECONDS)
    assert len(action.token) >= 16


def test_a_confirmation_grants_once_and_a_second_use_is_replayed() -> None:
    gate = ConsentGate(clock=FakeClock())
    run = started()
    action = gate.ask(run=run, step="email", kind=ActionKind.CONTINUE)

    first = gate.confirm(action, run=run, step="email", kind=ActionKind.CONTINUE)
    second = gate.confirm(action, run=run, step="email", kind=ActionKind.CONTINUE)

    assert first.granted is True
    assert first.code == ""
    assert second.granted is False
    assert second.code == "E-CONSENT-REPLAYED"


def test_a_stale_confirmation_never_grants() -> None:
    clock = FakeClock()
    gate = ConsentGate(clock=clock)
    run = started()
    action = gate.ask(run=run, step="email", kind=ActionKind.CONTINUE)

    clock.tick(ACTION_TTL_SECONDS + 1)

    outcome = gate.confirm(action, run=run, step="email", kind=ActionKind.CONTINUE)

    assert outcome.granted is False
    assert outcome.code == "E-CONSENT-STALE"
    assert outcome.message == "The confirmation you were asked for has timed out."


def test_exactly_at_the_time_to_live_is_still_valid() -> None:
    clock = FakeClock()
    gate = ConsentGate(clock=clock)
    run = started()
    action = gate.ask(run=run, step="email", kind=ActionKind.CONTINUE)

    clock.tick(ACTION_TTL_SECONDS)

    assert gate.confirm(action, run=run, step="email", kind=ActionKind.CONTINUE).granted


def test_an_unknown_token_is_refused() -> None:
    gate = ConsentGate(clock=FakeClock())
    run = started()
    real = gate.ask(run=run, step="email", kind=ActionKind.CONTINUE)
    forged = type(real)(
        token="not-a-real-token",
        run_id=run.run_id,
        step="email",
        kind=ActionKind.CONTINUE,
        issued_at=0.0,
        expires_at=1e12,
        epoch=0,
    )

    outcome = gate.confirm(forged, run=run, step="email", kind=ActionKind.CONTINUE)

    assert outcome.granted is False
    assert outcome.code == "E-CONSENT-UNKNOWN"


def test_a_missing_action_is_required_not_silent() -> None:
    gate = ConsentGate(clock=FakeClock())
    run = started()

    outcome = gate.confirm(None, run=run, step="email", kind=ActionKind.CONTINUE)

    assert outcome.granted is False
    assert outcome.code == "E-CONSENT-REQUIRED"


def test_a_confirmation_cannot_be_replayed_for_the_next_step() -> None:
    gate = ConsentGate(clock=FakeClock())
    run = started()
    action = gate.ask(run=run, step="email", kind=ActionKind.CONTINUE)

    run.advance()

    outcome = gate.confirm(action, run=run, step="captcha", kind=ActionKind.CONTINUE)

    assert outcome.granted is False
    assert outcome.code == "E-CONSENT-MISMATCH"


def test_a_confirmation_belongs_to_one_run_only() -> None:
    gate = ConsentGate(clock=FakeClock())
    mine = started()
    other = started()
    action = gate.ask(run=mine, step="email", kind=ActionKind.CONTINUE)

    outcome = gate.confirm(action, run=other, step="email", kind=ActionKind.CONTINUE)

    assert outcome.granted is False
    assert outcome.code == "E-CONSENT-MISMATCH"


def test_a_skip_confirmation_cannot_authorise_a_submit() -> None:
    gate = ConsentGate(clock=FakeClock())
    run = started()
    action = gate.ask(run=run, step="email", kind=ActionKind.SKIP)

    outcome = gate.confirm(action, run=run, step="email", kind=ActionKind.SUBMIT)

    assert outcome.granted is False
    assert outcome.code == "E-CONSENT-MISMATCH"


def test_declining_is_recorded_and_is_not_a_timeout() -> None:
    clock = FakeClock()
    gate = ConsentGate(clock=clock)
    run = started()
    declined = gate.ask(run=run, step="email", kind=ActionKind.CONTINUE)
    timed_out = gate.ask(run=run, step="email", kind=ActionKind.CONTINUE)

    gate.refuse(declined, run=run, step="email", kind=ActionKind.CONTINUE)

    clock.tick(ACTION_TTL_SECONDS + 5)
    gate.confirm(timed_out, run=run, step="email", kind=ActionKind.CONTINUE)

    assert [item.code for item in gate.declined()] == ["E-CONSENT-DECLINED"]
    assert [item.code for item in gate.expired()] == ["E-CONSENT-STALE"]
    assert len(gate.history) == 2


def test_a_blur_closes_the_gate_and_invalidates_what_was_in_flight() -> None:
    gate = ConsentGate(clock=FakeClock())
    run = started()
    in_flight = gate.ask(run=run, step="email", kind=ActionKind.CONTINUE)

    gate.blur()

    while_blurred = gate.confirm(in_flight, run=run, step="email", kind=ActionKind.CONTINUE)
    assert while_blurred.code == "E-CONSENT-UNFOCUSED"

    gate.focus()

    after_focus = gate.confirm(in_flight, run=run, step="email", kind=ActionKind.CONTINUE)
    assert after_focus.code == "E-CONSENT-UNFOCUSED"

    fresh = gate.ask(run=run, step="email", kind=ActionKind.CONTINUE)
    assert gate.confirm(fresh, run=run, step="email", kind=ActionKind.CONTINUE).granted


def test_require_raises_with_the_same_outcome() -> None:
    gate = ConsentGate(clock=FakeClock())
    run = started()

    with pytest.raises(ConsentError) as exc:
        gate.require(None, run=run, step="email", kind=ActionKind.CONTINUE)

    assert exc.value.outcome.code == "E-CONSENT-REQUIRED"
    assert "E-CONSENT-REQUIRED" in str(exc.value)


def test_ask_refuses_a_run_that_is_not_promptable() -> None:
    gate = ConsentGate(clock=FakeClock())
    run = started()
    run.transition(RunState.PAUSED)

    with pytest.raises(ValueError):
        gate.ask(run=run, step="email", kind=ActionKind.CONTINUE)


def test_ask_refuses_a_step_the_run_is_not_on() -> None:
    gate = ConsentGate(clock=FakeClock())
    run = started()

    with pytest.raises(ValueError):
        gate.ask(run=run, step="captcha", kind=ActionKind.CONTINUE)
    with pytest.raises(ValueError):
        gate.ask(run=run, step="nowhere", kind=ActionKind.CONTINUE)


def test_a_non_positive_time_to_live_is_a_programming_error() -> None:
    with pytest.raises(ValueError):
        ConsentGate(ttl=0)


def test_the_history_is_redacted() -> None:
    gate = ConsentGate(clock=FakeClock())
    run = started()
    action = gate.ask(run=run, step="email", kind=ActionKind.CONTINUE)

    record = gate.confirm(action, run=run, step="email", kind=ActionKind.CONTINUE).to_dict()

    assert "token" not in record
    assert record["step"] == "email"
    assert record["granted"] is True
