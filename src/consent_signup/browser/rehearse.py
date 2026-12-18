"""Rehearse the step map offline, including a take-over (#6).

A rehearsal is a script of page observations, one per moment. The walk classifies each
observation with :func:`~consent_signup.browser.pages.classify` and then:

* a take-over state (challenge, checkpoint, rate limit) **pauses** the walk at that step and
  records it; the next observation must show the operator cleared the page, otherwise the walk
  refuses to retry through it;
* an ``unknown`` page is a fail-safe challenge pause, never a clear page or a guess;
* a suspended account stops the walk immediately and is never reported as a success;
* a normal state marks the step done and moves on.

It never clicks, fills or solves anything. It proves the order, the pause and the resume against
a script, which is the part that can be tested before the live driver (#6/#14) exists.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..state import STEPS
from .captcha import CaptchaObservation, detect_captcha
from .pages import PageSignal, PageState, classify
from .selectors import ready_count

#: What each step does once the page is clear. Rehearsal records this; it does not perform it.
STEP_ACTIONS: dict[str, str] = {
    "email": "fill the address field and continue",
    "captcha": "detect, show the blocked-step control, and continue only when clear",
    "verify": "retrieve the six-digit code and let the operator enter it in the six boxes",
    "birthday": "enter the reviewed birthday and continue",
    "signup": "fill name, username and password; choose the privacy toggle, then submit on request",
    "profile": "skip or apply the optional profile picture",
    "notifications": "enable notifications or choose not now, as reviewed",
    "review": "check the home feed for a suspension notice, then summarise",
}


@dataclass(frozen=True)
class Observation:
    """One moment: which step was next, and what the page said."""

    step: str
    signal: PageSignal

    def __post_init__(self) -> None:
        if self.step not in STEPS:
            raise ValueError(f"observation names unknown step {self.step!r}")

    def to_dict(self) -> dict[str, Any]:
        return {"step": self.step, **self.signal.to_dict()}


@dataclass(frozen=True)
class RehearsalScript:
    """An ordered script of observations. Steps may not go backwards."""

    observations: tuple[Observation, ...]

    def __post_init__(self) -> None:
        if not self.observations:
            raise ValueError("a rehearsal script needs at least one observation")
        previous = -1
        for item in self.observations:
            index = STEPS.index(item.step)
            if index < previous:
                raise ValueError(
                    f"step {item.step!r} appears after a later step; the map only moves forward"
                )
            previous = index

    @classmethod
    def from_dict(cls, payload: Any) -> RehearsalScript:
        if not isinstance(payload, dict):
            raise ValueError("a rehearsal script must be an object")
        raw = payload.get("observations")
        if not isinstance(raw, list):
            raise ValueError("a rehearsal script needs an observations list")
        observations: list[Observation] = []
        for position, item in enumerate(raw):
            if not isinstance(item, dict):
                raise ValueError(f"observation {position} must be an object")
            step = item.get("step")
            if not isinstance(step, str) or step not in STEPS:
                raise ValueError(f"observation {position} has an unknown step: {step!r}")
            try:
                signal = PageSignal.from_dict(item)
            except ValueError as exc:
                raise ValueError(f"observation {position}: {exc}") from exc
            observations.append(Observation(step=step, signal=signal))
        return cls(observations=tuple(observations))

    def to_dict(self) -> dict[str, Any]:
        return {"observations": [item.to_dict() for item in self.observations]}


@dataclass(frozen=True)
class StepRecord:
    """One step in the report."""

    step: str
    state: str
    reason: str
    action: str
    takeover: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "state": self.state,
            "reason": self.reason,
            "action": self.action,
            "takeover": self.takeover,
        }


@dataclass(frozen=True)
class RehearsalReport:
    """The whole walk: what happened, where it stopped, and whether it finished."""

    records: tuple[StepRecord, ...]
    final_state: str
    stopped_at: str | None = None
    stop_reason: str = ""

    @property
    def ok(self) -> bool:
        if self.stopped_at is not None:
            return False
        done = {record.step for record in self.records if not record.takeover}
        return done == set(STEPS) and self.final_state == PageState.LOGGED_IN.value

    @property
    def paused(self) -> bool:
        return any(record.takeover for record in self.records)

    @property
    def missing(self) -> tuple[str, ...]:
        done = {record.step for record in self.records if not record.takeover}
        return tuple(step for step in STEPS if step not in done)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "paused": self.paused,
            "final_state": self.final_state,
            "stopped_at": self.stopped_at,
            "stop_reason": self.stop_reason,
            "missing": list(self.missing),
            "records": [record.to_dict() for record in self.records],
        }


def run_rehearsal(script: RehearsalScript) -> RehearsalReport:
    """Walk the script and return the report. Pure: no browser, no files, no clock."""
    records: list[StepRecord] = []
    done: set[str] = set()
    stopped_at: str | None = None
    stop_reason = ""
    final_state = ""

    previous_step = ""
    previous_takeover = False

    for observation in script.observations:
        challenge = detect_captcha(CaptchaObservation(page=observation.signal))
        verdict = classify(observation.signal)
        final_state = "challenge" if challenge.present else verdict.state.value

        if challenge.present or verdict.needs_takeover:
            if previous_takeover and observation.step == previous_step:
                stopped_at = observation.step
                stop_reason = (
                    "the page is still blocked after take-over; "
                    "refusing to retry through a challenge"
                )
                break
            records.append(
                StepRecord(
                    step=observation.step,
                    state="challenge" if challenge.present else verdict.state.value,
                    reason=challenge.reason if challenge.present else verdict.reason,
                    action=STEP_ACTIONS[observation.step],
                    takeover=True,
                )
            )
            previous_step, previous_takeover = observation.step, True
            continue

        if verdict.stops:
            records.append(
                StepRecord(
                    step=observation.step,
                    state=verdict.state.value,
                    reason=verdict.reason,
                    action=STEP_ACTIONS[observation.step],
                )
            )
            stopped_at = observation.step
            stop_reason = (
                "the account is suspended; the run does not report success and needs a decision"
            )
            break

        if observation.step not in done:
            records.append(
                StepRecord(
                    step=observation.step,
                    state=verdict.state.value,
                    reason=verdict.reason,
                    action=STEP_ACTIONS[observation.step],
                )
            )
            done.add(observation.step)
        previous_step, previous_takeover = observation.step, False

    if stopped_at is None and final_state != PageState.LOGGED_IN.value:
        stopped_at = script.observations[-1].step
        stop_reason = f"the script ended on {final_state or 'nothing'}, not the signed-in page"

    return RehearsalReport(
        records=tuple(records),
        final_state=final_state,
        stopped_at=stopped_at,
        stop_reason=stop_reason,
    )


def render_report(report: RehearsalReport) -> str:
    """A readable walk with the pause, the stop and the selector caveat."""
    lines: list[str] = []
    for record in report.records:
        mark = "pause" if record.takeover else "ok   "
        lines.append(f"{mark} {record.step:<13} {record.state:<20} {record.reason}")
        if record.takeover:
            lines.append(f"      take over: {record.action}; nothing inside the page is clicked")
    if report.stopped_at is not None:
        lines.append(f"stopped at {report.stopped_at}: {report.stop_reason}")
    elif report.missing:
        lines.append(f"not reached: {', '.join(report.missing)}")
    else:
        lines.append(f"walk complete: {len(STEPS)} steps, final state {report.final_state}")

    ready, total = _selector_totals()
    lines.append(
        f"selectors: {ready} of {total} verified; a live drive needs every selector "
        "for its step (rehearsal uses names only)"
    )
    return "\n".join(lines)


def _selector_totals() -> tuple[int, int]:
    return ready_count()
