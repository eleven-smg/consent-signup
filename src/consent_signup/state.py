"""Run state machine for a consent-based signup run.

The machine exists so that "what is happening" is never inferred from a screenshot. Every
transition is explicit, guarded, timestamped and checkpointed. See ``SPEC.md`` section 3.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any
from uuid import uuid4

from .captcha_policy import CaptchaMode, SolveAttempt

CHECKPOINT_SCHEMA = 1

#: Keys a checkpoint is allowed to contain. Anything else is a version mismatch or a bug.
CHECKPOINT_KEYS: frozenset[str] = frozenset(
    {
        "schema",
        "run_id",
        "state",
        "step",
        "completed",
        "history",
        "captcha_mode",
        "captcha_attempts",
    }
)


class RunState(str, Enum):
    """States a run may be in. ``FAILED`` and ``DONE`` are terminal until ``reset``."""

    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    TAKEOVER = "takeover"
    FAILED = "failed"
    DONE = "done"


#: Ordered step map. It follows the manual signup recording from 2026-12-17: the code is
#: requested before the account form, a birthday page sits between them, and the notifications
#: prompt comes after the optional profile picture. Privacy preferences are part of ``signup``.
STEPS: tuple[str, ...] = (
    "email",
    "captcha",
    "verify",
    "birthday",
    "signup",
    "profile",
    "notifications",
    "review",
)

#: The only permitted transitions. Anything else raises :class:`TransitionError`.
TRANSITIONS: dict[RunState, frozenset[RunState]] = {
    RunState.IDLE: frozenset({RunState.RUNNING}),
    RunState.RUNNING: frozenset(
        {
            RunState.PAUSED,
            RunState.TAKEOVER,
            RunState.FAILED,
            RunState.DONE,
            RunState.IDLE,
        }
    ),
    RunState.PAUSED: frozenset({RunState.RUNNING, RunState.IDLE, RunState.FAILED}),
    RunState.TAKEOVER: frozenset(
        {RunState.RUNNING, RunState.PAUSED, RunState.FAILED, RunState.DONE}
    ),
    RunState.FAILED: frozenset({RunState.IDLE}),
    RunState.DONE: frozenset({RunState.IDLE}),
}


class TransitionError(RuntimeError):
    """Raised when a state transition is not permitted."""


def _utc_now() -> str:
    return datetime.now(tz=timezone.utc).isoformat(timespec="seconds")


@dataclass
class Run:
    """One signup run.

    A run never stores credentials or codes. ``completed`` records which steps the operator
    finished; ``history`` records every state change with a timestamp.
    """

    run_id: str = field(default_factory=lambda: uuid4().hex)
    state: RunState = RunState.IDLE
    step: str | None = None
    completed: list[str] = field(default_factory=list)
    history: list[dict[str, str]] = field(default_factory=list)
    #: The mode this run actually used, snapshotted at a step boundary (#33).
    captcha_mode: str = CaptchaMode.MANUAL.value
    #: Typed accounting records only; there is no token or key field to serialise.
    captcha_attempts: list[SolveAttempt] = field(default_factory=list)

    def __post_init__(self) -> None:
        try:
            CaptchaMode(self.captcha_mode)
        except ValueError as exc:
            raise ValueError(f"unknown CAPTCHA mode: {self.captcha_mode!r}") from exc
        if any(not isinstance(item, SolveAttempt) for item in self.captcha_attempts):
            raise ValueError("captcha_attempts must contain SolveAttempt records")

    def can(self, new_state: RunState) -> bool:
        """Return whether ``new_state`` is reachable from the current state."""
        return new_state in TRANSITIONS[self.state]

    def transition(self, new_state: RunState) -> None:
        """Move to ``new_state`` or raise :class:`TransitionError`."""
        if not self.can(new_state):
            raise TransitionError(f"cannot go from {self.state.value!r} to {new_state.value!r}")
        previous = self.state
        self.state = new_state
        self.history.append(
            {
                "at": _utc_now(),
                "from": previous.value,
                "to": new_state.value,
                "step": self.step or "",
            }
        )

    def start(self) -> str:
        """Start a run from ``idle`` and enter the first step."""
        if self.state is not RunState.IDLE:
            raise TransitionError(f"cannot start while {self.state.value!r}")
        self.transition(RunState.RUNNING)
        self.step = STEPS[0]
        return self.step

    def advance(self) -> str | None:
        """Complete the current step and move to the next one, or finish the run."""
        if self.state is not RunState.RUNNING:
            raise TransitionError(f"cannot advance while {self.state.value!r}")
        if self.step is None:
            raise TransitionError("no active step to advance")

        if self.step not in self.completed:
            self.completed.append(self.step)

        index = STEPS.index(self.step)
        if index + 1 == len(STEPS):
            self.step = None
            self.transition(RunState.DONE)
            return None

        self.step = STEPS[index + 1]
        return self.step

    def skip(self) -> str | None:
        """Leave the current step without marking it complete, and move on."""
        if self.state is not RunState.RUNNING:
            raise TransitionError(f"cannot skip while {self.state.value!r}")
        if self.step is None:
            raise TransitionError("no active step to skip")

        index = STEPS.index(self.step)
        if index + 1 == len(STEPS):
            self.step = None
            self.transition(RunState.DONE)
            return None

        self.step = STEPS[index + 1]
        return self.step

    def enter(self, step: str) -> str:
        """Begin at an arbitrary step, from ``idle`` or ``paused``.

        The entry is recorded in the history because the step is set before the transition.
        """
        if step not in STEPS:
            raise TransitionError(f"unknown step: {step!r}")
        if self.state not in (RunState.IDLE, RunState.PAUSED):
            raise TransitionError(f"cannot enter a step while {self.state.value!r}")

        self.step = step
        self.transition(RunState.RUNNING)
        return step

    def to_checkpoint(self) -> dict[str, Any]:
        """Serialise to the checkpoint format from ``SPEC.md`` section 7."""
        return {
            "schema": CHECKPOINT_SCHEMA,
            "run_id": self.run_id,
            "state": self.state.value,
            "step": self.step,
            "completed": list(self.completed),
            "history": list(self.history),
            "captcha_mode": self.captcha_mode,
            "captcha_attempts": [item.to_dict() for item in self.captcha_attempts],
        }

    def save(self, path: str | Path) -> Path:
        """Write the checkpoint atomically, owner-readable only.

        Written to a temporary file in the same directory, flushed, then renamed over the
        target. A crash mid-write leaves either the old checkpoint or the new one, never a
        truncated file that ``load`` would reject on the next start.
        """
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_checkpoint(), indent=2, sort_keys=True) + "\n"

        descriptor, temporary = tempfile.mkstemp(
            dir=target.parent, prefix=".checkpoint-", suffix=".tmp"
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            # Owner-only on POSIX. On Windows this only clears the read-only bit, which is fine.
            os.chmod(temporary, 0o600)
            os.replace(temporary, target)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
        return target

    @classmethod
    def load(cls, path: str | Path, *, strict: bool = False) -> Run:
        """Read a checkpoint written by :meth:`save`."""
        return cls.from_checkpoint(
            json.loads(Path(path).read_text(encoding="utf-8")), strict=strict
        )

    @classmethod
    def from_checkpoint(cls, data: dict[str, Any], *, strict: bool = False) -> Run:
        """Restore a run. An unknown schema is a hard error, never a migration.

        With ``strict``, an unexpected key is also an error: a checkpoint written by a later
        version must not be silently half-read.
        """
        schema = data.get("schema")
        if schema != CHECKPOINT_SCHEMA:
            raise ValueError(f"unsupported checkpoint schema: {schema!r}")

        if strict:
            extra = set(data) - CHECKPOINT_KEYS
            if extra:
                raise ValueError(f"unexpected checkpoint field(s): {', '.join(sorted(extra))}")

        state_value = data.get("state")
        try:
            state = RunState(state_value)
        except ValueError as exc:
            raise ValueError(f"unknown state in checkpoint: {state_value!r}") from exc

        completed = data.get("completed", [])
        if not isinstance(completed, list) or any(item not in STEPS for item in completed):
            raise ValueError("checkpoint contains steps outside the step map")

        step = data.get("step")
        if step is not None and step not in STEPS:
            raise ValueError(f"unknown step in checkpoint: {step!r}")

        raw_mode = data.get("captcha_mode", CaptchaMode.MANUAL.value)
        try:
            captcha_mode = CaptchaMode(raw_mode).value
        except ValueError as exc:
            raise ValueError(f"unknown CAPTCHA mode in checkpoint: {raw_mode!r}") from exc
        raw_attempts = data.get("captcha_attempts", [])
        if not isinstance(raw_attempts, list):
            raise ValueError("captcha_attempts must be a list")
        try:
            captcha_attempts = [SolveAttempt.from_dict(item) for item in raw_attempts]
        except ValueError as exc:
            raise ValueError(f"invalid CAPTCHA attempt in checkpoint: {exc}") from exc

        return cls(
            run_id=str(data.get("run_id", "")),
            state=state,
            step=step,
            completed=[str(item) for item in completed],
            history=[dict(item) for item in data.get("history", [])],
            captcha_mode=captcha_mode,
            captcha_attempts=captcha_attempts,
        )
