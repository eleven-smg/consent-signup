"""Run state machine for a consent-based signup run.

The machine exists so that "what is happening" is never inferred from a screenshot. Every
transition is explicit, guarded, timestamped and checkpointed. See ``SPEC.md`` section 3.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

CHECKPOINT_SCHEMA = 1


class RunState(str, Enum):
    """States a run may be in. ``FAILED`` and ``DONE`` are terminal until ``reset``."""

    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    TAKEOVER = "takeover"
    FAILED = "failed"
    DONE = "done"


#: Ordered step map from ``SPEC.md`` section 2.
STEPS: tuple[str, ...] = ("email", "captcha", "signup", "verify", "profile", "review")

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

    def to_checkpoint(self) -> dict[str, Any]:
        """Serialise to the checkpoint format from ``SPEC.md`` section 7."""
        return {
            "schema": CHECKPOINT_SCHEMA,
            "run_id": self.run_id,
            "state": self.state.value,
            "step": self.step,
            "completed": list(self.completed),
            "history": list(self.history),
        }

    @classmethod
    def from_checkpoint(cls, data: dict[str, Any]) -> Run:
        """Restore a run. An unknown schema is a hard error, never a migration."""
        schema = data.get("schema")
        if schema != CHECKPOINT_SCHEMA:
            raise ValueError(f"unsupported checkpoint schema: {schema!r}")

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

        return cls(
            run_id=str(data.get("run_id", "")),
            state=state,
            step=step,
            completed=[str(item) for item in completed],
            history=[dict(item) for item in data.get("history", [])],
        )
