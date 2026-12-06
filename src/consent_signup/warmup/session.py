"""One warm-up plan per session, built only from what the operator supplied (#48).

This is the part of warm-up that decides *what* an action would be, not *when* it runs: the shared
count object, the pick modes, the eligibility filter, the source fence, the hard ceilings, the seed
and the approval record. ``warmup.planner`` budgets the days, ``warmup.runner`` spends the slots,
and this module answers "which handle, from which pool, approved how".

Three rules shape it:

* **No invented targets.** A follow must come from an enabled source, a like from an enabled
  surface. There is no keyword-to-follow path and no "find similar accounts" path anywhere in this
  module. A decoy handle that was never in a source can never be picked.
* **Caps are hard.** A count whose maximum exceeds the daily ceiling is refused with
  ``E-WARMUP-CAP`` before any target is resolved.
* **Skipping is success.** ``off``, a zero count or an empty source set marks the stage ``skipped``
  with a reason. It never marks an account failed.

The plan is one frozen object for the whole session. There is no per-account override: the account
id is an input to the *seed*, never to the plan.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

#: Per account per day, from the issue. 20 follows plus 50 likes is 70 actions, so the
#: 75-action daily ceiling is bounded by the two per-kind caps and needs no third check.
MAX_FOLLOWS = 20
MAX_LIKES = 50
MAX_ACTIONS = 75

E_WARMUP_CAP = "E-WARMUP-CAP"
E_WARMUP_APPROVAL = "E-WARMUP-APPROVAL"
E_WARMUP_HEALTH = "E-WARMUP-HEALTH"
E_WARMUP_REFERENCE_PRIVATE = "E-WARMUP-REFERENCE-PRIVATE"

FOLLOW_SOURCES: tuple[str, ...] = (
    "saved_pool",
    "signup_suggestions",
    "reference_accounts",
    "previous_accounts",
    "manual",
)

LIKE_SURFACES: tuple[str, ...] = (
    "home_first",
    "home_refresh",
    "home_after_follow",
    "search_keywords",
    "approved_profiles",
)

COUNT_MODES: frozenset[str] = frozenset({"range", "choices", "fixed"})
PICK_MODES: frozenset[str] = frozenset({"first_n", "random_n", "positions"})
PLAN_MODES: frozenset[str] = frozenset({"off", "ask", "auto"})
APPROVAL_MODES: frozenset[str] = frozenset({"batch", "per_action"})

#: Default path for the session warm-up plan.
DEFAULT_SESSION_FILE = "data/warmup-session.json"

#: Health values that let warm-up start, and the ones that need an operator override.
HEALTH_OK: frozenset[str] = frozenset({"good", "ok"})
HEALTH_OVERRIDE: frozenset[str] = frozenset({"poor", "unknown", "not-measurable"})
HEALTH_REFUSED: frozenset[str] = frozenset({"suspended", "deleted", "protected", "logged-out"})


class SessionError(RuntimeError):
    """A refusal with a stable code."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = code


# ------------------------------------------------------------------ counts


@dataclass(frozen=True)
class Count:
    """The shared count object: ``range``, ``choices`` or ``fixed``."""

    mode: str = "fixed"
    min: int = 0
    max: int = 0
    choices: tuple[int, ...] = ()
    value: int = 0

    def __post_init__(self) -> None:
        if self.mode not in COUNT_MODES:
            raise ValueError(f"unknown count mode: {self.mode!r}")
        if self.mode == "range" and (self.min < 0 or self.max < self.min):
            raise ValueError("a range needs 0 <= min <= max")
        if self.mode == "choices":
            if not self.choices:
                raise ValueError("a choices count needs at least one choice")
            if any(choice < 0 for choice in self.choices):
                raise ValueError("a choice cannot be negative")
        if self.mode == "fixed" and self.value < 0:
            raise ValueError("a fixed count cannot be negative")

    def resolve(self, rng: random.Random) -> int:
        """One draw. ``0`` means the stage is skipped, not failed."""
        if self.mode == "range":
            return rng.randint(self.min, self.max)
        if self.mode == "choices":
            return rng.choice(self.choices)
        return self.value

    def maximum(self) -> int:
        if self.mode == "range":
            return self.max
        if self.mode == "choices":
            return max(self.choices)
        return self.value

    def is_zero(self) -> bool:
        """True when the count can only ever be zero."""
        return self.maximum() == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "min": self.min,
            "max": self.max,
            "choices": list(self.choices),
            "value": self.value,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> Count:
        return cls(
            mode=payload.get("mode", "fixed"),
            min=int(payload.get("min", 0)),
            max=int(payload.get("max", 0)),
            choices=tuple(int(x) for x in payload.get("choices", [])),
            value=int(payload.get("value", 0)),
        )


# ------------------------------------------------------------------ pick modes


def pick(
    items: Iterable[str],
    count: int,
    *,
    mode: str = "first_n",
    positions: Iterable[int] = (),
    rng: random.Random,
) -> tuple[str, ...]:
    """Select ``count`` distinct items by the documented rule."""
    if mode not in PICK_MODES:
        raise ValueError(f"unknown pick mode: {mode!r}")
    if count < 0:
        raise ValueError("a pick count cannot be negative")
    pool = tuple(dict.fromkeys(items))
    if mode == "first_n":
        return pool[:count]
    if mode == "random_n":
        if count >= len(pool):
            return tuple(pool)
        return tuple(rng.sample(pool, count))
    wanted = tuple(int(position) for position in positions)
    if any(position < 1 for position in wanted):
        raise ValueError("positions are 1-based")
    return tuple(pool[position - 1] for position in wanted if position <= len(pool))[:count]


# ------------------------------------------------------------------ follow sources


@dataclass(frozen=True)
class ReferenceList:
    """The public following list of one account the operator named."""

    handle: str
    following: tuple[str, ...] = ()
    private: bool = False

    def __post_init__(self) -> None:
        if not self.handle.strip():
            raise ValueError("a reference account needs a handle")


@dataclass(frozen=True)
class FollowSources:
    """Every follow target the operator supplied, grouped by where it came from."""

    saved_pool: tuple[str, ...] = ()
    signup_suggestions: tuple[str, ...] = ()
    references: tuple[ReferenceList, ...] = ()
    previous_accounts: tuple[str, ...] = ()
    manual: tuple[str, ...] = ()

    def reference_handles(self) -> frozenset[str]:
        """Reference accounts themselves are never followed."""
        return frozenset(_clean(reference.handle) for reference in self.references)

    def enabled_targets(self, enabled: Iterable[str]) -> dict[str, tuple[str, ...]]:
        """Map every usable handle to the source names that supplied it."""
        allowed = tuple(enabled)
        unknown = set(allowed) - set(FOLLOW_SOURCES)
        if unknown:
            raise ValueError(f"unknown follow source(s): {', '.join(sorted(unknown))}")
        targets: dict[str, tuple[str, ...]] = {}
        for name in FOLLOW_SOURCES:
            if name not in allowed:
                continue
            if name == "reference_accounts":
                for reference in self.references:
                    if reference.private:
                        raise SessionError(
                            f"@{reference.handle} has a private following list; "
                            "choose another reference account or disable this source",
                            code=E_WARMUP_REFERENCE_PRIVATE,
                        )
                values = tuple(
                    handle for reference in self.references for handle in reference.following
                )
            else:
                values = getattr(self, name)
            for raw in values:
                handle = _clean(raw)
                if not handle or handle in self.reference_handles():
                    continue
                targets[handle] = targets.get(handle, ()) + (name,)
        return targets

    def is_empty(self, enabled: Iterable[str]) -> bool:
        return not self.enabled_targets(enabled)


def _clean(handle: str) -> str:
    return handle.strip().lstrip("@").strip()


# ------------------------------------------------------------------ like surfaces


@dataclass(frozen=True)
class FeedItem:
    """One post on one surface, with the flags eligibility needs."""

    item_id: str
    author: str = ""
    is_reply: bool = False
    is_repost: bool = False
    is_quote: bool = False
    is_ad: bool = False
    is_promoted: bool = False
    is_own: bool = False
    liked: bool = False
    sensitive: bool = False

    def __post_init__(self) -> None:
        if not self.item_id.strip():
            raise ValueError("a feed item needs an id")

    def eligible(self, *, allow_sensitive: bool = False) -> bool:
        """Original posts only: no replies, reposts, quotes, ads, own or already-liked posts."""
        if self.is_reply or self.is_repost or self.is_quote:
            return False
        if self.is_ad or self.is_promoted or self.is_own or self.liked:
            return False
        return allow_sensitive or not self.sensitive


@dataclass(frozen=True)
class FeedSnapshot:
    """One enabled surface, captured once. ``surface`` is recorded with every like."""

    surface: str
    items: tuple[FeedItem, ...] = ()

    def __post_init__(self) -> None:
        if self.surface not in LIKE_SURFACES:
            raise ValueError(f"unknown like surface: {self.surface!r}")


def like_pool(
    snapshots: Iterable[FeedSnapshot],
    *,
    enabled: Iterable[str],
    allow_sensitive: bool = False,
) -> dict[str, tuple[str, ...]]:
    """Eligible items from enabled surfaces only, mapped to their surface names."""
    allowed = tuple(enabled)
    unknown = set(allowed) - set(LIKE_SURFACES)
    if unknown:
        raise ValueError(f"unknown like surface(s): {', '.join(sorted(unknown))}")
    pool: dict[str, tuple[str, ...]] = {}
    for snapshot in snapshots:
        if snapshot.surface not in allowed:
            continue
        for item in snapshot.items:
            if not item.eligible(allow_sensitive=allow_sensitive):
                continue
            pool[item.item_id] = pool.get(item.item_id, ()) + (snapshot.surface,)
    return pool


# ------------------------------------------------------------------ the plan


@dataclass(frozen=True)
class SessionPlan:
    """One plan for the whole session. No account field exists, on purpose."""

    mode: str = "ask"
    approval: str = "batch"
    follows_enabled: bool = True
    likes_enabled: bool = True
    follows_count: Count = field(default_factory=Count)
    likes_count: Count = field(default_factory=Count)
    follow_sources: tuple[str, ...] = FOLLOW_SOURCES
    like_surfaces: tuple[str, ...] = LIKE_SURFACES
    pick_mode: str = "first_n"
    positions: tuple[int, ...] = ()
    allow_sensitive: bool = False
    follows_total_max: int = 30
    likes_total_max: int = 100

    def __post_init__(self) -> None:
        if self.mode not in PLAN_MODES:
            raise ValueError(f"unknown warm-up mode: {self.mode!r}")
        if self.approval not in APPROVAL_MODES:
            raise ValueError(f"unknown approval mode: {self.approval!r}")
        if self.pick_mode not in PICK_MODES:
            raise ValueError(f"unknown pick mode: {self.pick_mode!r}")
        self.check_caps()

    def check_caps(self) -> None:
        """Refuse an oversized plan before anything runs."""
        if self.follows_count.maximum() > MAX_FOLLOWS:
            raise SessionError(
                f"follows can be at most {MAX_FOLLOWS} per account per day, "
                f"but this plan allows {self.follows_count.maximum()}",
                code=E_WARMUP_CAP,
            )
        if self.likes_count.maximum() > MAX_LIKES:
            raise SessionError(
                f"likes can be at most {MAX_LIKES} per account per day, "
                f"but this plan allows {self.likes_count.maximum()}",
                code=E_WARMUP_CAP,
            )
        for label, value in (
            ("follows_total_max", self.follows_total_max),
            ("likes_total_max", self.likes_total_max),
        ):
            if value < 0:
                raise SessionError(f"{label} cannot be negative", code=E_WARMUP_CAP)

    def fingerprint(self) -> str:
        """A hash of the plan. A changed source or count invalidates the approval."""
        payload = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def skipped_reason(self) -> str:
        """Why the stage is skipped, or an empty string when it should run."""
        if self.mode == "off":
            return "warm-up is off for this session"
        reasons = []
        if not self.follows_enabled or self.follows_count.is_zero():
            reasons.append("follows are disabled or zero")
        if not self.likes_enabled or self.likes_count.is_zero():
            reasons.append("likes are disabled or zero")
        if len(reasons) == 2:
            return "both stages are disabled or zero"
        return ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "approval": self.approval,
            "follows_enabled": self.follows_enabled,
            "likes_enabled": self.likes_enabled,
            "follows_count": self.follows_count.to_dict(),
            "likes_count": self.likes_count.to_dict(),
            "follow_sources": list(self.follow_sources),
            "like_surfaces": list(self.like_surfaces),
            "pick_mode": self.pick_mode,
            "positions": list(self.positions),
            "allow_sensitive": self.allow_sensitive,
            "follows_total_max": self.follows_total_max,
            "likes_total_max": self.likes_total_max,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> SessionPlan:
        return cls(
            mode=payload.get("mode", "ask"),
            approval=payload.get("approval", "batch"),
            follows_enabled=bool(payload.get("follows_enabled", True)),
            likes_enabled=bool(payload.get("likes_enabled", True)),
            follows_count=Count.from_dict(payload.get("follows_count", {})),
            likes_count=Count.from_dict(payload.get("likes_count", {})),
            follow_sources=tuple(payload.get("follow_sources", FOLLOW_SOURCES)),
            like_surfaces=tuple(payload.get("like_surfaces", LIKE_SURFACES)),
            pick_mode=payload.get("pick_mode", "first_n"),
            positions=tuple(int(x) for x in payload.get("positions", [])),
            allow_sensitive=bool(payload.get("allow_sensitive", False)),
            follows_total_max=int(payload.get("follows_total_max", 30)),
            likes_total_max=int(payload.get("likes_total_max", 100)),
        )


@dataclass(frozen=True)
class Target:
    """One resolved action, with the source that made it legal."""

    kind: str
    value: str
    sources: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "value": self.value, "sources": list(self.sources)}


@dataclass(frozen=True)
class Resolved:
    """The exact targets for one account on one day, plus how they were chosen."""

    account_id: str
    day: int
    nonce: str
    follows: tuple[Target, ...]
    likes: tuple[Target, ...]
    follows_drawn: int
    likes_drawn: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "account_id": self.account_id,
            "day": self.day,
            "nonce": self.nonce,
            "follows": [target.to_dict() for target in self.follows],
            "likes": [target.to_dict() for target in self.likes],
            "follows_drawn": self.follows_drawn,
            "likes_drawn": self.likes_drawn,
        }


def resolve(
    plan: SessionPlan,
    *,
    account_id: str,
    day: int,
    nonce: str,
    sources: FollowSources,
    snapshots: Iterable[FeedSnapshot] = (),
) -> Resolved:
    """Resolve the exact targets. Every choice is seeded and recorded."""
    if day < 1:
        raise ValueError("a warm-up day is 1-based")
    if not account_id.strip():
        raise ValueError("an account id is required")
    follows: tuple[Target, ...] = ()
    likes: tuple[Target, ...] = ()
    follows_drawn = 0
    likes_drawn = 0

    if plan.mode == "off":
        return Resolved(
            account_id=account_id,
            day=day,
            nonce=nonce,
            follows=(),
            likes=(),
            follows_drawn=0,
            likes_drawn=0,
        )

    if plan.follows_enabled and not plan.follows_count.is_zero():
        follows_rng = random.Random(f"{account_id}:{day}:follows:{nonce}")  # noqa: S311
        targets = sources.enabled_targets(plan.follow_sources)
        follows_drawn = min(
            plan.follows_count.resolve(follows_rng), plan.follows_total_max, len(targets)
        )
        chosen = pick(
            list(targets),
            follows_drawn,
            mode=plan.pick_mode,
            positions=plan.positions,
            rng=follows_rng,
        )
        follows = tuple(Target("follow", handle, targets[handle]) for handle in chosen)

    if plan.likes_enabled and not plan.likes_count.is_zero():
        likes_rng = random.Random(f"{account_id}:{day}:likes:{nonce}")  # noqa: S311
        pool = like_pool(
            snapshots,
            enabled=plan.like_surfaces,
            allow_sensitive=plan.allow_sensitive,
        )
        likes_drawn = min(plan.likes_count.resolve(likes_rng), plan.likes_total_max, len(pool))
        chosen = pick(
            list(pool),
            likes_drawn,
            mode=plan.pick_mode,
            positions=plan.positions,
            rng=likes_rng,
        )
        likes = tuple(Target("like", item_id, pool[item_id]) for item_id in chosen)

    return Resolved(
        account_id=account_id,
        day=day,
        nonce=nonce,
        follows=follows,
        likes=likes,
        follows_drawn=follows_drawn,
        likes_drawn=likes_drawn,
    )


# ------------------------------------------------------------------ approval


@dataclass(frozen=True)
class Approval:
    """One approval of one plan. ``auto`` still needs this record."""

    fingerprint: str
    approved_at: str
    mode: str = "batch"

    def to_dict(self) -> dict[str, Any]:
        return {"fingerprint": self.fingerprint, "approved_at": self.approved_at, "mode": self.mode}


def approve(plan: SessionPlan, *, at: str) -> Approval:
    """Record the session approval. There is no ``none`` mode."""
    return Approval(fingerprint=plan.fingerprint(), approved_at=at, mode=plan.approval)


def is_approved(plan: SessionPlan, approval: Approval | None) -> bool:
    """False when there is no record, or the plan changed since it was made."""
    return approval is not None and approval.fingerprint == plan.fingerprint()


def require_approval(plan: SessionPlan, approval: Approval | None) -> None:
    if not is_approved(plan, approval):
        raise SessionError(
            "this warm-up plan has not been approved, or it changed since the approval; "
            "approve the current plan before acting",
            code=E_WARMUP_APPROVAL,
        )


# ------------------------------------------------------------------ the health gate


def check_health(health: str, *, override: bool = False) -> None:
    """Start on ``good`` or ``ok``; ``poor`` needs an override; a dead account refuses."""
    value = health.strip().lower()
    if value in HEALTH_REFUSED:
        raise SessionError(
            f"warm-up cannot start: the account is {value}",
            code=E_WARMUP_HEALTH,
        )
    if value in HEALTH_OK:
        return
    if value in HEALTH_OVERRIDE:
        if override:
            return
        raise SessionError(
            f"warm-up needs an operator override when the visibility result is {value}",
            code=E_WARMUP_HEALTH,
        )
    raise SessionError(f"unknown visibility result: {health!r}", code=E_WARMUP_HEALTH)


# ------------------------------------------------------------------ progress


@dataclass(frozen=True)
class Progress:
    """What this account already did. A restart never replays one of these."""

    account_id: str
    day: int
    spent: tuple[str, ...] = ()

    def remaining(self, resolved: Resolved) -> tuple[Target, ...]:
        done = set(self.spent)
        return tuple(
            target
            for target in (*resolved.follows, *resolved.likes)
            if f"{target.kind}:{target.value}" not in done
        )

    def complete(self, target: Target) -> Progress:
        key = f"{target.kind}:{target.value}"
        if key in self.spent:
            raise SessionError(f"{key} was already spent on this day", code=E_WARMUP_APPROVAL)
        return Progress(self.account_id, self.day, self.spent + (key,))

    def to_dict(self) -> dict[str, Any]:
        return {"account_id": self.account_id, "day": self.day, "spent": list(self.spent)}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> Progress:
        return cls(
            account_id=str(payload.get("account_id", "")),
            day=int(payload.get("day", 1)),
            spent=tuple(str(item) for item in payload.get("spent", [])),
        )

    def save(self, path: str | Path) -> None:
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        temporary.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        temporary.replace(destination)

    @classmethod
    def load(cls, path: str | Path, *, account_id: str, day: int) -> Progress:
        source = Path(path)
        if not source.exists():
            return cls(account_id=account_id, day=day)
        payload = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("warm-up progress must be an object")
        progress = cls.from_dict(payload)
        if progress.account_id != account_id or progress.day != day:
            raise ValueError("this progress file belongs to another account or day")
        return progress


__all__ = [
    "APPROVAL_MODES",
    "Approval",
    "COUNT_MODES",
    "Count",
    "E_WARMUP_APPROVAL",
    "E_WARMUP_CAP",
    "E_WARMUP_HEALTH",
    "E_WARMUP_REFERENCE_PRIVATE",
    "FOLLOW_SOURCES",
    "FeedItem",
    "FeedSnapshot",
    "FollowSources",
    "HEALTH_OK",
    "HEALTH_OVERRIDE",
    "HEALTH_REFUSED",
    "LIKE_SURFACES",
    "MAX_ACTIONS",
    "MAX_FOLLOWS",
    "MAX_LIKES",
    "PICK_MODES",
    "PLAN_MODES",
    "Progress",
    "ReferenceList",
    "Resolved",
    "SessionError",
    "SessionPlan",
    "Target",
    "approve",
    "check_health",
    "is_approved",
    "like_pool",
    "pick",
    "require_approval",
    "resolve",
]
