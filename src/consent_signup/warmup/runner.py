"""Spend a warm-up plan, one account and one slot at a time (#65).

This is the offline half of the runner. It owns the schedule, the state file and the budget
arithmetic; it does not own a browser. The live adapter is wired when the visible browser layer
lands (#6/#14), and until then the CLI refuses a live run and offers ``--dry-run``.

The rules that matter:

* one account per state file, one slot at a time;
* a restart resumes at the next slot and never repeats one;
* a changed plan hash is refused instead of mixing two schedules;
* the runner refuses to spend past the day's budget even if the state file was edited;
* a challenge pauses and is never retried automatically.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .planner import DayPlan, WarmupPlan

E_WARMUP_STATE = "E-WARMUP-STATE"
E_WARMUP_PLAN_CHANGED = "E-WARMUP-PLAN-CHANGED"
E_WARMUP_BUDGET = "E-WARMUP-BUDGET"
E_WARMUP_INVALID = "E-WARMUP-INVALID"

STATE_SCHEMA = 1
ACCOUNT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


class RunnerError(RuntimeError):
    """The plan, the state file or an action result cannot be trusted."""

    code = E_WARMUP_STATE

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code or type(self).code


def clean_account_id(value: str) -> str:
    account = value.strip()
    if not ACCOUNT_PATTERN.match(account):
        raise RunnerError(
            "account id must be 1-64 characters: letters, digits, dot, dash or underscore",
            code=E_WARMUP_INVALID,
        )
    return account


def plan_hash(plan: WarmupPlan) -> str:
    """A stable fingerprint of the whole plan, including the per-account jitter."""
    payload = json.dumps(plan.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def state_path(data_dir: str | Path, account: str) -> Path:
    return Path(data_dir) / f"{clean_account_id(account)}.json"


@dataclass(frozen=True)
class SlotRequest:
    """What the browser adapter is asked to do in one slot."""

    account: str
    day: int
    slot: str
    follows_left: int
    likes_left: int
    actions_left: int
    day_plan: DayPlan


@dataclass(frozen=True)
class ActionResult:
    """What the adapter reports back. It may do less than the slot allows."""

    follows: int = 0
    likes: int = 0
    blocked: bool = False
    reason: str = ""

    def __post_init__(self) -> None:
        if self.follows < 0 or self.likes < 0:
            raise RunnerError("an action result cannot be negative", code=E_WARMUP_INVALID)
        if self.blocked and not self.reason.strip():
            raise RunnerError("a blocked result needs a reason", code=E_WARMUP_INVALID)


Executor = Callable[[SlotRequest], ActionResult]


@dataclass(frozen=True)
class RunnerState:
    """The durable part: where we are, what we spent today, and why we stopped."""

    plan_hash: str
    account: str
    account_index: int
    day: int = 1
    slot_index: int = 0
    follows_today: int = 0
    likes_today: int = 0
    actions_today: int = 0
    paused: bool = False
    pause_reason: str = ""
    updated_at: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": STATE_SCHEMA,
            "plan_hash": self.plan_hash,
            "account": self.account,
            "account_index": self.account_index,
            "day": self.day,
            "slot_index": self.slot_index,
            "follows_today": self.follows_today,
            "likes_today": self.likes_today,
            "actions_today": self.actions_today,
            "paused": self.paused,
            "pause_reason": self.pause_reason,
            "updated_at": self.updated_at.isoformat().replace("+00:00", "Z"),
        }

    @classmethod
    def from_dict(cls, payload: Any) -> RunnerState:
        if not isinstance(payload, dict):
            raise RunnerError("warm-up state must be an object")
        if payload.get("schema") != STATE_SCHEMA:
            raise RunnerError(f"unsupported warm-up state schema: {payload.get('schema')!r}")

        def number(name: str) -> int:
            value = payload.get(name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise RunnerError(f"warm-up state field {name} must be a non-negative integer")
            return value

        account = payload.get("account")
        digest = payload.get("plan_hash")
        if not isinstance(account, str) or not isinstance(digest, str) or not digest:
            raise RunnerError("warm-up state is missing its account or plan hash")
        try:
            clean_account_id(account)
        except RunnerError as exc:
            raise RunnerError(f"warm-up state has an invalid account: {exc}") from exc

        moment = payload.get("updated_at")
        if not isinstance(moment, str):
            raise RunnerError("warm-up state needs an updated_at timestamp")
        try:
            updated = datetime.fromisoformat(moment.replace("Z", "+00:00"))
        except ValueError as exc:
            raise RunnerError("warm-up state has an invalid updated_at timestamp") from exc

        paused = payload.get("paused")
        reason = payload.get("pause_reason", "")
        if not isinstance(paused, bool) or not isinstance(reason, str):
            raise RunnerError("warm-up state has an invalid pause flag or reason")

        state = cls(
            plan_hash=digest,
            account=account,
            account_index=number("account_index"),
            day=number("day"),
            slot_index=number("slot_index"),
            follows_today=number("follows_today"),
            likes_today=number("likes_today"),
            actions_today=number("actions_today"),
            paused=paused,
            pause_reason=reason,
            updated_at=updated,
        )
        if state.day < 1:
            raise RunnerError("warm-up state day must be at least 1")
        return state


@dataclass(frozen=True)
class SpendResult:
    account: str
    day: int
    executed: int
    follows: int
    likes: int
    done: bool
    paused: bool
    pause_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "account": self.account,
            "day": self.day,
            "executed": self.executed,
            "follows": self.follows,
            "likes": self.likes,
            "done": self.done,
            "paused": self.paused,
            "pause_reason": self.pause_reason,
        }


def _atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".warmup-", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def load_state(
    path: Path,
    *,
    plan_digest: str,
    account: str,
    account_index: int,
) -> RunnerState | None:
    """Read a state file, or ``None`` when this account has not started yet."""
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RunnerError(f"{path.name} is not readable JSON: {exc}") from exc
    state = RunnerState.from_dict(payload)
    if state.plan_hash != plan_digest:
        raise RunnerError(
            "the plan changed since this account started; finish the old plan or delete "
            f"{path.name} to start over",
            code=E_WARMUP_PLAN_CHANGED,
        )
    if state.account != account or state.account_index != account_index:
        raise RunnerError(f"{path.name} belongs to a different account or account index")
    return state


def save_state(path: Path, state: RunnerState) -> None:
    _atomic_write(path, state.to_dict())


def _slots_for(plan: WarmupPlan, account_index: int, day_index: int) -> tuple[str, ...]:
    if account_index >= len(plan.accounts):
        raise RunnerError(
            f"the plan has {len(plan.accounts)} account row(s); "
            f"index {account_index} does not exist",
            code=E_WARMUP_INVALID,
        )
    account = plan.accounts[account_index]
    if day_index >= len(account.slots):
        return ()
    return account.slots[day_index]


def _check_against_plan(state: RunnerState, plan: WarmupPlan) -> None:
    if state.day > len(plan.days) + 1:
        raise RunnerError("warm-up state points past the end of the plan")
    if state.day <= len(plan.days):
        day = plan.days[state.day - 1]
        if (
            state.follows_today > day.follows
            or state.likes_today > day.likes
            or state.actions_today > day.actions
        ):
            raise RunnerError(
                f"state says more was spent than day {day.day} allows "
                f"({day.follows} follows, {day.likes} likes, {day.actions} actions); "
                "refusing to continue",
                code=E_WARMUP_BUDGET,
            )
        if state.slot_index > len(_slots_for(plan, state.account_index, state.day - 1)):
            raise RunnerError("warm-up state points past the end of the day's slots")


def _advance_day(state: RunnerState, plan: WarmupPlan) -> RunnerState:
    return replace(
        state,
        day=min(state.day + 1, len(plan.days) + 1),
        slot_index=0,
        follows_today=0,
        likes_today=0,
        actions_today=0,
    )


def _validate_result(result: ActionResult, request: SlotRequest) -> None:
    if result.follows > request.follows_left:
        raise RunnerError(
            f"the adapter tried to follow {result.follows} but only {request.follows_left} remain",
            code=E_WARMUP_BUDGET,
        )
    if result.likes > request.likes_left:
        raise RunnerError(
            f"the adapter tried to like {result.likes} but only {request.likes_left} remain",
            code=E_WARMUP_BUDGET,
        )
    if result.follows + result.likes > request.actions_left:
        raise RunnerError(
            "the adapter tried to spend more actions than the day allows",
            code=E_WARMUP_BUDGET,
        )


def spend(
    plan: WarmupPlan,
    account: str,
    executor: Executor,
    *,
    data_dir: str | Path = "data/warmup",
    account_index: int = 0,
    max_slots: int | None = None,
    now: datetime | None = None,
) -> SpendResult:
    """Run slots until the plan, the budget or a block stops us.

    ``max_slots`` is for tests and for a cautious first run; it is not a second budget.
    """
    account = clean_account_id(account)
    if account_index < 0:
        raise RunnerError("account index cannot be negative", code=E_WARMUP_INVALID)
    if max_slots is not None and max_slots < 1:
        raise RunnerError("max_slots must be at least 1", code=E_WARMUP_INVALID)

    digest = plan_hash(plan)
    path = state_path(data_dir, account)
    state = load_state(path, plan_digest=digest, account=account, account_index=account_index)
    if state is None:
        state = RunnerState(plan_hash=digest, account=account, account_index=account_index)
    _check_against_plan(state, plan)

    if state.paused:
        return SpendResult(
            account=account,
            day=state.day,
            executed=0,
            follows=0,
            likes=0,
            done=False,
            paused=True,
            pause_reason=state.pause_reason,
        )

    moment = now or datetime.now(tz=timezone.utc)
    executed = 0
    follows = 0
    likes = 0

    while state.day <= len(plan.days):
        day = plan.days[state.day - 1]
        slots = _slots_for(plan, state.account_index, state.day - 1)

        if day.rest or not slots or state.slot_index >= len(slots):
            state = _advance_day(state, plan)
            save_state(path, replace(state, updated_at=moment))
            continue

        if state.actions_today >= day.actions:
            state = _advance_day(state, plan)
            save_state(path, replace(state, updated_at=moment))
            continue

        request = SlotRequest(
            account=account,
            day=day.day,
            slot=slots[state.slot_index],
            follows_left=day.follows - state.follows_today,
            likes_left=day.likes - state.likes_today,
            actions_left=day.actions - state.actions_today,
            day_plan=day,
        )
        result = executor(request)
        _validate_result(result, request)

        state = replace(
            state,
            slot_index=state.slot_index + 1,
            follows_today=state.follows_today + result.follows,
            likes_today=state.likes_today + result.likes,
            actions_today=state.actions_today + result.follows + result.likes,
            updated_at=moment,
        )
        if result.blocked:
            state = replace(state, paused=True, pause_reason=result.reason.strip())
        save_state(path, state)

        executed += 1
        follows += result.follows
        likes += result.likes

        if state.paused:
            return SpendResult(
                account=account,
                day=state.day,
                executed=executed,
                follows=follows,
                likes=likes,
                done=False,
                paused=True,
                pause_reason=state.pause_reason,
            )
        if max_slots is not None and executed >= max_slots:
            return SpendResult(
                account=account,
                day=state.day,
                executed=executed,
                follows=follows,
                likes=likes,
                done=False,
                paused=False,
            )

    return SpendResult(
        account=account,
        day=state.day,
        executed=executed,
        follows=follows,
        likes=likes,
        done=True,
        paused=False,
    )


def resume(
    plan: WarmupPlan,
    account: str,
    *,
    data_dir: str | Path = "data/warmup",
    account_index: int = 0,
) -> RunnerState:
    """Clear a pause after the operator dealt with the page."""
    account = clean_account_id(account)
    path = state_path(data_dir, account)
    state = load_state(
        path, plan_digest=plan_hash(plan), account=account, account_index=account_index
    )
    if state is None:
        raise RunnerError(f"no warm-up state for {account}; nothing to resume")
    state = replace(state, paused=False, pause_reason="")
    save_state(path, state)
    return state


def status(
    plan: WarmupPlan,
    account: str,
    *,
    data_dir: str | Path = "data/warmup",
    account_index: int = 0,
) -> RunnerState | None:
    account = clean_account_id(account)
    return load_state(
        state_path(data_dir, account),
        plan_digest=plan_hash(plan),
        account=account,
        account_index=account_index,
    )


def peek(
    plan: WarmupPlan,
    account: str,
    *,
    data_dir: str | Path = "data/warmup",
    account_index: int = 0,
) -> dict[str, Any]:
    """The next slot and the remaining budget, with no side effects."""
    account = clean_account_id(account)
    state = load_state(
        state_path(data_dir, account),
        plan_digest=plan_hash(plan),
        account=account,
        account_index=account_index,
    )
    if state is None:
        state = RunnerState(plan_hash=plan_hash(plan), account=account, account_index=account_index)
    _check_against_plan(state, plan)

    result: dict[str, Any] = {
        "account": account,
        "day": state.day,
        "days": len(plan.days),
        "paused": state.paused,
        "pause_reason": state.pause_reason,
        "done": state.day > len(plan.days),
        "next_slot": None,
        "follows_left": 0,
        "likes_left": 0,
        "actions_left": 0,
    }
    if result["done"] or state.paused:
        return result

    day_index = state.day
    while day_index <= len(plan.days):
        day = plan.days[day_index - 1]
        slots = _slots_for(plan, state.account_index, day_index - 1)
        first_slot = state.slot_index if day_index == state.day else 0
        follows_today = state.follows_today if day_index == state.day else 0
        likes_today = state.likes_today if day_index == state.day else 0
        actions_today = state.actions_today if day_index == state.day else 0
        if not day.rest and slots and first_slot < len(slots) and actions_today < day.actions:
            result.update(
                day=day_index,
                next_slot=slots[first_slot],
                follows_left=max(0, day.follows - follows_today),
                likes_left=max(0, day.likes - likes_today),
                actions_left=max(0, day.actions - actions_today),
            )
            return result
        day_index += 1

    result["done"] = True
    result["note"] = "plan complete"
    return result
