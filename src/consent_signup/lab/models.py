"""Typed public facts for one sampled account (#61)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from math import gcd
from typing import Any

E_LAB_INVALID = "E-LAB-INVALID"

HANDLE_PATTERN = re.compile(r"^[A-Za-z0-9_]{1,15}$")
MEDIA_KINDS = ("image", "video", "gif")
POST_KINDS = ("post", "reply", "repost", "quote")
BASED_IN_SOURCES = ("about-panel", "profile-field", "unknown")
COUNT_KEYS = ("reply", "repost", "like", "quote", "view")


class LabError(RuntimeError):
    """The sample is malformed or cannot be stored."""

    code = E_LAB_INVALID

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code or type(self).code


def clean_handle(value: str) -> str:
    """Accept ``@devine`` or a profile URL fragment; return the bare handle."""
    handle = value.strip().lstrip("@")
    if handle.startswith("https://") or handle.startswith("http://"):
        handle = handle.rstrip("/").rsplit("/", 1)[-1].lstrip("@")
    if not HANDLE_PATTERN.match(handle):
        raise LabError(f"not a valid X handle: {value!r}")
    return handle


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _count(value: Any, name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise LabError(f"{name} must be a number, not a boolean")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise LabError(f"{name} must be an integer or null") from exc
    if number < 0:
        raise LabError(f"{name} cannot be negative")
    return number


@dataclass(frozen=True)
class Media:
    """One attachment. No bytes are ever stored, only the public shape."""

    position: int
    kind: str = "image"
    width: int | None = None
    height: int | None = None
    aspect_source: str = "unknown"
    duration_s: float | None = None
    alt_text: str = ""

    def __post_init__(self) -> None:
        if self.position < 1:
            raise LabError("media position starts at 1")
        if self.kind not in MEDIA_KINDS:
            raise LabError(f"media kind must be one of {', '.join(MEDIA_KINDS)}")
        if self.aspect_source not in ("natural", "rendered", "unknown"):
            raise LabError("aspect_source must be natural, rendered or unknown")
        if self.width is not None and self.width < 1:
            raise LabError("media width must be positive")
        if self.height is not None and self.height < 1:
            raise LabError("media height must be positive")
        if self.duration_s is not None and self.duration_s < 0:
            raise LabError("media duration cannot be negative")

    @property
    def aspect_ratio(self) -> str:
        if not self.width or not self.height:
            return "unknown"
        divisor = gcd(self.width, self.height)
        return f"{self.width // divisor}:{self.height // divisor}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "position": self.position,
            "kind": self.kind,
            "width": self.width,
            "height": self.height,
            "aspect_ratio": self.aspect_ratio,
            "aspect_source": self.aspect_source,
            "duration_s": self.duration_s,
            "alt_text": self.alt_text,
        }


@dataclass(frozen=True)
class Post:
    """One public post, newest or oldest, with every optional count kept as ``None``."""

    id: str
    posted_at: datetime
    kind: str = "post"
    url: str = ""
    caption: str = ""
    counts: dict[str, int | None] = field(default_factory=dict)
    media: tuple[Media, ...] = ()
    hashtags: tuple[str, ...] = ()
    mentions: tuple[str, ...] = ()
    links: tuple[str, ...] = ()
    is_pinned: bool = False

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise LabError("a post needs an id")
        if self.kind not in POST_KINDS:
            raise LabError(f"post kind must be one of {', '.join(POST_KINDS)}")
        unknown = set(self.counts) - set(COUNT_KEYS)
        if unknown:
            raise LabError(f"unknown count(s): {', '.join(sorted(unknown))}")
        for key, value in self.counts.items():
            _count(value, key)
        ordered = tuple(sorted(self.media, key=lambda item: item.position))
        object.__setattr__(self, "media", ordered)
        object.__setattr__(self, "posted_at", as_utc(self.posted_at))

    def local_time(self, zone: str | None) -> datetime | None:
        if not zone:
            return None
        try:
            from zoneinfo import ZoneInfo
        except ImportError:  # pragma: no cover - Python 3.9+
            return None
        return self.posted_at.astimezone(ZoneInfo(zone))

    def engagement(self, followers: int | None) -> float | None:
        """(likes + replies + reposts + quotes) / followers, or ``None``."""
        if not followers or followers < 1:
            return None
        parts = [self.counts.get(key) for key in ("like", "reply", "repost", "quote")]
        known = [value for value in parts if value is not None]
        if not known:
            return None
        return sum(known) / followers

    def views_per_follower(self, followers: int | None) -> float | None:
        views = self.counts.get("view")
        if not followers or followers < 1 or views is None:
            return None
        return views / followers

    def first_line(self) -> str:
        return self.caption.strip().splitlines()[0].strip() if self.caption.strip() else ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "posted_at": self.posted_at.isoformat().replace("+00:00", "Z"),
            "kind": self.kind,
            "url": self.url,
            "caption": self.caption,
            "counts": dict(self.counts),
            "media": [item.to_dict() for item in self.media],
            "hashtags": list(self.hashtags),
            "mentions": list(self.mentions),
            "links": list(self.links),
            "is_pinned": self.is_pinned,
        }


@dataclass(frozen=True)
class Profile:
    """The public profile at capture time. ``based_in`` is only what X actually showed."""

    handle: str
    display_name: str = ""
    bio: str = ""
    location: str = ""
    website: str = ""
    joined: str | None = None
    followers: int | None = None
    following: int | None = None
    posts: int | None = None
    verified: bool = False
    has_avatar: bool = False
    has_banner: bool = False
    based_in: str | None = None
    based_in_source: str = "unknown"

    def __post_init__(self) -> None:
        object.__setattr__(self, "handle", clean_handle(self.handle))
        if self.based_in_source not in BASED_IN_SOURCES:
            raise LabError("based_in_source must be about-panel, profile-field or unknown")
        if self.based_in is None and self.based_in_source != "unknown":
            raise LabError("based_in_source needs a based_in value")
        if self.based_in is not None and self.based_in_source == "unknown":
            object.__setattr__(self, "based_in_source", "profile-field")
        for name in ("followers", "following", "posts"):
            value = getattr(self, name)
            if value is not None and value < 0:
                raise LabError(f"{name} cannot be negative")

    def to_dict(self) -> dict[str, Any]:
        return {
            "handle": self.handle,
            "display_name": self.display_name,
            "bio": self.bio,
            "location": self.location,
            "website": self.website,
            "joined": self.joined,
            "followers": self.followers,
            "following": self.following,
            "posts": self.posts,
            "verified": self.verified,
            "has_avatar": self.has_avatar,
            "has_banner": self.has_banner,
            "based_in": self.based_in,
            "based_in_source": self.based_in_source,
        }


@dataclass(frozen=True)
class Sample:
    """One capture: a profile, its public posts and when the operator took it."""

    profile: Profile
    posts: tuple[Post, ...] = ()
    captured_at: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))

    def __post_init__(self) -> None:
        object.__setattr__(self, "captured_at", as_utc(self.captured_at))
        object.__setattr__(
            self, "posts", tuple(sorted(self.posts, key=lambda item: item.posted_at))
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "captured_at": self.captured_at.isoformat().replace("+00:00", "Z"),
            "profile": self.profile.to_dict(),
            "posts": [post.to_dict() for post in self.posts],
        }
