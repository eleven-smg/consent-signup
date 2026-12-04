"""Turn the browser layer's JSON into typed samples (#61).

The shape is the one the visible browser will hand over, but nothing here needs a browser: a
fixture file goes through exactly the same functions, which is what makes the pipeline testable.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
from typing import Any

from .models import LabError, Media, Post, Profile, Sample, as_utc


def _text(value: Any, name: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise LabError(f"{name} must be a string")
    return value


def _optional_count(value: Any, name: str) -> int | None:
    if value is None or value == "":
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


def _moment(value: Any, name: str) -> datetime:
    if isinstance(value, datetime):
        return as_utc(value)
    if not isinstance(value, str) or not value.strip():
        raise LabError(f"{name} must be an ISO timestamp")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise LabError(f"{name} is not an ISO timestamp: {value!r}") from exc
    return as_utc(parsed)


def _strings(value: Any, name: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if not isinstance(value, Iterable):
        raise LabError(f"{name} must be a list of strings")
    items = []
    for item in value:
        if not isinstance(item, str):
            raise LabError(f"{name} must contain only strings")
        items.append(item)
    return tuple(items)


def parse_media(payload: Mapping[str, Any], *, position: int | None = None) -> Media:
    if not isinstance(payload, Mapping):
        raise LabError("media must be an object")
    place = position if position is not None else int(payload.get("position") or 1)
    duration = payload.get("duration_s")
    return Media(
        position=place,
        kind=_text(payload.get("kind") or "image", "media.kind"),
        width=_optional_count(payload.get("width"), "media.width"),
        height=_optional_count(payload.get("height"), "media.height"),
        aspect_source=_text(payload.get("aspect_source") or "unknown", "media.aspect_source"),
        duration_s=float(duration) if duration is not None else None,
        alt_text=_text(payload.get("alt_text"), "media.alt_text"),
    )


def parse_post(payload: Mapping[str, Any]) -> Post:
    if not isinstance(payload, Mapping):
        raise LabError("each post must be an object")
    post_id = payload.get("id")
    if not isinstance(post_id, str) or not post_id.strip():
        raise LabError("a post needs an id")

    counts: dict[str, int | None] = {}
    raw_counts = payload.get("counts") or {}
    if not isinstance(raw_counts, Mapping):
        raise LabError("counts must be an object")
    for key, value in raw_counts.items():
        counts[str(key)] = _optional_count(value, f"counts.{key}")

    media_payload = payload.get("media") or []
    if not isinstance(media_payload, Iterable) or isinstance(media_payload, (str, bytes)):
        raise LabError("media must be a list")
    media = tuple(
        parse_media(item, position=index) for index, item in enumerate(media_payload, start=1)
    )

    return Post(
        id=post_id.strip(),
        posted_at=_moment(payload.get("posted_at"), "posted_at"),
        kind=_text(payload.get("kind") or "post", "post.kind"),
        url=_text(payload.get("url"), "post.url"),
        caption=_text(payload.get("caption"), "post.caption"),
        counts=counts,
        media=media,
        hashtags=_strings(payload.get("hashtags"), "post.hashtags"),
        mentions=_strings(payload.get("mentions"), "post.mentions"),
        links=_strings(payload.get("links"), "post.links"),
        is_pinned=bool(payload.get("is_pinned") or False),
    )


def parse_profile(payload: Mapping[str, Any]) -> Profile:
    if not isinstance(payload, Mapping):
        raise LabError("profile must be an object")
    handle = payload.get("handle")
    if not isinstance(handle, str) or not handle.strip():
        raise LabError("a profile needs a handle")
    return Profile(
        handle=handle,
        display_name=_text(payload.get("display_name"), "profile.display_name"),
        bio=_text(payload.get("bio"), "profile.bio"),
        location=_text(payload.get("location"), "profile.location"),
        website=_text(payload.get("website"), "profile.website"),
        joined=_text(payload.get("joined"), "profile.joined") or None,
        followers=_optional_count(payload.get("followers"), "profile.followers"),
        following=_optional_count(payload.get("following"), "profile.following"),
        posts=_optional_count(payload.get("posts"), "profile.posts"),
        verified=bool(payload.get("verified") or False),
        has_avatar=bool(payload.get("has_avatar") or False),
        has_banner=bool(payload.get("has_banner") or False),
        based_in=_text(payload.get("based_in"), "profile.based_in") or None,
        based_in_source=_text(
            payload.get("based_in_source") or "unknown", "profile.based_in_source"
        ),
    )


def parse_sample(payload: Mapping[str, Any]) -> Sample:
    if not isinstance(payload, Mapping):
        raise LabError("a sample must be an object")
    profile_payload = payload.get("profile")
    if not isinstance(profile_payload, Mapping):
        raise LabError("a sample needs a profile object")
    posts_payload = payload.get("posts") or []
    if not isinstance(posts_payload, Iterable) or isinstance(posts_payload, (str, bytes)):
        raise LabError("posts must be a list")
    captured = payload.get("captured_at")
    return Sample(
        profile=parse_profile(profile_payload),
        posts=tuple(parse_post(item) for item in posts_payload),
        captured_at=_moment(captured, "captured_at")
        if captured is not None
        else datetime.now(tz=timezone.utc),
    )
