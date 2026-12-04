"""Redacted, provider-agnostic brief for a model the operator chooses (#63).

The tool never calls a model by itself. ``build_brief`` produces the prompt; ``analyse`` takes a
``Callable[[str], str]`` so a test (or the operator) supplies the provider. That keeps cost, keys
and provider choice out of the tool, and keeps the suite offline.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..redact import redact
from .models import Sample
from .report import Report

MAX_CAPTIONS = 30
MAX_CAPTION_CHARS = 200

_MENTION = re.compile(r"@[A-Za-z0-9_]{1,15}")
_LINK = re.compile(r"https?://\S+")


def strip_handles(text: str) -> str:
    """Remove @handles and links; the pattern matters, the identity does not."""
    return _LINK.sub("[link]", _MENTION.sub("[account]", text)).strip()


def _caption(post_caption: str) -> str:
    line = post_caption.strip().splitlines()[0].strip() if post_caption.strip() else ""
    # Redact secrets first: an email contains an @ and would otherwise be mangled into a
    # half-handle before the redactor ever saw it.
    return strip_handles(redact(line))[:MAX_CAPTION_CHARS]


@dataclass(frozen=True)
class Brief:
    handle: str
    system: str
    prompt: str
    schema: dict[str, Any] = field(default_factory=dict)
    facts: dict[str, Any] = field(default_factory=dict)
    captions: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "handle": self.handle,
            "system": self.system,
            "prompt": self.prompt,
            "schema": self.schema,
            "facts": self.facts,
            "captions": list(self.captions),
        }


_SYSTEM = (
    "You are a social growth analyst. You explain why an account's posts travel, using only the "
    "computed facts and captions provided. You do not invent metrics, and you never advise copying "
    "someone else's posts; you describe patterns the operator can apply to their own material."
)

_SCHEMA = {
    "type": "object",
    "required": ["pillars", "hooks", "cadence", "formats", "avoid", "seven_day_plan"],
    "properties": {
        "pillars": {"type": "array", "items": {"type": "string"}},
        "hooks": {"type": "array", "items": {"type": "string"}},
        "cadence": {"type": "string"},
        "formats": {"type": "array", "items": {"type": "string"}},
        "avoid": {"type": "array", "items": {"type": "string"}},
        "seven_day_plan": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "string"},
    },
}


def _captions(sample: Sample, report: Report) -> tuple[str, ...]:
    followers = sample.profile.followers
    scored = [
        (rate, post)
        for post in sample.posts
        if (rate := post.engagement(followers)) is not None and post.caption.strip()
    ]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    if not scored:
        scored = [(0.0, post) for post in reversed(sample.posts) if post.caption.strip()]
    return tuple(_caption(post.caption) for _, post in scored[:MAX_CAPTIONS])


def build_brief(sample: Sample, report: Report) -> Brief:
    """Computed facts, at most 30 short captions, and the questions worth asking."""
    facts = report.to_dict()
    captions = _captions(sample, report)

    lines = [
        f"Account: @{report.handle}",
        f"Followers: {report.followers if report.followers is not None else 'unknown'}",
        f"Based in: {sample.profile.based_in or 'unknown'} "
        f"(source: {report.zone_source}; zone: {report.zone or 'unknown'})",
        f"Posts sampled: {report.posts}",
        "",
        "Computed facts (do not recompute; use these numbers):",
        json.dumps(facts, indent=2, sort_keys=True),
        "",
        "Representative captions (first line, handles and links removed):",
    ]
    for index, caption in enumerate(captions, start=1):
        lines.append(f"{index}. {caption}")

    lines += [
        "",
        "Answer in these sections:",
        "1. Content pillars: three to five themes this account keeps returning to, each with the "
        "evidence you used.",
        "2. Hooks: the opening patterns that appear in the top decile, with counts from the facts.",
        "3. Cadence: the local hours and days the data supports, and how confident you "
        "are given n.",
        "4. Formats: which formats to keep, which to drop, and why.",
        "5. Do not copy: three things about this account that a new account should not imitate.",
        "6. Seven-day plan: one concrete action per day for a new account in the same niche.",
        "",
        "Rules: describe the pattern, do not copy the posts. If a number is missing or n is small, "
        "say so instead of guessing. No engagement advice that requires automation or "
        "fake accounts.",
    ]

    prompt = redact("\n".join(lines))
    return Brief(
        handle=report.handle,
        system=_SYSTEM,
        prompt=prompt,
        schema=_SCHEMA,
        facts=facts,
        captions=captions,
    )


def analyse(brief: Brief, provider: Callable[[str], str]) -> str:
    """Send the prompt to an operator-supplied provider. Never called by the CLI."""
    return provider(brief.prompt)
