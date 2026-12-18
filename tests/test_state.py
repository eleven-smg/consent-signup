"""Tests for the run state machine (``SPEC.md`` section 3)."""

from __future__ import annotations

import pytest

from consent_signup.state import STEPS, Run, RunState, TransitionError


def test_starts_idle_with_no_step() -> None:
    run = Run()
    assert run.state is RunState.IDLE
    assert run.step is None
    assert run.completed == []


def test_start_enters_first_step() -> None:
    run = Run()
    assert run.start() == STEPS[0]
    assert run.state is RunState.RUNNING


def test_the_step_order_matches_the_recorded_signup_flow() -> None:
    assert STEPS == (
        "email",
        "captcha",
        "verify",
        "birthday",
        "signup",
        "profile",
        "notifications",
        "review",
    )


def test_full_walk_completes_every_step() -> None:
    run = Run()
    run.start()
    for _ in STEPS:
        run.advance()

    assert run.state is RunState.DONE
    assert run.completed == list(STEPS)
    assert run.step is None


def test_pause_and_resume_are_recorded() -> None:
    run = Run()
    run.start()
    run.transition(RunState.PAUSED)
    run.transition(RunState.RUNNING)

    assert [entry["to"] for entry in run.history] == ["running", "paused", "running"]
    assert all(entry["at"] for entry in run.history)


def test_takeover_round_trip() -> None:
    run = Run()
    run.start()
    run.transition(RunState.TAKEOVER)
    run.transition(RunState.RUNNING)
    assert run.state is RunState.RUNNING


def test_illegal_transition_raises() -> None:
    run = Run()
    with pytest.raises(TransitionError):
        run.transition(RunState.DONE)


def test_cannot_start_twice() -> None:
    run = Run()
    run.start()
    with pytest.raises(TransitionError):
        run.start()


def test_cannot_advance_while_paused() -> None:
    run = Run()
    run.start()
    run.transition(RunState.PAUSED)
    with pytest.raises(TransitionError):
        run.advance()


def test_failed_is_terminal_until_reset() -> None:
    run = Run()
    run.start()
    run.transition(RunState.FAILED)
    with pytest.raises(TransitionError):
        run.transition(RunState.RUNNING)

    run.transition(RunState.IDLE)
    assert run.state is RunState.IDLE


def test_checkpoint_round_trip() -> None:
    run = Run()
    run.start()
    run.advance()

    restored = Run.from_checkpoint(run.to_checkpoint())
    assert restored.run_id == run.run_id
    assert restored.state is run.state
    assert restored.step == run.step
    assert restored.completed == run.completed


def test_checkpoint_rejects_unknown_schema() -> None:
    with pytest.raises(ValueError, match="unsupported checkpoint schema"):
        Run.from_checkpoint({"schema": 99})


def test_checkpoint_rejects_unknown_step() -> None:
    data = Run().to_checkpoint()
    data["completed"] = ["not-a-step"]
    with pytest.raises(ValueError):
        Run.from_checkpoint(data)


def test_checkpoint_never_contains_credentials() -> None:
    """A checkpoint is public-by-accident; it must not carry replayable values."""
    run = Run()
    run.start()
    blob = str(run.to_checkpoint()).lower()
    for banned in ("password", "otp", "auth_token", "cookie", "bearer"):
        assert banned not in blob


def test_a_stale_confirmation_cannot_move_a_step() -> None:
    """The refusal paths from ``docs/CONSENT.md``: a stale action leaves the run where it was."""
    from consent_signup.consent import ACTION_TTL_SECONDS, ActionKind, ConsentGate

    now = [1000.0]
    gate = ConsentGate(clock=lambda: now[0])
    run = Run()
    run.start()
    step = run.step or ""
    action = gate.ask(run=run, step=step, kind=ActionKind.CONTINUE)

    now[0] += ACTION_TTL_SECONDS + 1
    outcome = gate.confirm(action, run=run, step=step, kind=ActionKind.CONTINUE)

    assert outcome.code == "E-CONSENT-STALE"
    assert run.step == STEPS[0]
    assert run.completed == []


def test_a_declined_step_is_not_a_timeout() -> None:
    from consent_signup.consent import ActionKind, ConsentGate

    gate = ConsentGate(clock=lambda: 1000.0)
    run = Run()
    run.start()
    step = run.step or ""
    action = gate.ask(run=run, step=step, kind=ActionKind.CONTINUE)

    outcome = gate.refuse(action, run=run, step=step, kind=ActionKind.CONTINUE)

    assert outcome.code == "E-CONSENT-DECLINED"
    assert run.state is RunState.RUNNING
    assert gate.declined() and not gate.expired()
