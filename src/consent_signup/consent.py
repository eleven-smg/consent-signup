"""The consent gate: one operator action, one step, one use (#1).

``SPEC.md`` section 4 says a step may only run when the operator pressed its action in the last
120 seconds, the run is ``running`` and the map shows the step as active. This module makes the
first of those three precise and testable.

The rule is small on purpose:

- :meth:`ConsentGate.ask` issues a random, single-use action bound to one run, one step and one
  kind of move. It is called when the prompt appears, not when the operator clicks.
- :meth:`ConsentGate.confirm` settles that action as *allowed* and returns an :class:`Outcome`.
- :meth:`ConsentGate.refuse` settles it as *declined*, which is recorded separately from a timeout
  so a later reader can tell "the operator said no" from "the operator was not there".
- :meth:`ConsentGate.check` is the single decision point: it refuses an action that is missing,
  unknown, from another run or step, already used, older than the time-to-live, or given before the
  window lost focus.

Nothing here touches a browser, a clock it does not own, or a file. The gate never raises for a
refusal: it returns an :class:`Outcome` whose ``code`` is one of the ``E-CONSENT-*`` rows in
:mod:`consent_signup.failures`. A caller that wants an exception uses
:meth:`ConsentGate.require`.

See ``docs/CONSENT.md`` for the rules in prose and the three behaviours the assistant refuses.
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from .failures import lookup
from .state import STEPS, Run, RunState

#: How long one operator action stays valid, in seconds. ``SPEC.md`` section 4 names 120.
ACTION_TTL_SECONDS = 120.0


#: The moves an action can authorise. A confirmation for one kind never authorises another, so a
#: "skip" cannot be replayed as a "submit".
class ActionKind(str, Enum):
    CONTINUE = "continue"
    TAKEOVER = "takeover"
    SUBMIT = "submit"
    SKIP = "skip"


#: States in which a prompt can be shown. ``paused`` and ``failed`` must be resumed first.
PROMPTABLE = frozenset({RunState.RUNNING, RunState.TAKEOVER})


class ConsentError(RuntimeError):
    """Raised by :meth:`ConsentGate.require` when an action is not granted.

    Carries the :class:`Outcome` so a caller can print the same sentence the gate recorded.
    """

    def __init__(self, outcome: Outcome) -> None:
        super().__init__(f"{outcome.code}: {outcome.message}")
        self.outcome = outcome


@dataclass(frozen=True)
class Action:
    """One operator action, issued by the gate and not yet settled."""

    token: str
    run_id: str
    step: str
    kind: ActionKind
    issued_at: float
    expires_at: float
    epoch: int

    @property
    def remaining(self) -> float:
        """Seconds left at issue time. Useful only for a countdown in the window."""
        return max(0.0, self.expires_at - self.issued_at)


@dataclass(frozen=True)
class Outcome:
    """What the gate decided, and why. Every decision is kept in :attr:`ConsentGate.history`."""

    granted: bool
    code: str
    message: str
    step: str
    kind: str
    at: float

    def to_dict(self) -> dict[str, object]:
        """A redacted record: no token, no page text, no address."""
        return {
            "granted": self.granted,
            "code": self.code,
            "step": self.step,
            "kind": self.kind,
            "at": self.at,
        }


def _refusal(code: str, *, step: str, kind: str, at: float) -> Outcome:
    return Outcome(
        granted=False,
        code=code,
        message=lookup(code).message,
        step=step,
        kind=kind,
        at=at,
    )


class ConsentGate:
    """Issue, settle and check operator actions for one run.

    ``clock`` is injectable so a test never sleeps. ``ttl`` is in seconds.
    """

    def __init__(
        self,
        *,
        ttl: float = ACTION_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl <= 0:
            raise ValueError("the time-to-live must be positive")
        self._ttl = float(ttl)
        self._clock = clock
        self._issued: dict[str, Action] = {}
        self._used: set[str] = set()
        self._history: list[Outcome] = []
        self._focused = True
        self._epoch = 0

    # ------------------------------------------------------------------ window

    def blur(self) -> None:
        """The window lost focus: every outstanding action stops counting.

        The epoch is bumped so a click that was already in flight cannot land after the operator
        looked away. The gate stays closed until :meth:`focus` is called.
        """
        self._focused = False
        self._epoch += 1

    def focus(self) -> None:
        """The window has focus again. A fresh :meth:`ask` is needed to move a step."""
        self._focused = True

    @property
    def focused(self) -> bool:
        return self._focused

    # -------------------------------------------------------------------- issue

    def ask(self, *, run: Run, step: str, kind: ActionKind) -> Action:
        """Issue a fresh, single-use action for ``step`` of ``run``.

        Raises :class:`ValueError` for a programming error - an unknown step, a step the run is
        not on, or a run that is not running or in take-over. A refusal is not an exception.
        """
        if step not in STEPS:
            raise ValueError(f"unknown step: {step!r}")
        if run.step != step:
            raise ValueError(f"the run is on {run.step!r}, not {step!r}")
        if run.state not in PROMPTABLE:
            raise ValueError(f"cannot ask for consent while {run.state.value!r}")
        if not isinstance(kind, ActionKind):
            raise ValueError(f"unknown action kind: {kind!r}")

        now = self._clock()
        action = Action(
            token=secrets.token_urlsafe(16),
            run_id=run.run_id,
            step=step,
            kind=kind,
            issued_at=now,
            expires_at=now + self._ttl,
            epoch=self._epoch,
        )
        self._issued[action.token] = action
        return action

    # ------------------------------------------------------------------- settle

    def check(
        self,
        action: Action | None,
        *,
        run: Run,
        step: str,
        kind: ActionKind,
        allowed: bool = True,
        now: float | None = None,
    ) -> Outcome:
        """Decide whether ``action`` authorises ``kind`` on ``step`` of ``run``.

        The order is deliberate: a window that is not focused refuses before anything else, then
        a missing action, then an unknown token, then a used one, then a mismatch, then age, and
        only then the operator's own answer.
        """
        at = self._clock() if now is None else now
        label = kind.value if isinstance(kind, ActionKind) else str(kind)

        if not self._focused:
            return self._record(_refusal("E-CONSENT-UNFOCUSED", step=step, kind=label, at=at))
        if action is None:
            return self._record(_refusal("E-CONSENT-REQUIRED", step=step, kind=label, at=at))
        if action.token not in self._issued:
            return self._record(_refusal("E-CONSENT-UNKNOWN", step=step, kind=label, at=at))
        if action.token in self._used:
            return self._record(_refusal("E-CONSENT-REPLAYED", step=step, kind=label, at=at))

        self._used.add(action.token)

        if action.epoch != self._epoch:
            # The window was blurred after this action was issued, so it no longer counts.
            return self._record(_refusal("E-CONSENT-UNFOCUSED", step=step, kind=label, at=at))
        if action.run_id != run.run_id or action.step != step or action.kind is not kind:
            return self._record(_refusal("E-CONSENT-MISMATCH", step=step, kind=label, at=at))
        if at > action.expires_at:
            return self._record(_refusal("E-CONSENT-STALE", step=step, kind=label, at=at))
        if not allowed:
            return self._record(_refusal("E-CONSENT-DECLINED", step=step, kind=label, at=at))

        outcome = Outcome(
            granted=True,
            code="",
            message="Confirmed.",
            step=step,
            kind=label,
            at=at,
        )
        return self._record(outcome)

    def confirm(
        self,
        action: Action | None,
        *,
        run: Run,
        step: str,
        kind: ActionKind,
        now: float | None = None,
    ) -> Outcome:
        """Settle ``action`` as the operator allowing this move."""
        return self.check(action, run=run, step=step, kind=kind, allowed=True, now=now)

    def refuse(
        self,
        action: Action | None,
        *,
        run: Run,
        step: str,
        kind: ActionKind,
        now: float | None = None,
    ) -> Outcome:
        """Settle ``action`` as the operator declining this move.

        A decline is a first-class outcome, not an absence: it is stored with
        ``E-CONSENT-DECLINED`` and a timestamp, so "declined" never reads as "timed out".
        """
        return self.check(action, run=run, step=step, kind=kind, allowed=False, now=now)

    def require(
        self,
        action: Action | None,
        *,
        run: Run,
        step: str,
        kind: ActionKind,
        now: float | None = None,
    ) -> Outcome:
        """Like :meth:`confirm`, but raise :class:`ConsentError` when not granted."""
        outcome = self.confirm(action, run=run, step=step, kind=kind, now=now)
        if not outcome.granted:
            raise ConsentError(outcome)
        return outcome

    # ------------------------------------------------------------------ history

    def _record(self, outcome: Outcome) -> Outcome:
        self._history.append(outcome)
        return outcome

    @property
    def history(self) -> tuple[Outcome, ...]:
        """Every decision, oldest first. A decline and a timeout are different rows here."""
        return tuple(self._history)

    def declined(self) -> tuple[Outcome, ...]:
        """The rows where the operator said no."""
        return tuple(item for item in self._history if item.code == "E-CONSENT-DECLINED")

    def expired(self) -> tuple[Outcome, ...]:
        """The rows where the action ran out of time."""
        return tuple(item for item in self._history if item.code == "E-CONSENT-STALE")
