"""Safety gate for the future automatic CAPTCHA solver (#33).

Everything here is offline: saved-mode snapshots, prerequisite checks, extension pinning, finite
budgets and redacted attempt accounting. There is intentionally no provider implementation and no
token channel yet. ``off`` and ``manual`` return before touching a secret, an extension or a socket.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn, Protocol

from ..captcha_policy import (
    CAPTCHA_SECRET,
    E_CAPTCHA_BUDGET,
    E_CAPTCHA_BUSY,
    E_CAPTCHA_FAILED,
    E_CAPTCHA_HEADLESS,
    E_CAPTCHA_KEY,
    E_CAPTCHA_MODE,
    E_CAPTCHA_PIN,
    CaptchaError,
    CaptchaMode,
    CaptchaSettings,
    SolveAttempt,
    SolveOutcome,
)
from ..events import EventLog
from ..state import STEPS, Run, RunState

DEFAULT_EXTENSION_DIR = Path("extension/captcha")
_VERSION = re.compile(r"^\d+\.\d+\.\d+$")


class SecretReader(Protocol):
    """The keyring boundary. The returned value is checked and then discarded."""

    def get_secret(self, ref: str) -> str: ...


@dataclass(frozen=True)
class PinnedExtension:
    """A verified, fully checksummed unpacked extension."""

    path: Path
    version: str
    files: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "version": self.version,
            "files": dict(self.files),
        }


def _read_object(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CaptchaError(
            f"the pinned CAPTCHA extension cannot be read: {path.name}", code=E_CAPTCHA_PIN
        ) from exc
    if not isinstance(payload, dict):
        raise CaptchaError(
            f"the pinned CAPTCHA extension file {path.name} must be an object",
            code=E_CAPTCHA_PIN,
        )
    return payload


def verify_extension(root: str | Path = DEFAULT_EXTENSION_DIR) -> PinnedExtension:
    """Verify every shipped file before Chromium is allowed to load the directory."""
    directory = Path(root)
    pin = _read_object(directory / "PINNED.json")
    if set(pin) != {"schema", "version", "files"} or pin.get("schema") != 1:
        raise CaptchaError(
            "PINNED.json must contain schema 1, version and files", code=E_CAPTCHA_PIN
        )
    version = pin.get("version")
    files = pin.get("files")
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise CaptchaError("the pinned extension version must be x.y.z", code=E_CAPTCHA_PIN)
    if not isinstance(files, dict) or not files:
        raise CaptchaError("the pinned extension has no file checksums", code=E_CAPTCHA_PIN)
    for name, digest in files.items():
        if (
            not isinstance(name, str)
            or Path(name).name != name
            or name == "PINNED.json"
            or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
        ):
            raise CaptchaError(
                "PINNED.json has an unsafe filename or an invalid SHA-256", code=E_CAPTCHA_PIN
            )

    try:
        actual = {
            path.name
            for path in directory.iterdir()
            if path.is_file() and path.name != "PINNED.json"
        }
    except OSError as exc:
        raise CaptchaError(
            "the pinned extension directory cannot be listed", code=E_CAPTCHA_PIN
        ) from exc
    if actual != set(files):
        missing = sorted(set(files) - actual)
        extra = sorted(actual - set(files))
        raise CaptchaError(
            f"the pinned extension file set changed (missing={missing}, extra={extra})",
            code=E_CAPTCHA_PIN,
        )

    for name, expected in files.items():
        candidate = directory / name
        if candidate.is_symlink():
            raise CaptchaError(f"the pinned extension file {name} is a link", code=E_CAPTCHA_PIN)
        try:
            digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
        except OSError as exc:
            raise CaptchaError(
                f"the pinned extension file {name} cannot be read", code=E_CAPTCHA_PIN
            ) from exc
        if digest != expected:
            raise CaptchaError(
                f"the pinned extension checksum does not match for {name}", code=E_CAPTCHA_PIN
            )

    manifest = _read_object(directory / "manifest.json")
    if manifest.get("manifest_version") != 3 or manifest.get("version") != version:
        raise CaptchaError(
            "manifest.json must be MV3 and have the pinned version", code=E_CAPTCHA_PIN
        )
    if manifest.get("permissions", []) or manifest.get("host_permissions", []):
        raise CaptchaError(
            "the observer extension may not request browser or host permissions",
            code=E_CAPTCHA_PIN,
        )
    background = manifest.get("background", {})
    if not isinstance(background, dict) or background.get("service_worker") not in files:
        raise CaptchaError("the pinned service worker is not declared", code=E_CAPTCHA_PIN)
    scripts = manifest.get("content_scripts", [])
    if not isinstance(scripts, list):
        raise CaptchaError("content_scripts must be a list", code=E_CAPTCHA_PIN)
    for script in scripts:
        if not isinstance(script, dict) or any(item not in files for item in script.get("js", [])):
            raise CaptchaError("a content script is not pinned", code=E_CAPTCHA_PIN)
    return PinnedExtension(path=directory, version=version, files=dict(files))


def require_auto_ready(
    settings: CaptchaSettings,
    *,
    headless: bool,
    secrets: SecretReader | None,
    extension_dir: str | Path = DEFAULT_EXTENSION_DIR,
) -> PinnedExtension | None:
    """Prove auto prerequisites without changing the saved setting or retaining the key.

    In ``off`` and ``manual``, this returns before reading ``secrets`` or the extension directory.
    """
    if settings.mode is not CaptchaMode.AUTO:
        return None
    if headless:
        raise CaptchaError(
            "automatic solving needs a visible, headed browser", code=E_CAPTCHA_HEADLESS
        )
    if secrets is None:
        raise CaptchaError(
            f"auto needs a solver key in the vault at {CAPTCHA_SECRET}; "
            "the saved mode was not changed",
            code=E_CAPTCHA_KEY,
        )
    try:
        key = secrets.get_secret(CAPTCHA_SECRET)
    except Exception as exc:  # noqa: BLE001 - vault backends have different exception types
        raise CaptchaError(
            f"auto needs a solver key in the vault at {CAPTCHA_SECRET}; "
            "the saved mode was not changed",
            code=E_CAPTCHA_KEY,
        ) from exc
    if not key.strip():
        raise CaptchaError(
            f"auto needs a solver key in the vault at {CAPTCHA_SECRET}; "
            "the saved mode was not changed",
            code=E_CAPTCHA_KEY,
        )
    # Do not return or log the key. A later provider reads it at the single call boundary.
    return verify_extension(extension_dir)


class CaptchaRunPolicy:
    """Snapshot a saved mode at step boundaries and enforce one bounded attempt at a time."""

    def __init__(
        self,
        run: Run,
        settings: CaptchaSettings,
        *,
        event_log: EventLog | None = None,
    ) -> None:
        self.run = run
        self._pending = settings
        self._active = settings
        self.event_log = event_log
        self._in_flight: tuple[int, str] | None = None

    @property
    def mode(self) -> CaptchaMode:
        return CaptchaMode(self.run.captcha_mode)

    @property
    def in_flight(self) -> bool:
        return self._in_flight is not None

    def begin_step(self, step: str) -> CaptchaMode:
        """Apply the latest saved switch only at a boundary, never inside a solver call."""
        if step not in STEPS:
            raise ValueError(f"unknown step: {step!r}")
        if self._in_flight is not None:
            raise CaptchaError(
                "the mode cannot change during a solver call; finish the current challenge first",
                code=E_CAPTCHA_BUSY,
            )
        self._active = self._pending
        self.run.captcha_mode = self._active.mode.value
        return self._active.mode

    def update_settings(self, settings: CaptchaSettings) -> None:
        """Queue a saved change for the next boundary; the active call keeps its snapshot."""
        self._pending = settings

    def _pause(self) -> None:
        if self.run.step == "captcha" and self.run.state is RunState.RUNNING:
            self.run.transition(RunState.PAUSED)

    def _refuse(self, message: str, *, code: str) -> NoReturn:
        self._pause()
        raise CaptchaError(message, code=code)

    def _consecutive_failures(self) -> int:
        count = 0
        for attempt in reversed(self.run.captcha_attempts):
            if attempt.outcome is not SolveOutcome.FAILED:
                break
            count += 1
        return count

    def start_attempt(self, challenge_ref: str, *, headless: bool = False) -> int:
        """Return the next attempt number, or refuse before a provider can be called."""
        if headless:
            self._refuse("automatic solving needs a visible browser", code=E_CAPTCHA_HEADLESS)
        if self.run.step != "captcha":
            self._refuse("automatic solving is allowed only at step captcha", code=E_CAPTCHA_MODE)
        if self.mode is not CaptchaMode.AUTO:
            self._refuse(
                f"captcha.solve is {self.mode.value}; no provider or network call is allowed",
                code=E_CAPTCHA_MODE,
            )
        if self._in_flight is not None:
            self._refuse(
                "another CAPTCHA attempt is already in flight; one challenge at a time",
                code=E_CAPTCHA_BUSY,
            )
        if len(self.run.captcha_attempts) >= self._active.max_solves:
            self._refuse(
                f"the solve budget of {self._active.max_solves} is spent; take over by hand",
                code=E_CAPTCHA_BUDGET,
            )
        if self._consecutive_failures() >= self._active.max_consecutive_failures:
            self._refuse(
                "the consecutive-failure limit is reached; take over by hand",
                code=E_CAPTCHA_FAILED,
            )
        if any(item.challenge_ref == challenge_ref for item in self.run.captcha_attempts):
            self._refuse(
                "this challenge was already attempted; do not retry the same challenge",
                code=E_CAPTCHA_FAILED,
            )
        # SolveAttempt validates the public-facts hash when the attempt is recorded. Check it now,
        # before any provider call, by constructing the same lightweight validation through a dict.
        if not re.fullmatch(r"[0-9a-f]{64}", challenge_ref):
            self._refuse(
                "a challenge reference must be a SHA-256 hash of public frame facts",
                code=E_CAPTCHA_MODE,
            )
        number = len(self.run.captcha_attempts) + 1
        self._in_flight = (number, challenge_ref)
        return number

    def finish_attempt(
        self,
        challenge_ref: str,
        *,
        provider: str,
        duration_ms: int,
        outcome: SolveOutcome,
        estimated_cost_usd: str = "0",
    ) -> SolveAttempt:
        """Record one secret-free event, then stop if this outcome spends a limit."""
        expected = (len(self.run.captcha_attempts) + 1, challenge_ref)
        if self._in_flight != expected:
            self._refuse(
                "the attempt being finished was not the one started here", code=E_CAPTCHA_BUSY
            )
        try:
            attempt = SolveAttempt(
                provider=provider,
                step=self.run.step or "captcha",
                challenge_ref=challenge_ref,
                attempt=expected[0],
                duration_ms=duration_ms,
                outcome=outcome,
                estimated_cost_usd=estimated_cost_usd,
            )
        except ValueError as exc:
            self._refuse(str(exc), code=E_CAPTCHA_MODE)
        self.run.captcha_attempts.append(attempt)
        self._in_flight = None
        if self.event_log is not None:
            self.event_log.write(
                "captcha.attempt",
                step=attempt.step,
                state=self.run.state.value,
                detail={
                    "provider": attempt.provider,
                    "attempt": attempt.attempt,
                    "duration_ms": attempt.duration_ms,
                    "outcome": attempt.outcome.value,
                    "estimated_cost_usd": attempt.estimated_cost_usd,
                    "challenge_ref": attempt.challenge_ref,
                },
            )

        if self._consecutive_failures() >= self._active.max_consecutive_failures:
            self._refuse(
                "the consecutive-failure limit is reached; the attempt was recorded, now take over",
                code=E_CAPTCHA_FAILED,
            )
        if (
            outcome is SolveOutcome.FAILED
            and len(self.run.captcha_attempts) >= self._active.max_solves
        ):
            self._refuse(
                "the solve budget is spent; the attempt was recorded, now take over",
                code=E_CAPTCHA_BUDGET,
            )
        return attempt


__all__ = [
    "DEFAULT_EXTENSION_DIR",
    "CaptchaRunPolicy",
    "PinnedExtension",
    "SecretReader",
    "require_auto_ready",
    "verify_extension",
]
