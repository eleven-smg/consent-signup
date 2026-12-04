"""The warm-up budget (#64): ramp, caps, slots and per-account jitter.

The ceilings are the ones set in #48 and are not advisory: a request above them is refused, not
silently clipped. ``days=0`` is the "skip warm-up entirely" case and returns an empty plan.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

E_WARMUP_INVALID = "E-WARMUP-INVALID"
E_WARMUP_LIMIT = "E-WARMUP-LIMIT"

FOLLOW_CEILING = 20
LIKE_CEILING = 50
ACTION_CEILING = 75
CURVES = ("gentle", "steady", "assertive")


class WarmupError(RuntimeError):
    code = E_WARMUP_INVALID

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code or type(self).code


@dataclass(frozen=True)
class WarmupRequest:
    days: int = 14
    accounts: int = 1
    timezone: str = "Africa/Lagos"
    active_hours: tuple[int, int] = (9, 22)
    curve: str = "steady"
    seed: int = 0
    follows_per_day: int = FOLLOW_CEILING
    likes_per_day: int = LIKE_CEILING
    actions_per_day: int = ACTION_CEILING
    rest_days: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        if self.days < 0:
            raise WarmupError("days cannot be negative")
        if self.accounts < 1:
            raise WarmupError("accounts must be at least 1")
        if self.curve not in CURVES:
            raise WarmupError(f"curve must be one of {', '.join(CURVES)}")
        start, end = self.active_hours
        if not (0 <= start < end <= 24):
            raise WarmupError("active_hours must be a start/end pair inside 0-24")
        for name, value, ceiling in (
            ("follows_per_day", self.follows_per_day, FOLLOW_CEILING),
            ("likes_per_day", self.likes_per_day, LIKE_CEILING),
            ("actions_per_day", self.actions_per_day, ACTION_CEILING),
        ):
            if value < 0:
                raise WarmupError(f"{name} cannot be negative")
            if value > ceiling:
                raise WarmupError(
                    f"{name} is {value}, above the session ceiling of {ceiling}",
                    code=E_WARMUP_LIMIT,
                )
        if self.follows_per_day + self.likes_per_day > self.actions_per_day:
            raise WarmupError(
                "follows + likes exceed the daily action budget; lower one of them or raise "
                f"actions_per_day (ceiling {ACTION_CEILING})",
                code=E_WARMUP_LIMIT,
            )
        for day in self.rest_days:
            if not 1 <= day <= self.days:
                raise WarmupError(f"rest day {day} is outside 1..{self.days}")


@dataclass(frozen=True)
class DayPlan:
    day: int
    follows: int
    likes: int
    actions: int
    browse_minutes: int
    rest: bool
    slots: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "day": self.day,
            "follows": self.follows,
            "likes": self.likes,
            "actions": self.actions,
            "browse_minutes": self.browse_minutes,
            "rest": self.rest,
            "slots": list(self.slots),
        }


@dataclass(frozen=True)
class AccountPlan:
    index: int
    slots: tuple[tuple[str, ...], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"index": self.index, "slots": [list(day) for day in self.slots]}


@dataclass(frozen=True)
class WarmupPlan:
    request: WarmupRequest
    days: tuple[DayPlan, ...] = ()
    accounts: tuple[AccountPlan, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "request": {
                "days": self.request.days,
                "accounts": self.request.accounts,
                "timezone": self.request.timezone,
                "active_hours": list(self.request.active_hours),
                "curve": self.request.curve,
                "seed": self.request.seed,
                "follows_per_day": self.request.follows_per_day,
                "likes_per_day": self.request.likes_per_day,
                "actions_per_day": self.request.actions_per_day,
                "rest_days": list(self.request.rest_days),
            },
            "days": [day.to_dict() for day in self.days],
            "accounts": [account.to_dict() for account in self.accounts],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> WarmupPlan:
        """Rebuild a saved plan exactly, including the per-account slots.

        A malformed plan is refused rather than half-read; the caller turns the error into a
        usage message.
        """
        request_payload = payload.get("request")
        if not isinstance(request_payload, Mapping):
            raise WarmupError("a saved plan needs a request object")
        raw_hours = request_payload.get("active_hours", (9, 22))
        if not isinstance(raw_hours, (list, tuple)) or len(raw_hours) != 2:
            raise WarmupError("saved plan active_hours must have two values")
        try:
            request = WarmupRequest(
                days=int(request_payload.get("days", 14)),
                accounts=int(request_payload.get("accounts", 1)),
                timezone=str(request_payload.get("timezone", "Africa/Lagos")),
                active_hours=(int(raw_hours[0]), int(raw_hours[1])),
                curve=str(request_payload.get("curve", "steady")),
                seed=int(request_payload.get("seed", 0)),
                follows_per_day=int(request_payload.get("follows_per_day", FOLLOW_CEILING)),
                likes_per_day=int(request_payload.get("likes_per_day", LIKE_CEILING)),
                actions_per_day=int(request_payload.get("actions_per_day", ACTION_CEILING)),
                rest_days=tuple(int(value) for value in request_payload.get("rest_days", ())),
            )
        except (TypeError, ValueError) as exc:
            raise WarmupError(f"saved plan request is invalid: {exc}") from exc

        days_payload = payload.get("days", [])
        if not isinstance(days_payload, list):
            raise WarmupError("saved plan days must be a list")
        days: list[DayPlan] = []
        for item in days_payload:
            if not isinstance(item, Mapping):
                raise WarmupError("each saved day must be an object")
            try:
                day = DayPlan(
                    day=int(item.get("day", 0)),
                    follows=int(item.get("follows", 0)),
                    likes=int(item.get("likes", 0)),
                    actions=int(item.get("actions", 0)),
                    browse_minutes=int(item.get("browse_minutes", 0)),
                    rest=bool(item.get("rest", False)),
                    slots=tuple(str(slot) for slot in (item.get("slots") or [])),
                )
            except (TypeError, ValueError) as exc:
                raise WarmupError(f"saved day is invalid: {exc}") from exc
            if day.day < 1 or min(day.follows, day.likes, day.actions, day.browse_minutes) < 0:
                raise WarmupError("saved day has a negative or zero field")
            days.append(day)

        accounts_payload = payload.get("accounts", [])
        if not isinstance(accounts_payload, list):
            raise WarmupError("saved plan accounts must be a list")
        accounts: list[AccountPlan] = []
        for position, item in enumerate(accounts_payload):
            if not isinstance(item, Mapping):
                raise WarmupError("each saved account row must be an object")
            slots_payload = item.get("slots") or []
            if not isinstance(slots_payload, list):
                raise WarmupError("a saved account row needs a slots list")
            try:
                accounts.append(
                    AccountPlan(
                        index=int(item.get("index", position)),
                        slots=tuple(tuple(str(slot) for slot in day) for day in slots_payload),
                    )
                )
            except (TypeError, ValueError) as exc:
                raise WarmupError(f"saved account row is invalid: {exc}") from exc

        return cls(request=request, days=tuple(days), accounts=tuple(accounts))


def ratio_for(day: int, days: int, curve: str) -> float:
    """Day 1 is 20% of the ceiling; 100% arrives by day 7, or day 3 for ``assertive``."""
    if days <= 0:
        return 0.0
    ramp = 3 if curve == "assertive" else min(7, days)
    ratio = 1.0 if ramp <= 1 else 0.2 + 0.8 * (day - 1) / (ramp - 1)
    ratio = min(1.0, max(0.2, ratio))
    if curve == "gentle" and day <= 3:
        ratio *= 0.5
    return ratio


def _slots(
    start: int,
    end: int,
    count: int,
    *,
    rng: random.Random,
) -> tuple[str, ...]:
    if count < 1:
        return ()
    span = end - start
    slots: list[str] = []
    for index in range(count):
        hour = start + math.floor(index * span / count)
        minute = 30 if span > 1 else 0
        offset = rng.randint(-20, 20)
        total = max(start * 60, min(end * 60 - 1, hour * 60 + minute + offset))
        slots.append(f"{total // 60:02d}:{total % 60:02d}")
    return tuple(slots)


def plan(request: WarmupRequest) -> WarmupPlan:
    """Build the whole schedule. Deterministic for a given seed."""
    if request.days == 0:
        return WarmupPlan(request=request)

    rest = set(request.rest_days)
    days: list[DayPlan] = []
    for day in range(1, request.days + 1):
        if day in rest:
            days.append(
                DayPlan(day=day, follows=0, likes=0, actions=0, browse_minutes=0, rest=True)
            )
            continue
        ratio = ratio_for(day, request.days, request.curve)
        follows = int(round(request.follows_per_day * ratio))
        likes = int(round(request.likes_per_day * ratio))
        if follows + likes > request.actions_per_day:
            overflow = follows + likes - request.actions_per_day
            likes = max(0, likes - overflow)
        actions = follows + likes
        browse = max(5, min(60, math.ceil(actions * 1.5))) if actions else 0
        days.append(
            DayPlan(
                day=day,
                follows=follows,
                likes=likes,
                actions=actions,
                browse_minutes=browse,
                rest=False,
            )
        )

    accounts: list[AccountPlan] = []
    for index in range(request.accounts):
        # jitter only; not a security decision
        rng = random.Random(request.seed + index * 1009)  # noqa: S311
        per_day = tuple(
            _slots(
                request.active_hours[0],
                request.active_hours[1],
                max(1, min(6, math.ceil(day.actions / 10))) if day.actions else 0,
                rng=rng,
            )
            for day in days
        )
        accounts.append(AccountPlan(index=index, slots=per_day))

    # Attach the first account's slots to the day rows for a readable table; the per-account
    # mapping stays in ``accounts`` so jitter is not lost.
    first = accounts[0].slots if accounts else ()
    days = [
        DayPlan(
            day=day.day,
            follows=day.follows,
            likes=day.likes,
            actions=day.actions,
            browse_minutes=day.browse_minutes,
            rest=day.rest,
            slots=first[day.day - 1] if day.day - 1 < len(first) else (),
        )
        for day in days
    ]

    return WarmupPlan(request=request, days=tuple(days), accounts=tuple(accounts))


def render_plan(plan: WarmupPlan) -> str:
    request = plan.request
    lines = [
        f"warm-up plan: {request.days} day(s), {request.accounts} account(s), {request.curve}",
        f"timezone {request.timezone}  active {request.active_hours[0]:02d}:00-"
        f"{request.active_hours[1]:02d}:00  seed {request.seed}",
        f"ceilings: {FOLLOW_CEILING} follows, {LIKE_CEILING} likes, {ACTION_CEILING} actions/day",
        "",
    ]
    if not plan.days:
        lines.append("warm-up skipped: days=0")
        return "\n".join(lines) + "\n"

    lines.append(f"{'day':>3}  {'follows':>7}  {'likes':>5}  {'total':>5}  {'browse':>6}  slots")
    for day in plan.days:
        slots = ", ".join(day.slots) if day.slots else ("rest" if day.rest else "-")
        lines.append(
            f"{day.day:>3}  {day.follows:>7}  {day.likes:>5}  {day.actions:>5}"
            f"  {day.browse_minutes:>4}m  {slots}"
        )
    if request.accounts > 1:
        lines.append("")
        lines.append(
            "slots above are account 0; other accounts use the same counts with different jitter"
        )
    return "\n".join(lines) + "\n"
