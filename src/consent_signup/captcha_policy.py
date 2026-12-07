"""Persistent CAPTCHA policy and typed, secret-free solve records (#33).

This module deliberately has no browser, provider or network dependency. The run state imports
these value types, so they must stay independent of :mod:`consent_signup.state`.

A setting contains a mode and two finite budgets, never a key. An attempt contains public accounting
facts, never a provider response or token. Unknown fields are rejected on read so a hand-edited
``token`` cannot silently become part of a checkpoint.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from enum import Enum
from pathlib import Path
from typing import Any

CAPTCHA_SETTINGS_SCHEMA = 1
DEFAULT_CAPTCHA_SETTINGS = Path("data/captcha-settings.json")
_SERVICE = "consent-signup"
CAPTCHA_SECRET = f"{_SERVICE}/captcha"

E_CAPTCHA_SETTINGS = "E-CAPTCHA-SETTINGS"
E_CAPTCHA_KEY = "E-CAPTCHA-KEY"
E_CAPTCHA_HEADLESS = "E-CAPTCHA-HEADLESS"
E_CAPTCHA_PIN = "E-CAPTCHA-PIN"
E_CAPTCHA_BUDGET = "E-CAPTCHA-BUDGET"
E_CAPTCHA_FAILED = "E-CAPTCHA-FAILED"
E_CAPTCHA_MODE = "E-CAPTCHA-MODE"
E_CAPTCHA_BUSY = "E-CAPTCHA-BUSY"

_PROVIDER = re.compile(r"^[a-z][a-z0-9-]{0,31}$")
_STEP = re.compile(r"^[a-z][a-z0-9-]{0,31}$")
_CHALLENGE_REF = re.compile(r"^[0-9a-f]{64}$")


class CaptchaMode(str, Enum):
    """The saved switch. ``manual`` is the default; ``auto`` stays on until changed."""

    OFF = "off"
    MANUAL = "manual"
    AUTO = "auto"


class SolveOutcome(str, Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class CaptchaError(RuntimeError):
    """A policy refusal with a stable, user-facing code."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = code

    def __str__(self) -> str:
        return f"{self.code}: {super().__str__()}"


def _integer(value: Any, name: str, *, minimum: int) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer of at least {minimum}")
    return value


def _cost(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("estimated_cost_usd must be a decimal string")
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("estimated_cost_usd must be a decimal string") from exc
    if not parsed.is_finite() or parsed < 0:
        raise ValueError("estimated_cost_usd must be finite and non-negative")
    return format(parsed.normalize(), "f")


def challenge_reference(public_facts: str) -> str:
    """Hash public frame facts for retry detection. Never pass a token or provider response."""
    import hashlib

    if not public_facts.strip():
        raise ValueError("a challenge reference needs public frame facts")
    return hashlib.sha256(public_facts.encode("utf-8")).hexdigest()


def _check_challenge_ref(value: Any) -> str:
    if not isinstance(value, str) or not _CHALLENGE_REF.fullmatch(value):
        raise ValueError("challenge_ref must be a SHA-256 hash of public frame facts")
    return value


@dataclass(frozen=True)
class CaptchaSettings:
    """The operator's saved switch and finite budgets."""

    mode: CaptchaMode = CaptchaMode.MANUAL
    max_solves: int = 3
    max_consecutive_failures: int = 2

    def __post_init__(self) -> None:
        if not isinstance(self.mode, CaptchaMode):
            raise ValueError("mode must be off, manual or auto")
        _integer(self.max_solves, "max_solves", minimum=1)
        _integer(self.max_consecutive_failures, "max_consecutive_failures", minimum=1)

    def with_mode(self, mode: CaptchaMode | str) -> CaptchaSettings:
        """Return a new setting; nothing is saved until :meth:`save` is called."""
        try:
            chosen = mode if isinstance(mode, CaptchaMode) else CaptchaMode(mode)
        except ValueError as exc:
            raise ValueError("mode must be off, manual or auto") from exc
        return replace(self, mode=chosen)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": CAPTCHA_SETTINGS_SCHEMA,
            "captcha": {
                "solve": self.mode.value,
                "max_solves": self.max_solves,
                "max_consecutive_failures": self.max_consecutive_failures,
            },
        }

    @classmethod
    def from_dict(cls, payload: Any) -> CaptchaSettings:
        if not isinstance(payload, dict):
            raise ValueError("CAPTCHA settings must be an object")
        if set(payload) != {"schema", "captcha"}:
            raise ValueError("CAPTCHA settings allow only schema and captcha")
        if payload.get("schema") != CAPTCHA_SETTINGS_SCHEMA:
            raise ValueError(f"unsupported CAPTCHA settings schema: {payload.get('schema')!r}")
        raw = payload.get("captcha")
        if not isinstance(raw, dict) or set(raw) != {
            "solve",
            "max_solves",
            "max_consecutive_failures",
        }:
            raise ValueError("captcha needs solve and both budget values, with no extra fields")
        try:
            mode = CaptchaMode(raw.get("solve"))
        except ValueError as exc:
            raise ValueError("captcha.solve must be off, manual or auto") from exc
        try:
            return cls(
                mode=mode,
                max_solves=_integer(raw.get("max_solves"), "max_solves", minimum=1),
                max_consecutive_failures=_integer(
                    raw.get("max_consecutive_failures"),
                    "max_consecutive_failures",
                    minimum=1,
                ),
            )
        except ValueError as exc:
            raise ValueError(f"invalid CAPTCHA budget: {exc}") from exc

    def save(self, path: str | Path = DEFAULT_CAPTCHA_SETTINGS) -> Path:
        """Persist atomically. The file contains no credential and is not a secret store."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n"
        descriptor, temporary = tempfile.mkstemp(
            dir=target.parent, prefix=".captcha-settings-", suffix=".tmp"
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
    def load(cls, path: str | Path = DEFAULT_CAPTCHA_SETTINGS) -> CaptchaSettings:
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise CaptchaError(
                f"CAPTCHA settings are not valid JSON: {exc}", code=E_CAPTCHA_SETTINGS
            ) from exc
        try:
            return cls.from_dict(payload)
        except ValueError as exc:
            raise CaptchaError(str(exc), code=E_CAPTCHA_SETTINGS) from exc

    @classmethod
    def load_or_default(cls, path: str | Path = DEFAULT_CAPTCHA_SETTINGS) -> CaptchaSettings:
        if not Path(path).exists():
            return cls()
        return cls.load(path)


@dataclass(frozen=True)
class SolveAttempt:
    """One redacted accounting record. There is intentionally no token or key attribute."""

    provider: str
    step: str
    challenge_ref: str
    attempt: int
    duration_ms: int
    outcome: SolveOutcome
    estimated_cost_usd: str = "0"

    def __post_init__(self) -> None:
        if not _PROVIDER.fullmatch(self.provider):
            raise ValueError("provider must be a short lower-case identifier")
        if not _STEP.fullmatch(self.step):
            raise ValueError("step must be a short lower-case identifier")
        _check_challenge_ref(self.challenge_ref)
        _integer(self.attempt, "attempt", minimum=1)
        _integer(self.duration_ms, "duration_ms", minimum=0)
        if not isinstance(self.outcome, SolveOutcome):
            raise ValueError("outcome must be succeeded or failed")
        object.__setattr__(self, "estimated_cost_usd", _cost(self.estimated_cost_usd))

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "step": self.step,
            "challenge_ref": self.challenge_ref,
            "attempt": self.attempt,
            "duration_ms": self.duration_ms,
            "outcome": self.outcome.value,
            "estimated_cost_usd": self.estimated_cost_usd,
        }

    @classmethod
    def from_dict(cls, payload: Any) -> SolveAttempt:
        expected = {
            "provider",
            "step",
            "challenge_ref",
            "attempt",
            "duration_ms",
            "outcome",
            "estimated_cost_usd",
        }
        if not isinstance(payload, dict):
            raise ValueError("a CAPTCHA attempt must be an object")
        missing = expected - set(payload)
        extra = set(payload) - expected
        if missing or extra:
            details = []
            if missing:
                details.append("missing " + ", ".join(sorted(missing)))
            if extra:
                details.append("unexpected " + ", ".join(sorted(extra)))
            raise ValueError("invalid CAPTCHA attempt: " + "; ".join(details))
        try:
            outcome = SolveOutcome(payload["outcome"])
        except ValueError as exc:
            raise ValueError("CAPTCHA attempt outcome must be succeeded or failed") from exc
        return cls(
            provider=str(payload["provider"]),
            step=str(payload["step"]),
            challenge_ref=_check_challenge_ref(payload["challenge_ref"]),
            attempt=_integer(payload["attempt"], "attempt", minimum=1),
            duration_ms=_integer(payload["duration_ms"], "duration_ms", minimum=0),
            outcome=outcome,
            estimated_cost_usd=_cost(payload["estimated_cost_usd"]),
        )


def attempts_cost(attempts: list[SolveAttempt] | tuple[SolveAttempt, ...]) -> Decimal:
    """Total estimated cost, kept as Decimal rather than an inexact float."""
    return sum((Decimal(item.estimated_cost_usd) for item in attempts), Decimal("0"))


__all__ = [
    "CAPTCHA_SECRET",
    "CAPTCHA_SETTINGS_SCHEMA",
    "DEFAULT_CAPTCHA_SETTINGS",
    "E_CAPTCHA_BUDGET",
    "E_CAPTCHA_BUSY",
    "E_CAPTCHA_FAILED",
    "E_CAPTCHA_HEADLESS",
    "E_CAPTCHA_KEY",
    "E_CAPTCHA_MODE",
    "E_CAPTCHA_PIN",
    "E_CAPTCHA_SETTINGS",
    "CaptchaError",
    "CaptchaMode",
    "CaptchaSettings",
    "SolveAttempt",
    "SolveOutcome",
    "attempts_cost",
    "challenge_reference",
]
