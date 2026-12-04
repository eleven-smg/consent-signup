"""Deterministic growth report from one saved sample (#62).

No network, no model: medians, percentiles, cadence, format mix, hook buckets and outliers, with
``n`` next to every number so a thin claim is visible. Times are shown in UTC, West Africa Time and
the account's own zone when X actually said where the account is based.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .models import Post, Sample

WAT = timezone(timedelta(hours=1), "WAT")

# Country/region -> IANA zone. Deliberately small and explicit: an unknown place stays unknown.
COUNTRY_ZONES = {
    "united states": "America/New_York",
    "united kingdom": "Europe/London",
    "australia": "Australia/Sydney",
    "new zealand": "Pacific/Auckland",
    "canada": "America/Toronto",
    "nigeria": "Africa/Lagos",
    "ghana": "Africa/Accra",
    "kenya": "Africa/Nairobi",
    "south africa": "Africa/Johannesburg",
    "egypt": "Africa/Cairo",
    "india": "Asia/Kolkata",
    "pakistan": "Asia/Karachi",
    "bangladesh": "Asia/Dhaka",
    "philippines": "Asia/Manila",
    "indonesia": "Asia/Jakarta",
    "malaysia": "Asia/Kuala_Lumpur",
    "singapore": "Asia/Singapore",
    "japan": "Asia/Tokyo",
    "south korea": "Asia/Seoul",
    "china": "Asia/Shanghai",
    "united arab emirates": "Asia/Dubai",
    "saudi arabia": "Asia/Riyadh",
    "israel": "Asia/Jerusalem",
    "turkey": "Europe/Istanbul",
    "germany": "Europe/Berlin",
    "france": "Europe/Paris",
    "spain": "Europe/Madrid",
    "italy": "Europe/Rome",
    "portugal": "Europe/Lisbon",
    "netherlands": "Europe/Amsterdam",
    "belgium": "Europe/Brussels",
    "switzerland": "Europe/Zurich",
    "austria": "Europe/Vienna",
    "ireland": "Europe/Dublin",
    "sweden": "Europe/Stockholm",
    "norway": "Europe/Oslo",
    "denmark": "Europe/Copenhagen",
    "finland": "Europe/Helsinki",
    "poland": "Europe/Warsaw",
    "greece": "Europe/Athens",
    "russia": "Europe/Moscow",
    "ukraine": "Europe/Kyiv",
    "brazil": "America/Sao_Paulo",
    "mexico": "America/Mexico_City",
    "argentina": "America/Argentina/Buenos_Aires",
    "colombia": "America/Bogota",
    "chile": "America/Santiago",
    "peru": "America/Lima",
}

HOOKS = ("question", "number", "list", "how-to", "cta", "bold-claim", "story", "other")


def zone_for(based_in: str | None) -> str | None:
    """Map a displayed place to an IANA zone; ``None`` when the place is not known."""
    if not based_in:
        return None
    text = based_in.casefold()
    for country in sorted(COUNTRY_ZONES, key=len, reverse=True):
        if re.search(rf"(?<![a-z]){re.escape(country)}(?![a-z])", text):
            return COUNTRY_ZONES[country]
    return None


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def _percentile(values: list[float], percentile: float) -> float | None:
    """Nearest-rank percentile, so every result is an observed value."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(percentile / 100 * len(ordered)))
    return ordered[min(rank, len(ordered)) - 1]


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 6)


def hook_of(caption: str) -> tuple[str, str]:
    """Bucket the first line with a small, printed rule. No model."""
    line = caption.strip().splitlines()[0].strip() if caption.strip() else ""
    if not line:
        return "other", "empty"
    lowered = line.casefold()
    if line.endswith("?"):
        return "question", "ends with ?"
    if re.match(r"^\s*(?:[-*•]|\d+[.)])\s", line) or "\n- " in caption:
        return "list", "starts with a bullet or number"
    if lowered.startswith("how to") or " how i " in f" {lowered} ":
        return "how-to", "starts with how to / contains how i"
    if any(word in lowered for word in ("follow", "comment", "share", "subscribe", "link in bio")):
        return "cta", "contains a call to action"
    if re.search(r"\d", line[:24]):
        return "number", "a digit in the first 24 characters"
    if any(word in lowered for word in ("never", "always", "nobody", "everyone", "stop ", "truth")):
        return "bold-claim", "contains a strong claim word"
    if re.match(r"^(i |when i|yesterday|last (?:week|month|year))", lowered):
        return "story", "starts with a first-person time marker"
    return "other", "no rule fired"


def local_hour(post: Post, zone: str | None) -> int:
    """The account's local hour when the zone is known, else the WAT hour."""
    local = post.local_time(zone)
    return local.hour if local is not None else post.posted_at.astimezone(WAT).hour


def format_of(post: Post) -> str:
    if post.kind in ("quote", "repost", "reply"):
        return post.kind
    if not post.media:
        return "text"
    if any(item.kind == "video" for item in post.media):
        return "video"
    if len(post.media) > 1:
        return "carousel"
    return "image"


def caption_bucket(post: Post) -> str:
    length = len(post.caption)
    if length == 0:
        return "empty"
    if length <= 80:
        return "1-80"
    if length <= 160:
        return "81-160"
    if length <= 280:
        return "161-280"
    return "281+"


@dataclass(frozen=True)
class Report:
    handle: str
    followers: int | None
    zone: str | None
    zone_source: str
    posts: int
    engagement: dict[str, Any] = field(default_factory=dict)
    cadence: dict[str, Any] = field(default_factory=dict)
    formats: dict[str, Any] = field(default_factory=dict)
    hooks: dict[str, int] = field(default_factory=dict)
    outliers: dict[str, Any] = field(default_factory=dict)
    growth: dict[str, Any] = field(default_factory=dict)
    window: dict[str, str | None] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "handle": self.handle,
            "followers": self.followers,
            "zone": self.zone,
            "zone_source": self.zone_source,
            "posts": self.posts,
            "engagement": self.engagement,
            "cadence": self.cadence,
            "formats": self.formats,
            "hooks": self.hooks,
            "outliers": self.outliers,
            "growth": self.growth,
            "window": self.window,
        }


def _engagement_block(posts: list[Post], followers: int | None) -> dict[str, Any]:
    rates = [rate for post in posts if (rate := post.engagement(followers)) is not None]
    views = [rate for post in posts if (rate := post.views_per_follower(followers)) is not None]
    return {
        "n": len(rates),
        "missing": len(posts) - len(rates),
        "median": _round(_median(rates)),
        "p10": _round(_percentile(rates, 10)),
        "p90": _round(_percentile(rates, 90)),
        "views_n": len(views),
        "views_median": _round(_median(views)),
    }


def _cadence_block(posts: list[Post], zone: str | None, followers: int | None) -> dict[str, Any]:
    ordered = sorted(posts, key=lambda item: item.posted_at)
    if len(ordered) < 2:
        return {
            "n": len(ordered),
            "per_week": None,
            "median_gap_hours": None,
            "longest_gap_hours": None,
            "by_local_hour": {},
            "by_wat_hour": {},
            "top_slots": [],
            "slot_basis": "none",
        }

    span_days = (ordered[-1].posted_at - ordered[0].posted_at).total_seconds() / 86400
    gaps = [
        (right.posted_at - left.posted_at).total_seconds() / 3600
        for left, right in zip(ordered, ordered[1:], strict=False)
    ]

    local_hours: Counter[int] = Counter()
    wat_hours: Counter[int] = Counter()
    engagement_by_hour: dict[int, list[float]] = defaultdict(list)
    for post in ordered:
        wat = post.posted_at.astimezone(WAT)
        wat_hours[wat.hour] += 1
        if zone:
            try:
                local = post.posted_at.astimezone(ZoneInfo(zone))
            except ZoneInfoNotFoundError:
                local = None
            if local is not None:
                local_hours[local.hour] += 1
                rate = post.engagement(followers)
                if rate is not None:
                    engagement_by_hour[local.hour].append(rate)

    top = sorted(
        (
            (hour, _median(rates), len(rates))
            for hour, rates in engagement_by_hour.items()
            if len(rates) >= 2
        ),
        key=lambda row: (-(row[1] or 0), row[0]),
    )[:3]

    return {
        "n": len(ordered),
        "per_week": _round(len(ordered) / span_days * 7) if span_days > 0 else None,
        "median_gap_hours": _round(_median(gaps)),
        "longest_gap_hours": _round(max(gaps)),
        "by_local_hour": dict(sorted(local_hours.items())),
        "by_wat_hour": dict(sorted(wat_hours.items())),
        "top_slots": [
            {"local_hour": hour, "median_engagement": _round(rate), "n": count}
            for hour, rate, count in top
        ],
        "slot_basis": "local" if zone else "none",
    }


def build_report(
    sample: Sample,
    *,
    snapshots: list[dict[str, Any]] | None = None,
) -> Report:
    """Everything that can be computed from the sample, with no guesswork."""
    posts = list(sample.posts)
    followers = sample.profile.followers
    zone = zone_for(sample.profile.based_in)

    formats: dict[str, Any] = {}
    by_format: dict[str, list[Post]] = defaultdict(list)
    for post in posts:
        by_format[format_of(post)].append(post)
    for name, group in sorted(by_format.items()):
        rates = [rate for post in group if (rate := post.engagement(followers)) is not None]
        formats[name] = {
            "n": len(group),
            "share": round(len(group) / len(posts), 4) if posts else 0.0,
            "median_engagement": _round(_median(rates)),
            "median_caption": _median([float(len(post.caption)) for post in group]),
        }

    hooks: Counter[str] = Counter()
    for post in posts:
        hooks[hook_of(post.caption)[0]] += 1

    scored = [(rate, post) for post in posts if (rate := post.engagement(followers)) is not None]
    outliers: dict[str, Any]
    if not scored:
        outliers = {"n": 0, "note": "no engagement metrics"}
    else:
        scored.sort(key=lambda pair: pair[0], reverse=True)
        take = max(1, math.ceil(len(scored) * 0.1))
        top = scored[:take]
        outliers = {
            "n": len(top),
            "threshold": _round(min(rate for rate, _ in top)),
            "formats": dict(Counter(format_of(post) for _, post in top)),
            "hooks": dict(Counter(hook_of(post.caption)[0] for _, post in top)),
            "caption_buckets": dict(Counter(caption_bucket(post) for _, post in top)),
            "local_hours": dict(Counter(local_hour(post, zone) for _, post in top)),
        }

    growth: dict[str, Any]
    history = sorted(
        (item for item in (snapshots or []) if isinstance(item.get("captured_at"), str)),
        key=lambda item: item["captured_at"],
    )
    if len(history) < 2:
        growth = {"samples": len(history), "note": "single sample: no growth signal"}
    else:
        first, last = history[0], history[-1]
        try:
            start = datetime.fromisoformat(str(first["captured_at"]).replace("Z", "+00:00"))
            end = datetime.fromisoformat(str(last["captured_at"]).replace("Z", "+00:00"))
        except ValueError:
            growth = {"samples": len(history), "note": "snapshot timestamps are not parseable"}
        else:
            days = (end - start).total_seconds() / 86400
            follower_delta = (
                last["followers"] - first["followers"]
                if isinstance(last.get("followers"), int)
                and isinstance(first.get("followers"), int)
                else None
            )
            post_delta = (
                last["posts"] - first["posts"]
                if isinstance(last.get("posts"), int) and isinstance(first.get("posts"), int)
                else None
            )
            growth = {
                "samples": len(history),
                "days": round(days, 3),
                "followers_per_day": _round(follower_delta / days)
                if follower_delta is not None and days > 0
                else None,
                "posts_per_day": _round(post_delta / days)
                if post_delta is not None and days > 0
                else None,
            }

    window = {
        "first": posts[0].posted_at.isoformat().replace("+00:00", "Z") if posts else None,
        "last": posts[-1].posted_at.isoformat().replace("+00:00", "Z") if posts else None,
    }

    return Report(
        handle=sample.profile.handle,
        followers=followers,
        zone=zone,
        zone_source=sample.profile.based_in_source,
        posts=len(posts),
        engagement=_engagement_block(posts, followers),
        cadence=_cadence_block(posts, zone, followers),
        formats=formats,
        hooks={name: hooks.get(name, 0) for name in HOOKS},
        outliers=outliers,
        growth=growth,
        window=window,
    )


def _fmt(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return str(value)


def render_report(report: Report) -> str:
    """A compact text report. Every block prints its ``n``."""
    lines = [
        f"@{report.handle}",
        f"followers  {_fmt(report.followers)}   posts sampled  {report.posts}",
        f"zone       {report.zone or 'unknown'}  (source: {report.zone_source})",
        f"window     {report.window.get('first') or '-'} .. {report.window.get('last') or '-'}",
        "",
        "engagement (per follower)",
        f"  median {_fmt(report.engagement.get('median'))}"
        f"  p10 {_fmt(report.engagement.get('p10'))}"
        f"  p90 {_fmt(report.engagement.get('p90'))}  n {report.engagement.get('n')}"
        f"  missing {report.engagement.get('missing')}",
        f"  views median {_fmt(report.engagement.get('views_median'))}"
        f"  n {report.engagement.get('views_n')}",
        "",
        "cadence",
        f"  posts/week {_fmt(report.cadence.get('per_week'))}"
        f"  median gap h {_fmt(report.cadence.get('median_gap_hours'))}"
        f"  longest gap h {_fmt(report.cadence.get('longest_gap_hours'))}",
        "  top local slots: "
        + (
            ", ".join(
                f"{row['local_hour']:02d}:00 "
                f"(median {_fmt(row['median_engagement'])}, n {row['n']})"
                for row in report.cadence.get("top_slots", [])
            )
            or "none (need at least two posts per hour)"
        ),
        "",
        "formats",
    ]
    for name, row in report.formats.items():
        lines.append(
            f"  {name:<8} n {row['n']:<3} share {row['share']:.2f}"
            f"  median eng {_fmt(row['median_engagement'])}"
            f"  median caption {_fmt(row['median_caption'])}"
        )
    if not report.formats:
        lines.append("  no posts")

    lines += ["", "hooks"]
    for name, count in report.hooks.items():
        lines.append(f"  {name:<11} {count}")

    lines += ["", "outliers (top decile)"]
    if report.outliers.get("n"):
        lines.append(
            f"  n {report.outliers['n']}  threshold {_fmt(report.outliers.get('threshold'))}"
        )
        for key in ("formats", "hooks", "caption_buckets", "local_hours"):
            shared = report.outliers.get(key) or {}
            if shared:
                lines.append(f"  {key}: " + ", ".join(f"{k}={v}" for k, v in shared.items()))
    else:
        lines.append(f"  {report.outliers.get('note', 'none')}")

    lines += ["", "growth"]
    if report.growth.get("note"):
        lines.append(f"  {report.growth['note']}")
    else:
        lines.append(
            f"  samples {report.growth.get('samples')}  days {_fmt(report.growth.get('days'))}"
            f"  followers/day {_fmt(report.growth.get('followers_per_day'))}"
            f"  posts/day {_fmt(report.growth.get('posts_per_day'))}"
        )
    return "\n".join(lines) + "\n"
