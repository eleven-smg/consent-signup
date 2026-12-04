"""Tests for the warm-up planner (#64): caps, ramp, rest days and jitter."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from consent_signup.warmup.cli import main as warmup_main
from consent_signup.warmup.planner import (
    ACTION_CEILING,
    FOLLOW_CEILING,
    LIKE_CEILING,
    WarmupError,
    WarmupRequest,
    plan,
    ratio_for,
    render_plan,
)


def test_zero_days_skips_warmup() -> None:
    built = plan(WarmupRequest(days=0))

    assert built.days == ()
    assert "warm-up skipped" in render_plan(built)


def test_day_one_is_at_most_twenty_percent_on_steady() -> None:
    built = plan(WarmupRequest(days=14))

    first = built.days[0]
    assert first.follows <= FOLLOW_CEILING * 0.2
    assert first.likes <= LIKE_CEILING * 0.2


def test_no_day_exceeds_the_session_ceilings() -> None:
    for seed in range(25):
        for curve in ("gentle", "steady", "assertive"):
            built = plan(WarmupRequest(days=14, seed=seed, curve=curve))
            for day in built.days:
                assert day.follows <= FOLLOW_CEILING
                assert day.likes <= LIKE_CEILING
                assert day.actions <= ACTION_CEILING
                assert day.follows + day.likes == day.actions


def test_assertive_reaches_the_ceiling_sooner_than_gentle() -> None:
    gentle = plan(WarmupRequest(days=14, curve="gentle"))
    assertive = plan(WarmupRequest(days=14, curve="assertive"))

    assert assertive.days[2].actions == FOLLOW_CEILING + LIKE_CEILING
    assert gentle.days[2].actions < FOLLOW_CEILING + LIKE_CEILING
    assert gentle.days[3].actions < FOLLOW_CEILING + LIKE_CEILING


def test_rest_days_have_zero_actions_and_are_kept() -> None:
    built = plan(WarmupRequest(days=7, rest_days=(3, 7)))

    assert built.days[2].rest is True
    assert built.days[2].actions == 0
    assert built.days[2].slots == ()
    assert built.days[6].rest is True
    assert len(built.days) == 7


def test_accounts_get_identical_counts_but_different_jitter() -> None:
    built = plan(WarmupRequest(days=5, accounts=3, seed=7))
    single = plan(WarmupRequest(days=5, seed=7))

    assert [(day.follows, day.likes) for day in built.days] == [
        (day.follows, day.likes) for day in single.days
    ]
    assert built.accounts[0].slots != built.accounts[1].slots


def test_a_ceiling_above_the_session_limit_is_refused() -> None:
    with pytest.raises(WarmupError) as exc:
        WarmupRequest(follows_per_day=FOLLOW_CEILING + 1)
    assert exc.value.code == "E-WARMUP-LIMIT"
    assert str(FOLLOW_CEILING) in str(exc.value)

    with pytest.raises(WarmupError) as exc:
        WarmupRequest(likes_per_day=LIKE_CEILING + 1)
    assert exc.value.code == "E-WARMUP-LIMIT"

    with pytest.raises(WarmupError) as exc:
        WarmupRequest(actions_per_day=ACTION_CEILING + 1)
    assert exc.value.code == "E-WARMUP-LIMIT"


def test_follows_plus_likes_may_not_exceed_the_action_budget() -> None:
    with pytest.raises(WarmupError) as exc:
        WarmupRequest(follows_per_day=20, likes_per_day=50, actions_per_day=60)
    assert exc.value.code == "E-WARMUP-LIMIT"


def test_bad_inputs_are_typed() -> None:
    with pytest.raises(WarmupError):
        WarmupRequest(days=-1)
    with pytest.raises(WarmupError):
        WarmupRequest(accounts=0)
    with pytest.raises(WarmupError):
        WarmupRequest(curve="turbo")
    with pytest.raises(WarmupError):
        WarmupRequest(active_hours=(22, 9))
    with pytest.raises(WarmupError):
        WarmupRequest(days=7, rest_days=(8,))


def test_ratio_is_monotonic_and_bounded() -> None:
    values = [ratio_for(day, 14, "steady") for day in range(1, 15)]

    assert values[0] == pytest.approx(0.2)
    assert values == sorted(values)
    assert values[-1] == pytest.approx(1.0)


def test_render_prints_one_row_per_day() -> None:
    text = render_plan(plan(WarmupRequest(days=3)))

    assert "warm-up plan: 3 day(s)" in text
    assert "ceilings: 20 follows, 50 likes, 75 actions/day" in text
    assert (
        len([line for line in text.splitlines() if line.strip().startswith(("1 ", "2 ", "3 "))])
        == 3
    )


def test_cli_plan_prints_a_table(capsys: pytest.CaptureFixture[str]) -> None:
    assert warmup_main(["plan", "--days", "3", "--accounts", "2"]) == 0
    out = capsys.readouterr().out
    assert "warm-up plan: 3 day(s), 2 account(s), steady" in out
    assert "other accounts use the same counts" in out


def test_cli_plan_writes_json_and_show_reprints_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    destination = tmp_path / "plan.json"
    assert warmup_main(["plan", "--days", "2", "--out", str(destination)]) == 0
    capsys.readouterr()

    payload = json.loads(destination.read_text(encoding="utf-8"))
    assert payload["request"]["days"] == 2
    assert len(payload["days"]) == 2

    assert warmup_main(["show", str(destination)]) == 0
    assert "warm-up plan: 2 day(s)" in capsys.readouterr().out


def test_cli_refuses_an_over_limit_plan(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert warmup_main(["plan", "--follows-per-day", "21"]) == 3
    assert "E-WARMUP-LIMIT" in capsys.readouterr().err


def test_cli_show_missing_plan_is_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert warmup_main(["show", str(tmp_path / "none.json")]) == 2
    assert "no such plan" in capsys.readouterr().err
