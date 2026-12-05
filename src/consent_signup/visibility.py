"""A visibility check is an observation, not a verdict (#47).

"Shadowban" is the popular word, not a status the platform exposes. This module adopts the
vocabulary the established checkers use: each check answers ``clear``, ``restricted`` or
``unknown``, the score is the share of **measured** checks that passed, and ``unknown`` is never
averaged in as a pass or a fail.

Two rules shape the whole module:

* **A single bad response must not flip an account.** A ``restricted`` result is measured twice
  before it is published. A restriction that appears to have cleared is measured twice too, and if
  the re-test does not reproduce the clear, the account stays ``restricted``.
* **No write action exists.** Nothing is posted, replied to, followed, liked or messaged to test a
  check. The module takes observations; it never produces them.

The live half is the driver (#6). This module is the decision layer: what counts as evidence, what
the score is, and when a result is safe to write down.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Any

#: A post younger than this is not evidence: the search index lags.
MIN_POST_AGE = timedelta(minutes=15)

#: How many recent original posts the search check may use.
SEARCH_LIMIT = 10

#: People search only approximates the typeahead, so the top ten is the bar.
SUGGESTION_TOP_N = 10

#: How many recent replies the ghost-ban and deboosting checks may use.
REPLY_LIMIT = 2

#: Replies older than this are not used.
REPLY_WINDOW = timedelta(days=7)

#: One check per account per day, plus a deterministic jitter.
CACHE_HOURS = 24
JITTER_MINUTES = 120

#: The checks that contribute to the score, in report order.
CHECK_NAMES: tuple[str, ...] = ("search-ban", "suggestion-ban", "ghost-ban", "deboosting")

#: The only status a full check set runs for.
ACTIVE = "active"


class Status(str, Enum):
    """What the profile page says, before any check runs."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"
    PROTECTED = "protected"
    LOGGED_OUT = "logged-out"
    UNKNOWN = "unknown"


class Result(str, Enum):
    """Three answers per check. Never ``banned``."""

    CLEAR = "clear"
    RESTRICTED = "restricted"
    UNKNOWN = "unknown"


class Confidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"


class Band(str, Enum):
    """Health bands for the warm-up gate (#48)."""

    GOOD = "good"
    OK = "ok"
    POOR = "poor"


#: Statuses that override the score instead of being scored.
STATUS_HEALTH: frozenset[Status] = frozenset(
    {Status.SUSPENDED, Status.DELETED, Status.PROTECTED, Status.LOGGED_OUT}
)

_PAGE_STATUSES: dict[str, Status] = {
    "active": Status.ACTIVE,
    "suspended": Status.SUSPENDED,
    "deleted": Status.DELETED,
    "protected": Status.PROTECTED,
    "logged-out": Status.LOGGED_OUT,
    "logged_out": Status.LOGGED_OUT,
    "logged out": Status.LOGGED_OUT,
}


def account_status(page: str) -> Status:
    """Map what the profile page says to one status.

    A page this module does not recognise is ``unknown``, never ``active``: an unreadable profile
    must not pass the warm-up gate by accident.
    """
    return _PAGE_STATUSES.get(page.strip().lower(), Status.UNKNOWN)


@dataclass(frozen=True)
class Post:
    """One post, with just enough flags to decide whether it is evidence."""

    post_id: str
    created_at: datetime
    author: str = ""
    is_reply: bool = False
    is_repost: bool = False
    is_quote: bool = False
    is_ad: bool = False
    sensitive: bool = False

    def __post_init__(self) -> None:
        if not self.post_id.strip():
            raise ValueError("a post needs an id")
        _aware(self.created_at)

    @property
    def is_original(self) -> bool:
        """An original post: not a reply, repost, quote or ad."""
        return not (self.is_reply or self.is_repost or self.is_quote or self.is_ad)


@dataclass(frozen=True)
class Reply:
    """One reply, and where a logged-out reader can see it."""

    reply_id: str
    thread_id: str
    created_at: datetime
    in_default_view: bool = False
    in_chronological_view: bool = False
    behind_show_more: bool = False

    def __post_init__(self) -> None:
        if not self.reply_id.strip() or not self.thread_id.strip():
            raise ValueError("a reply needs an id and a thread")
        _aware(self.created_at)

    @property
    def visible(self) -> bool:
        """Visible in the default view, or behind the "show more replies" control."""
        return self.in_default_view or self.behind_show_more


@dataclass(frozen=True)
class ThreadRead:
    """What a logged-out reader saw when the conversation was paged."""

    thread_id: str
    complete: bool
    restricts_replies: bool = False

    def __post_init__(self) -> None:
        if not self.thread_id.strip():
            raise ValueError("a thread read needs an id")

    @property
    def readable_to_end(self) -> bool:
        return self.complete and not self.restricts_replies


@dataclass(frozen=True)
class CheckResult:
    """One check, one answer, and how sure the answer is."""

    check: str
    result: Result
    confidence: Confidence = Confidence.HIGH
    evidence: str = ""

    def __post_init__(self) -> None:
        if self.check not in CHECK_NAMES:
            raise ValueError(f"unknown check: {self.check!r}")
        if self.check == "suggestion-ban" and self.confidence is Confidence.HIGH:
            raise ValueError("a People result is only medium confidence")

    def to_dict(self) -> dict[str, Any]:
        return {
            "check": self.check,
            "result": self.result.value,
            "confidence": self.confidence.value,
            "evidence": self.evidence,
        }


@dataclass(frozen=True)
class Visibility:
    """The result of one run, with the score and the health band."""

    status: Status
    checks: tuple[CheckResult, ...]
    sensitive_media: bool
    at: datetime

    def __post_init__(self) -> None:
        _aware(self.at)
        if self.status is not Status.ACTIVE and self.checks:
            raise ValueError("a non-active status does not run the checks")

    @property
    def measured(self) -> tuple[CheckResult, ...]:
        """Checks that produced an answer. ``unknown`` is excluded, not counted."""
        return tuple(check for check in self.checks if check.result is not Result.UNKNOWN)

    @property
    def score(self) -> int | None:
        """Share of measured checks that passed, or ``None`` when nothing was measured."""
        measured = self.measured
        if not measured:
            return None
        passed = sum(1 for check in measured if check.result is Result.CLEAR)
        return round(100 * passed / len(measured))

    @property
    def band(self) -> Band | None:
        if self.status in STATUS_HEALTH:
            return None
        score = self.score
        if score is None:
            return None
        if score >= 80:
            return Band.GOOD
        if score >= 50:
            return Band.OK
        return Band.POOR

    @property
    def health(self) -> str:
        """What the warm-up gate reads: a band, or the status, or ``not-measurable``."""
        if self.status is not Status.ACTIVE:
            return str(self.status.value)
        band = self.band
        return str(band.value) if band is not None else "not-measurable"

    @property
    def restricted(self) -> tuple[CheckResult, ...]:
        return tuple(check for check in self.checks if check.result is Result.RESTRICTED)

    def to_dict(self) -> dict[str, Any]:
        """Serialise without a ``shadowbanned`` boolean: the record is the checks."""
        return {
            "status": self.status.value,
            "at": _iso(self.at),
            "sensitive_media": self.sensitive_media,
            "score": self.score,
            "health": self.health,
            "checks": [check.to_dict() for check in self.checks],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> Visibility:
        status = Status(str(payload.get("status", Status.UNKNOWN.value)))
        raw = payload.get("checks", [])
        if not isinstance(raw, list):
            raise ValueError("checks must be a list")
        checks = tuple(
            CheckResult(
                check=str(item.get("check", "")),
                result=Result(str(item.get("result", Result.UNKNOWN.value))),
                confidence=Confidence(str(item.get("confidence", Confidence.HIGH.value))),
                evidence=str(item.get("evidence", "")),
            )
            for item in raw
            if isinstance(item, dict)
        )
        return cls(
            status=status,
            checks=checks,
            sensitive_media=bool(payload.get("sensitive_media", False)),
            at=_parse(str(payload.get("at", ""))),
        )


# ------------------------------------------------------------------ the checks


def eligible_posts(posts: Iterable[Post], *, now: datetime) -> tuple[Post, ...]:
    """Original posts older than 15 minutes, newest first, at most ten.

    A post that is too new is excluded on purpose: the search index lags, so a fresh post proves
    nothing about whether the account is searchable.
    """
    moment = _aware(now)
    fresh = [
        post for post in posts if post.is_original and moment - post.created_at >= MIN_POST_AGE
    ]
    fresh.sort(key=lambda post: post.created_at, reverse=True)
    return tuple(fresh[:SEARCH_LIMIT])


def search_ban(
    posts: Iterable[Post],
    found_ids: Iterable[str],
    *,
    now: datetime,
) -> CheckResult:
    """``restricted`` when no eligible post comes back from a ``from:`` search."""
    evidence = eligible_posts(posts, now=now)
    if not evidence:
        return CheckResult(
            "search-ban",
            Result.UNKNOWN,
            evidence="no original post older than 15 minutes to search for",
        )
    found = {post_id.strip() for post_id in found_ids}
    missing = [post.post_id for post in evidence if post.post_id not in found]
    if len(missing) == len(evidence):
        return CheckResult(
            "search-ban",
            Result.RESTRICTED,
            evidence=f"none of {len(evidence)} eligible post(s) came back from from: search",
        )
    return CheckResult(
        "search-ban",
        Result.CLEAR,
        evidence=f"{len(evidence) - len(missing)} of {len(evidence)} eligible post(s) found",
    )


def suggestion_ban(position: int | None) -> CheckResult:
    """``restricted`` when the handle is absent from the top ten People results."""
    if position is None or position > SUGGESTION_TOP_N:
        where = "absent" if position is None else f"at position {position}"
        return CheckResult(
            "suggestion-ban",
            Result.RESTRICTED,
            confidence=Confidence.MEDIUM,
            evidence=f"handle {where} in People search (top {SUGGESTION_TOP_N})",
        )
    return CheckResult(
        "suggestion-ban",
        Result.CLEAR,
        confidence=Confidence.MEDIUM,
        evidence=f"handle at position {position} in People search",
    )


def _recent_replies(replies: Iterable[Reply], *, now: datetime) -> tuple[Reply, ...]:
    moment = _aware(now)
    recent = [reply for reply in replies if moment - reply.created_at <= REPLY_WINDOW]
    recent.sort(key=lambda reply: reply.created_at, reverse=True)
    return tuple(recent[:REPLY_LIMIT])


def _threads_by_id(threads: Iterable[ThreadRead]) -> dict[str, ThreadRead]:
    return {thread.thread_id: thread for thread in threads}


def ghost_ban(
    replies: Iterable[Reply],
    threads: Iterable[ThreadRead],
    *,
    now: datetime,
) -> CheckResult:
    """``restricted`` when a reply is missing from a thread that was read to the end.

    A thread that could not be read to the end, or a parent that restricts replies, is ``unknown``
    - never ``restricted``.
    """
    recent = _recent_replies(replies, now=now)
    if not recent:
        return CheckResult("ghost-ban", Result.UNKNOWN, evidence="no recent reply to check")
    reads = _threads_by_id(threads)
    unknown: list[str] = []
    for reply in recent:
        thread = reads.get(reply.thread_id)
        if thread is None or not thread.readable_to_end:
            unknown.append(reply.reply_id)
            continue
        if not reply.visible and not reply.in_chronological_view:
            return CheckResult(
                "ghost-ban",
                Result.RESTRICTED,
                evidence=(
                    f"reply {reply.reply_id} missing from thread {reply.thread_id} read to the end"
                ),
            )
    if unknown:
        return CheckResult(
            "ghost-ban",
            Result.UNKNOWN,
            evidence=f"thread(s) for {', '.join(unknown)} could not be read to the end",
        )
    return CheckResult("ghost-ban", Result.CLEAR, evidence="every checked reply was found")


def deboosting(
    replies: Iterable[Reply],
    threads: Iterable[ThreadRead],
    *,
    now: datetime,
) -> CheckResult:
    """``restricted`` when a reply is in chronological order but not in the default view."""
    recent = _recent_replies(replies, now=now)
    if not recent:
        return CheckResult("deboosting", Result.UNKNOWN, evidence="no recent reply to check")
    reads = _threads_by_id(threads)
    unknown: list[str] = []
    for reply in recent:
        thread = reads.get(reply.thread_id)
        if thread is None or not thread.readable_to_end:
            unknown.append(reply.reply_id)
            continue
        if reply.in_chronological_view and not reply.in_default_view:
            where = (
                "behind Show more replies"
                if reply.behind_show_more
                else "absent from the default view"
            )
            return CheckResult(
                "deboosting",
                Result.RESTRICTED,
                evidence=f"reply {reply.reply_id} present chronologically, {where}",
            )
    if unknown:
        return CheckResult(
            "deboosting",
            Result.UNKNOWN,
            evidence=f"thread(s) for {', '.join(unknown)} could not be read to the end",
        )
    return CheckResult(
        "deboosting", Result.CLEAR, evidence="every checked reply was in the default view"
    )


# ------------------------------------------------------------------ confirmation


def _named(name: str, result: CheckResult) -> CheckResult:
    if result.check != name:
        raise ValueError(f"check {name!r} returned a result for {result.check!r}")
    return result


def _confirm_restricted(first: CheckResult, second: CheckResult) -> CheckResult:
    """A restriction is published only when the re-test reproduces it."""
    if second.result is Result.RESTRICTED:
        return first
    return CheckResult(
        first.check,
        Result.UNKNOWN,
        first.confidence,
        f"{first.evidence}; re-test returned {second.result.value}, so it is not published",
    )


def _confirm_cleared(first: CheckResult, second: CheckResult) -> CheckResult:
    """A restriction that seems to have cleared stays restricted unless the re-test agrees."""
    if second.result is Result.CLEAR:
        return first
    return CheckResult(
        first.check,
        Result.RESTRICTED,
        first.confidence,
        f"{first.evidence}; the clear did not reproduce, so the restriction stands",
    )


# ------------------------------------------------------------------ one run


def assess(
    status: Status,
    *,
    checks: Mapping[str, Callable[[], CheckResult]],
    sensitive_media: bool = False,
    previous: Mapping[str, Result] | None = None,
    at: datetime | None = None,
) -> Visibility:
    """Run the checks that apply and return one record.

    ``checks`` maps a check name to a callable that measures it once, so the confirmation rule can
    ask for a second measurement without the caller arranging it. A non-active status runs nothing.
    """
    moment = _aware(at or datetime.now(timezone.utc))
    if status is not Status.ACTIVE:
        return Visibility(status=status, checks=(), sensitive_media=sensitive_media, at=moment)

    prior = dict(previous or {})
    results: list[CheckResult] = []
    for name in CHECK_NAMES:
        measure = checks.get(name)
        if measure is None:
            continue
        if sensitive_media and name == "search-ban":
            results.append(
                CheckResult(
                    name,
                    Result.UNKNOWN,
                    evidence="sensitive media is on, so search cannot distinguish a ban",
                )
            )
            continue
        first = _named(name, measure())
        if first.result is Result.RESTRICTED:
            results.append(_confirm_restricted(first, _named(name, measure())))
        elif first.result is Result.CLEAR and prior.get(name) is Result.RESTRICTED:
            results.append(_confirm_cleared(first, _named(name, measure())))
        else:
            results.append(first)
    return Visibility(
        status=status,
        checks=tuple(results),
        sensitive_media=sensitive_media,
        at=moment,
    )


def render_visibility(visibility: Visibility) -> str:
    """A short table for the operator, with no account id and no ``banned`` word."""
    lines = [f"status {visibility.status.value}  health {visibility.health}"]
    score = visibility.score
    lines.append("score blank" if score is None else f"score {score} (measured only)")
    for check in visibility.checks:
        lines.append(
            f"  {check.check:<15} {check.result.value:<11} "
            f"{check.confidence.value:<7} {check.evidence}"
        )
    if visibility.sensitive_media:
        lines.append("  sensitive media is on: search-ban is reported as unknown, not restricted")
    return "\n".join(lines)


# ------------------------------------------------------------------ the cache


@dataclass(frozen=True)
class CacheEntry:
    account_id: str
    at: datetime
    visibility: Visibility


def jitter_for(account_id: str) -> timedelta:
    """A deterministic 0-120 minute offset, so checks do not all fall at the same minute."""
    digest = hashlib.sha256(account_id.encode("utf-8")).digest()
    return timedelta(minutes=int.from_bytes(digest[:2], "big") % (JITTER_MINUTES + 1))


class VisibilityCache:
    """One check per account per 24 hours, jittered, in a local JSON file."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("the visibility cache must be an object")
        accounts = payload.get("accounts", {})
        if not isinstance(accounts, dict):
            raise ValueError("accounts must be an object")
        return accounts

    def get(self, account_id: str) -> CacheEntry | None:
        raw = self._read().get(account_id)
        if not isinstance(raw, dict):
            return None
        at = _parse(str(raw.get("at", "")))
        visibility = Visibility.from_dict(raw.get("visibility", {}))
        return CacheEntry(account_id=account_id, at=at, visibility=visibility)

    def record(self, account_id: str, visibility: Visibility) -> CacheEntry:
        if not account_id.strip():
            raise ValueError("an account id is required")
        accounts = self._read()
        accounts[account_id] = {
            "at": _iso(visibility.at),
            "visibility": visibility.to_dict(),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps({"accounts": accounts}, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temporary.replace(self.path)
        return CacheEntry(account_id=account_id, at=visibility.at, visibility=visibility)

    def due(self, account_id: str, *, now: datetime, force: bool = False) -> bool:
        """True when the account may be checked. ``force`` ignores the cache once."""
        if force:
            return True
        entry = self.get(account_id)
        if entry is None:
            return True
        next_at = entry.at + timedelta(hours=CACHE_HOURS) + jitter_for(account_id)
        return _aware(now) >= next_at


# ------------------------------------------------------------------ time helpers


def _aware(moment: datetime) -> datetime:
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("a visibility check needs a timezone-aware datetime")
    return moment.astimezone(timezone.utc)


def _iso(moment: datetime) -> str:
    return _aware(moment).isoformat().replace("+00:00", "Z")


def _parse(text: str) -> datetime:
    if not text:
        raise ValueError("a timestamp is required")
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return _aware(parsed)


__all__ = [
    "ACTIVE",
    "CACHE_HOURS",
    "CHECK_NAMES",
    "JITTER_MINUTES",
    "MIN_POST_AGE",
    "REPLY_LIMIT",
    "REPLY_WINDOW",
    "SEARCH_LIMIT",
    "SUGGESTION_TOP_N",
    "Band",
    "CacheEntry",
    "CheckResult",
    "Confidence",
    "Post",
    "Reply",
    "Result",
    "Status",
    "ThreadRead",
    "Visibility",
    "VisibilityCache",
    "account_status",
    "assess",
    "deboosting",
    "eligible_posts",
    "ghost_ban",
    "jitter_for",
    "render_visibility",
    "search_ban",
    "suggestion_ban",
]
