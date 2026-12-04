"""Tests for the warm-up runner core (#65): resume, pause and budget enforcement."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from consent_signup.warmup.cli import main as warmup_main
from consent_signup.warmup.planner import AccountPlan, DayPlan, WarmupPlan, WarmupRequest
from consent_signup.warmup.runner import (
    E_WARMUP_BUDGET,
    E_WARMUP_PLAN_CHANGED,
    E_WARMUP_STATE,
    ActionResult,
    RunnerError,
    SlotRequest,
    clean_account_id,
    peek,
    plan_hash,
    resume,
    spend,
    state_path,
    status,
)


def three_slot_plan(seed: int = 0) -> WarmupPlan:
    request = WarmupRequest(
        days=1,
        seed=seed,
        follows_per_day=3,
        likes_per_day=3,
        actions_per_day=6,
    )
    day = DayPlan(
        day=1,
        follows=3,
        likes=3,
        actions=6,
        browse_minutes=9,
        rest=False,
        slots=("09:00", "10:00", "11:00"),
    )
    account = AccountPlan(index=0, slots=(("09:00", "10:00", "11:00"),))
    return WarmupPlan(request=request, days=(day,), accounts=(account,))


class FakeExecutor:
    def __init__(self, blocked_at: int | None = None) -> None:
        self.calls: list[SlotRequest] = []
        self.blocked_at = blocked_at

    def __call__(self, request: SlotRequest) -> ActionResult:
        self.calls.append(request)
        if self.blocked_at == len(self.calls):
            return ActionResult(follows=1, likes=1, blocked=True, reason="challenge")
        return ActionResult(follows=1, likes=1)


def test_three_slots_run_and_stop(tmp_path: Path) -> None:
    executor = FakeExecutor()

    result = spend(three_slot_plan(), "acct-1", executor, data_dir=tmp_path)

    assert result.executed == 3
    assert result.follows == 3
    assert result.likes == 3
    assert result.done is True
    assert [call.slot for call in executor.calls] == ["09:00", "10:00", "11:00"]
    assert [call.actions_left for call in executor.calls] == [6, 4, 2]


def test_a_restart_resumes_at_the_next_slot(tmp_path: Path) -> None:
    first = spend(three_slot_plan(), "acct-1", FakeExecutor(), data_dir=tmp_path, max_slots=1)
    assert first.executed == 1

    second_executor = FakeExecutor()
    second = spend(three_slot_plan(), "acct-1", second_executor, data_dir=tmp_path)

    assert second.executed == 2
    assert [call.slot for call in second_executor.calls] == ["10:00", "11:00"]
    assert second.done is True


def test_a_changed_plan_is_refused(tmp_path: Path) -> None:
    spend(three_slot_plan(), "acct-1", FakeExecutor(), data_dir=tmp_path, max_slots=1)

    with pytest.raises(RunnerError) as exc:
        spend(three_slot_plan(seed=1), "acct-1", FakeExecutor(), data_dir=tmp_path)

    assert exc.value.code == E_WARMUP_PLAN_CHANGED


def test_a_challenge_pauses_and_is_not_retried(tmp_path: Path) -> None:
    executor = FakeExecutor(blocked_at=2)
    result = spend(three_slot_plan(), "acct-1", executor, data_dir=tmp_path)

    assert result.paused is True
    assert result.pause_reason == "challenge"
    assert len(executor.calls) == 2

    never = FakeExecutor()
    paused = spend(three_slot_plan(), "acct-1", never, data_dir=tmp_path)
    assert paused.paused is True
    assert never.calls == []

    state = resume(three_slot_plan(), "acct-1", data_dir=tmp_path)
    assert state.paused is False

    third = FakeExecutor()
    finished = spend(three_slot_plan(), "acct-1", third, data_dir=tmp_path)
    assert [call.slot for call in third.calls] == ["11:00"]
    assert finished.done is True


def test_a_tampered_state_cannot_exceed_the_budget(tmp_path: Path) -> None:
    spend(three_slot_plan(), "acct-1", FakeExecutor(), data_dir=tmp_path, max_slots=1)
    path = state_path(tmp_path, "acct-1")
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["actions_today"] = 99
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(RunnerError) as exc:
        spend(three_slot_plan(), "acct-1", FakeExecutor(), data_dir=tmp_path)

    assert exc.value.code == E_WARMUP_BUDGET


def test_an_adapter_cannot_spend_past_the_remaining_budget(tmp_path: Path) -> None:
    def greedy(request: SlotRequest) -> ActionResult:
        return ActionResult(follows=request.follows_left + 1, likes=0)

    with pytest.raises(RunnerError) as exc:
        spend(three_slot_plan(), "acct-1", greedy, data_dir=tmp_path)
    assert exc.value.code == E_WARMUP_BUDGET


def test_a_corrupt_state_is_not_a_fresh_start(tmp_path: Path) -> None:
    path = state_path(tmp_path, "acct-1")
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(RunnerError) as exc:
        spend(three_slot_plan(), "acct-1", FakeExecutor(), data_dir=tmp_path)
    assert exc.value.code == E_WARMUP_STATE


def test_a_bad_account_id_is_refused() -> None:
    with pytest.raises(RunnerError):
        clean_account_id("../escape")


def test_peek_has_no_side_effects(tmp_path: Path) -> None:
    view = peek(three_slot_plan(), "acct-1", data_dir=tmp_path)

    assert view["next_slot"] == "09:00"
    assert view["follows_left"] == 3
    assert view["likes_left"] == 3
    assert view["actions_left"] == 6
    assert not state_path(tmp_path, "acct-1").exists()


def test_peek_advances_over_a_rest_day(tmp_path: Path) -> None:
    request = WarmupRequest(days=2, follows_per_day=2, likes_per_day=2, actions_per_day=4)
    days = (
        DayPlan(day=1, follows=0, likes=0, actions=0, browse_minutes=0, rest=True),
        DayPlan(
            day=2,
            follows=2,
            likes=2,
            actions=4,
            browse_minutes=6,
            rest=False,
            slots=("12:00",),
        ),
    )
    account = AccountPlan(index=0, slots=((), ("12:00",)))
    loaded = WarmupPlan(request=request, days=days, accounts=(account,))

    view = peek(loaded, "acct-1", data_dir=tmp_path)

    assert view["day"] == 2
    assert view["next_slot"] == "12:00"


def test_plan_round_trips_through_json() -> None:
    original = three_slot_plan()

    restored = WarmupPlan.from_dict(original.to_dict())

    assert restored == original
    assert plan_hash(restored) == plan_hash(original)


def test_status_is_none_before_the_first_run(tmp_path: Path) -> None:
    assert status(three_slot_plan(), "acct-1", data_dir=tmp_path) is None


def test_cli_dry_run_prints_the_next_slot(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    destination = tmp_path / "plan.json"
    assert warmup_main(["plan", "--days", "1", "--out", str(destination)]) == 0
    capsys.readouterr()

    assert (
        warmup_main(
            [
                "run",
                "--plan",
                str(destination),
                "--account",
                "acct-1",
                "--data-dir",
                str(tmp_path / "state"),
                "--dry-run",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "next slot" in out
    assert "remaining follows" in out


def test_cli_live_run_refuses_with_the_browser_issue(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    destination = tmp_path / "plan.json"
    warmup_main(["plan", "--days", "1", "--out", str(destination)])
    capsys.readouterr()

    assert (
        warmup_main(
            [
                "run",
                "--plan",
                str(destination),
                "--account",
                "acct-1",
                "--data-dir",
                str(tmp_path / "state"),
            ]
        )
        == 3
    )
    assert "#6/#14" in capsys.readouterr().err


def test_cli_status_and_resume(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    plan_path = tmp_path / "plan.json"
    warmup_main(["plan", "--days", "1", "--out", str(plan_path)])
    capsys.readouterr()
    loaded = WarmupPlan.from_dict(json.loads(plan_path.read_text(encoding="utf-8")))
    data = tmp_path / "state"
    spend(loaded, "acct-1", FakeExecutor(blocked_at=1), data_dir=data)

    assert (
        warmup_main(
            [
                "status",
                "--plan",
                str(plan_path),
                "--account",
                "acct-1",
                "--data-dir",
                str(data),
            ]
        )
        == 0
    )
    assert "paused" in capsys.readouterr().out

    assert (
        warmup_main(
            [
                "resume",
                "--plan",
                str(plan_path),
                "--account",
                "acct-1",
                "--data-dir",
                str(data),
            ]
        )
        == 0
    )
    assert "resumed acct-1" in capsys.readouterr().out
