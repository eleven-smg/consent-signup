"""Fail-safe CAPTCHA detection and the blocked-step contract (#5).

The detector is deliberately separate from solving. It reads semantic facts about a page and
returns a decision; it has no provider, credential, network or token path. The automatic solving
extension is #33 and must use this same decision rather than adding a second detector.

Signals are tried in reliability order: a visible challenge frame, a visible challenge container,
a page-level marker, and finally a bounded wait that the operator must check by eye. An unknown
page is a challenge for control-flow purposes: a false positive costs one operator action, while
a false negative would skip a consent gate.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from ..state import Run, RunState, TransitionError
from .pages import PageSignal, PageState, classify

E_CHALLENGE_PRESENT = "E-CHALLENGE-PRESENT"
CAPTCHA_HELP_URL = "https://en.wikipedia.org/wiki/CAPTCHA"
CONTINUE_LABEL = "I've solved it — continue"
CAPTCHA_PAUSE_SCHEMA = 1

UNKNOWN_REASON = "the page is unrecognised; treated as a challenge so the step cannot be skipped"
TIMEOUT_REASON = (
    "the wait ended without a known clear page; look for a challenge and confirm by eye"
)

#: These exact strings also appear in ADR-0005 and docs/SAFETY.md. A test keeps them identical.
FORBIDDEN_CAPTCHA_BEHAVIOURS: tuple[str, ...] = (
    "Click inside the challenge.",
    "Scroll the challenge aggressively.",
    "Reload the page to dodge the challenge.",
    "Retry the same challenge more than once.",
)

#: Semantic words only. No provider frame id, URL or selector is baked into detection.
CHALLENGE_MARKERS: tuple[str, ...] = (
    "captcha",
    "challenge",
    "arkose",
    "verify you are human",
    "confirm you are human",
    "confirm you're a human",
    "confirm you\u2019re a human",
    "you're a real person",
    "you\u2019re a real person",
    "confirm with face",
    "face liveness",
    "human verification",
    "not a robot",
)


def _normalise(value: str) -> str:
    return " ".join(value.lower().replace("_", " ").replace("-", " ").split())


def _has_marker(*values: str) -> bool:
    haystack = _normalise("\n".join(values))
    return any(_normalise(marker) in haystack for marker in CHALLENGE_MARKERS)


def _string(payload: dict[str, Any], key: str) -> str:
    value = payload.get(key, "")
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string")
    return value


def _boolean(payload: dict[str, Any], key: str, default: bool = False) -> bool:
    value = payload.get(key, default)
    if not isinstance(value, bool):
        raise ValueError(f"{key} must be true or false")
    return value


@dataclass(frozen=True)
class FrameSignal:
    """The accessible facts about one frame. ``src`` is intentionally never read."""

    role: str = ""
    name: str = ""
    visible: bool = True

    @property
    def is_challenge(self) -> bool:
        return self.visible and _has_marker(self.role, self.name)

    def to_dict(self) -> dict[str, Any]:
        return {"role": self.role, "name": self.name, "visible": self.visible}

    @classmethod
    def from_dict(cls, payload: Any) -> FrameSignal:
        if not isinstance(payload, dict):
            raise ValueError("a frame must be an object")
        return cls(
            role=_string(payload, "role"),
            name=_string(payload, "name"),
            visible=_boolean(payload, "visible", True),
        )


@dataclass(frozen=True)
class ContainerSignal:
    """One visible or hidden page container, described without a provider-specific id rule."""

    role: str = ""
    name: str = ""
    text: str = ""
    visible: bool = True

    @property
    def is_challenge(self) -> bool:
        return self.visible and _has_marker(self.role, self.name, self.text)

    def to_dict(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "name": self.name,
            "text": self.text,
            "visible": self.visible,
        }

    @classmethod
    def from_dict(cls, payload: Any) -> ContainerSignal:
        if not isinstance(payload, dict):
            raise ValueError("a container must be an object")
        return cls(
            role=_string(payload, "role"),
            name=_string(payload, "name"),
            text=_string(payload, "text"),
            visible=_boolean(payload, "visible", True),
        )


@dataclass(frozen=True)
class CaptchaObservation:
    """Everything the detector may know at one moment."""

    page: PageSignal
    frames: tuple[FrameSignal, ...] = ()
    containers: tuple[ContainerSignal, ...] = ()
    timed_out: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.page.to_dict(),
            "frames": [frame.to_dict() for frame in self.frames],
            "containers": [container.to_dict() for container in self.containers],
            "timed_out": self.timed_out,
        }

    @classmethod
    def from_dict(cls, payload: Any) -> CaptchaObservation:
        if not isinstance(payload, dict):
            raise ValueError("a CAPTCHA observation must be an object")
        raw_frames = payload.get("frames", [])
        raw_containers = payload.get("containers", [])
        if not isinstance(raw_frames, list) or not isinstance(raw_containers, list):
            raise ValueError("frames and containers must be lists")
        return cls(
            page=PageSignal.from_dict(payload),
            frames=tuple(FrameSignal.from_dict(item) for item in raw_frames),
            containers=tuple(ContainerSignal.from_dict(item) for item in raw_containers),
            timed_out=_boolean(payload, "timed_out"),
        )


class CaptchaSource(str, Enum):
    """The strongest signal that caused the decision."""

    NONE = "none"
    FRAME = "frame"
    CONTAINER = "container"
    PAGE = "page"
    TIMEOUT = "timeout"


@dataclass(frozen=True)
class CaptchaDetection:
    """A fail-safe decision, with a fixed reason safe to show and save."""

    present: bool
    source: CaptchaSource
    reason: str
    confirmation_required: bool = False
    #: A checkpoint or rate limit is blocked too, but it is not renamed a CAPTCHA.
    other_block: str = ""

    def __post_init__(self) -> None:
        if self.present and self.source is CaptchaSource.NONE:
            raise ValueError("a present challenge needs the signal that found it")
        if not self.present and self.source is not CaptchaSource.NONE:
            raise ValueError("a clear page cannot name a challenge source")
        if not self.reason.strip():
            raise ValueError("a CAPTCHA decision needs a reason")
        if not self.present and self.confirmation_required:
            raise ValueError("a clear page cannot require challenge confirmation")
        if self.other_block and (
            self.present or self.source is not CaptchaSource.NONE or self.confirmation_required
        ):
            raise ValueError("another blocking page cannot also be a CAPTCHA detection")

    @property
    def blocked(self) -> bool:
        """Whether the caller must stop, including a non-CAPTCHA checkpoint or rate limit."""
        return self.present or bool(self.other_block)

    @property
    def code(self) -> str:
        return E_CHALLENGE_PRESENT if self.present else ""

    def to_dict(self) -> dict[str, Any]:
        status = "challenge-present" if self.present else (self.other_block or "clear")
        return {
            "status": status,
            "present": self.present,
            "blocked": self.blocked,
            "other_block": self.other_block,
            "source": self.source.value,
            "reason": self.reason,
            "confirmation_required": self.confirmation_required,
            "code": self.code,
        }


def detect_captcha(observation: CaptchaObservation) -> CaptchaDetection:
    """Return the first reliable signal, defaulting to blocked rather than clear."""
    if any(frame.is_challenge for frame in observation.frames):
        return CaptchaDetection(
            present=True,
            source=CaptchaSource.FRAME,
            reason="a visible challenge frame is on the page",
        )

    if any(container.is_challenge for container in observation.containers):
        return CaptchaDetection(
            present=True,
            source=CaptchaSource.CONTAINER,
            reason="a visible challenge container is on the page",
        )

    verdict = classify(observation.page)
    if verdict.state is PageState.CHALLENGE:
        return CaptchaDetection(
            present=True,
            source=CaptchaSource.PAGE,
            reason=verdict.reason,
        )
    if verdict.is_unknown:
        return CaptchaDetection(
            present=True,
            source=CaptchaSource.PAGE,
            reason=UNKNOWN_REASON,
        )
    if verdict.needs_takeover:
        return CaptchaDetection(
            present=False,
            source=CaptchaSource.NONE,
            reason=verdict.reason,
            other_block=verdict.state.value,
        )
    if observation.timed_out:
        return CaptchaDetection(
            present=True,
            source=CaptchaSource.TIMEOUT,
            reason=TIMEOUT_REASON,
            confirmation_required=True,
        )
    return CaptchaDetection(
        present=False,
        source=CaptchaSource.NONE,
        reason=verdict.reason,
    )


def render_captcha_detection(detection: CaptchaDetection) -> str:
    """Render the decision and the persistent blocked-step control."""
    if detection.other_block:
        return (
            f"{detection.other_block}  {detection.reason}\n"
            "step remains blocked; review the visible page"
        )
    if not detection.present:
        return f"clear  {detection.reason}"
    lines = [
        f"{E_CHALLENGE_PRESENT}: {detection.reason}",
        "step captcha is blocked; the browser stays visible and nothing is clicked inside it",
        f"What is a CAPTCHA? {CAPTCHA_HELP_URL}",
        f"Continue control: {CONTINUE_LABEL}",
    ]
    if detection.confirmation_required:
        lines.append(
            "look at the page first: this decision came from a timeout, not a clear marker"
        )
    return "\n".join(lines)


@dataclass(frozen=True)
class CaptchaPause:
    """The restart-safe reason a run is paused at ``captcha``."""

    reason: str
    source: CaptchaSource = CaptchaSource.PAGE
    confirmation_required: bool = False

    def __post_init__(self) -> None:
        if self.source is CaptchaSource.NONE:
            raise ValueError("a CAPTCHA pause needs the signal that caused it")
        if not self.reason.strip():
            raise ValueError("a CAPTCHA pause needs a reason")
        if len(self.reason) > 240:
            raise ValueError("a CAPTCHA pause reason must be at most 240 characters")

    @classmethod
    def from_detection(cls, detection: CaptchaDetection) -> CaptchaPause:
        if not detection.present:
            raise ValueError("a clear page cannot pause for a challenge")
        return cls(
            reason=detection.reason,
            source=detection.source,
            confirmation_required=detection.confirmation_required,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": CAPTCHA_PAUSE_SCHEMA,
            "step": "captcha",
            "state": RunState.PAUSED.value,
            "reason": self.reason,
            "source": self.source.value,
            "confirmation_required": self.confirmation_required,
        }

    @classmethod
    def from_dict(cls, payload: Any) -> CaptchaPause:
        if not isinstance(payload, dict):
            raise ValueError("a CAPTCHA pause must be an object")
        expected = {
            "schema",
            "step",
            "state",
            "reason",
            "source",
            "confirmation_required",
        }
        extra = set(payload) - expected
        if extra:
            raise ValueError(f"unexpected CAPTCHA pause field(s): {', '.join(sorted(extra))}")
        if payload.get("schema") != CAPTCHA_PAUSE_SCHEMA:
            raise ValueError(f"unsupported CAPTCHA pause schema: {payload.get('schema')!r}")
        if payload.get("step") != "captcha" or payload.get("state") != RunState.PAUSED.value:
            raise ValueError("a CAPTCHA pause must say paused at step captcha")
        try:
            source = CaptchaSource(payload.get("source"))
        except ValueError as exc:
            raise ValueError(f"unknown CAPTCHA pause source: {payload.get('source')!r}") from exc
        return cls(
            reason=_string(payload, "reason"),
            source=source,
            confirmation_required=_boolean(payload, "confirmation_required"),
        )

    def save(self, path: str | Path) -> Path:
        """Write atomically beside the checkpoint; the reason survives a hard stop."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n"
        descriptor, temporary = tempfile.mkstemp(
            dir=target.parent, prefix=".captcha-", suffix=".tmp"
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, target)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
        return target

    @classmethod
    def load(cls, path: str | Path) -> CaptchaPause:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def pause_for_captcha(run: Run, detection: CaptchaDetection) -> CaptchaPause:
    """Pause at the CAPTCHA step, never silently enter or advance it."""
    if run.step != "captcha":
        raise TransitionError("a CAPTCHA pause only applies at step captcha")
    if run.state is not RunState.RUNNING:
        raise TransitionError(f"cannot pause for a challenge while {run.state.value!r}")
    pause = CaptchaPause.from_detection(detection)
    run.transition(RunState.PAUSED)
    return pause


def continue_after_captcha(run: Run) -> str | None:
    """Apply the operator's explicit continue control and move to the next step."""
    if run.step != "captcha" or run.state is not RunState.PAUSED:
        raise TransitionError("the CAPTCHA continue control needs a run paused at captcha")
    run.transition(RunState.RUNNING)
    return run.advance()


__all__ = [
    "CAPTCHA_HELP_URL",
    "CAPTCHA_PAUSE_SCHEMA",
    "CONTINUE_LABEL",
    "CHALLENGE_MARKERS",
    "E_CHALLENGE_PRESENT",
    "FORBIDDEN_CAPTCHA_BEHAVIOURS",
    "TIMEOUT_REASON",
    "UNKNOWN_REASON",
    "CaptchaDetection",
    "CaptchaObservation",
    "CaptchaPause",
    "CaptchaSource",
    "ContainerSignal",
    "FrameSignal",
    "continue_after_captcha",
    "detect_captcha",
    "pause_for_captcha",
    "render_captcha_detection",
]
