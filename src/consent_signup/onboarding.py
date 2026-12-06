"""Onboarding as named sub-steps, with an explicit decision for each (#40).

After a code is verified, every platform walks the new account through a different set of optional
screens: a picture, a bio, topics, people to follow, notifications, an app prompt, contact sync.
The order changes between platforms, locales and even A/B tests, so nothing here is positional.

Two rules shape the module:

- **A skipped step is a success.** The operator decided not to do it; that is recorded, not
  reported as a failure.
- **The tool never acts socially.** It does not follow, like, repost or opt in to notifications.
  Those are `operator` steps: the tool hands the page over and records what the operator chose.

The decision record is a separate document from the run checkpoint, saved next to it as
``<checkpoint>.onboarding.json``. The checkpoint keeps its own strict schema and never grows a
second meaning; the step map loads both and ``--report`` reads both.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from .state import RunState

ONBOARDING_SCHEMA = 1

#: Keys a saved onboarding document is allowed to contain.
ONBOARDING_KEYS: frozenset[str] = frozenset({"schema", "platform", "locale", "decisions", "rules"})

#: How much of a prompt's words a reusable rule keeps. A prompt is a label, not a page.
MAX_MARKER = 120


class SubStep(str, Enum):
    """The screens that may follow verification, in the order the docs describe."""

    AVATAR = "avatar"
    BIO = "bio"
    TOPICS = "topics"
    FOLLOW = "follow"
    NOTIFICATIONS = "notifications"
    APP_DOWNLOAD = "app-download"
    CONTACT_SYNC = "contact-sync"


#: Ordered sub-step names. The order is a reading order, never a click order.
SUBSTEPS: tuple[str, ...] = tuple(item.value for item in SubStep)


class SubStepState(str, Enum):
    """What has been decided about one sub-step."""

    PENDING = "pending"
    AUTO = "auto"
    SKIP = "skip"
    MANUAL = "manual"
    DONE = "done"


class Action(str, Enum):
    """What the runner may do on a sub-step page. ``NOTHING`` is the safe default."""

    FILL = "fill"
    DECLINE = "decline"
    SKIP = "skip"
    HAND_OVER = "hand-over"
    NOTHING = "nothing"


#: The default decision for each sub-step, from the issue table.
DEFAULTS: dict[str, SubStepState] = {
    SubStep.AVATAR.value: SubStepState.AUTO,
    SubStep.BIO.value: SubStepState.AUTO,
    SubStep.TOPICS.value: SubStepState.SKIP,
    SubStep.FOLLOW.value: SubStepState.SKIP,
    SubStep.NOTIFICATIONS.value: SubStepState.SKIP,
    SubStep.APP_DOWNLOAD.value: SubStepState.SKIP,
    SubStep.CONTACT_SYNC.value: SubStepState.SKIP,
}

#: One plain sentence per sub-step, used by the map, the report and the docs.
NOTES: dict[str, str] = {
    SubStep.AVATAR.value: "filled from the profile; skipped when there is no picture",
    SubStep.BIO.value: "filled from the profile; skipped when there is no bio",
    SubStep.TOPICS.value: "the operator may choose interests; the tool never does",
    SubStep.FOLLOW.value: "the operator selects; the tool never follows",
    SubStep.NOTIFICATIONS.value: "declined with an explicit 'not now'",
    SubStep.APP_DOWNLOAD.value: "declined; always",
    SubStep.CONTACT_SYNC.value: "declined; always",
}

#: Steps the tool may complete without the operator. Everything else needs a person.
AUTO_STEPS: frozenset[str] = frozenset({SubStep.AVATAR.value, SubStep.BIO.value})

#: Steps that are always declined. No setting turns them into anything else.
ALWAYS_DECLINED: frozenset[str] = frozenset(
    {
        SubStep.NOTIFICATIONS.value,
        SubStep.APP_DOWNLOAD.value,
        SubStep.CONTACT_SYNC.value,
    }
)

#: Steps where the tool must never act on its own, even if the operator is in a hurry.
OPERATOR_ONLY: frozenset[str] = frozenset({SubStep.FOLLOW.value, SubStep.TOPICS.value})

#: Visible phrases that name each prompt. Lowercase; matched as substrings of the page text.
MARKERS: dict[str, tuple[str, ...]] = {
    SubStep.AVATAR.value: (
        "profile picture",
        "add a photo",
        "upload an image",
        "choose a picture",
        "add a profile photo",
    ),
    SubStep.BIO.value: (
        "describe yourself",
        "add a bio",
        "tell us about yourself",
        "write a short bio",
    ),
    SubStep.TOPICS.value: (
        "what do you want to see",
        "choose your interests",
        "select topics",
        "pick a few topics",
    ),
    SubStep.FOLLOW.value: (
        "who to follow",
        "follow people",
        "suggested accounts",
        "follow at least",
    ),
    SubStep.NOTIFICATIONS.value: (
        "turn on notifications",
        "enable notifications",
        "push notifications",
        "notify you when",
    ),
    SubStep.APP_DOWNLOAD.value: (
        "download the app",
        "get the app",
        "open in the app",
        "install the app",
    ),
    SubStep.CONTACT_SYNC.value: (
        "sync contacts",
        "find people you know",
        "upload your contacts",
        "connect your contacts",
    ),
}

E_ONBOARD_UNKNOWN = "E-ONBOARD-UNKNOWN"
E_ONBOARD_AMBIGUOUS = "E-ONBOARD-AMBIGUOUS"
E_ONBOARD_STEP = "E-ONBOARD-STEP"
E_ONBOARD_DECISION = "E-ONBOARD-DECISION"
E_ONBOARD_DECLINED = "E-ONBOARD-DECLINED"
E_ONBOARD_OPERATOR = "E-ONBOARD-OPERATOR"
E_ONBOARD_PRIVATE = "E-ONBOARD-PRIVATE"


class OnboardingError(RuntimeError):
    """A refusal with a stable code, so the console and the docs cannot drift."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = code

    def __str__(self) -> str:
        return f"{self.code}: {super().__str__()}"


def normalise(text: str) -> str:
    """Lowercase, collapse whitespace, and keep a label-sized prefix."""
    return " ".join(text.lower().split())[:MAX_MARKER]


def check_marker(marker: str) -> str:
    """Refuse a marker that looks like it carries an address or a code."""
    normalised = normalise(marker)
    if not normalised:
        raise OnboardingError("a rule needs the prompt's words", code=E_ONBOARD_UNKNOWN)
    if "@" in normalised or any(
        len(chunk) >= 4 and chunk.isdigit() for chunk in normalised.split()
    ):
        raise OnboardingError(
            "that prompt carries an address or a number; type a short label instead",
            code=E_ONBOARD_PRIVATE,
        )
    return normalised


@dataclass(frozen=True)
class SubStepPlan:
    """One sub-step: what was decided, what the default was, and what that means."""

    step: str
    state: SubStepState
    default: SubStepState
    note: str
    action: Action

    def to_dict(self) -> dict[str, str]:
        return {
            "step": self.step,
            "state": self.state.value,
            "default": self.default.value,
            "action": self.action.value,
            "note": self.note,
        }


@dataclass(frozen=True)
class Observation:
    """What a page text turned out to be: a known sub-step, or a remembered rule."""

    step: str | None
    rule: Rule | None

    @property
    def decision(self) -> SubStepState | None:
        return self.rule.decision if self.rule is not None else None


@dataclass(frozen=True)
class Rule:
    """A remembered answer for a prompt the marker table did not know."""

    marker: str
    decision: SubStepState
    platform: str = "x"
    locale: str = "en"

    def to_dict(self) -> dict[str, str]:
        return {
            "marker": self.marker,
            "decision": self.decision.value,
            "platform": self.platform,
            "locale": self.locale,
        }

    @classmethod
    def from_dict(cls, payload: Any) -> Rule:
        if not isinstance(payload, dict):
            raise ValueError("a rule must be an object")
        marker = str(payload.get("marker", "")).strip()
        if not marker:
            raise ValueError("a rule needs a marker")
        try:
            decision = SubStepState(str(payload.get("decision", "")))
        except ValueError as exc:
            raise ValueError(f"unknown rule decision: {payload.get('decision')!r}") from exc
        return cls(
            marker=normalise(marker),
            decision=decision,
            platform=str(payload.get("platform", "x")),
            locale=str(payload.get("locale", "en")),
        )


def identify(text: str) -> str:
    """Name the sub-step a page text belongs to.

    Returns the one match, raises ``E-ONBOARD-AMBIGUOUS`` when two different sub-steps match, and
    ``E-ONBOARD-UNKNOWN`` when none does. Never guesses from position.
    """
    haystack = normalise(text)
    found = [step for step in SUBSTEPS if any(marker in haystack for marker in MARKERS[step])]
    if not found:
        raise OnboardingError(
            "no known onboarding prompt matched; look at the page and record what to do",
            code=E_ONBOARD_UNKNOWN,
        )
    if len(found) > 1:
        raise OnboardingError(
            f"the page names more than one sub-step ({', '.join(found)}); handle one at a time",
            code=E_ONBOARD_AMBIGUOUS,
        )
    return found[0]


class Onboarding:
    """The decision record for one run's onboarding phase."""

    def __init__(
        self,
        *,
        platform: str = "x",
        locale: str = "en",
        decisions: dict[str, SubStepState] | None = None,
        rules: list[Rule] | None = None,
    ) -> None:
        self.platform = platform
        self.locale = locale
        self._states: dict[str, SubStepState] = {step: SubStepState.PENDING for step in SUBSTEPS}
        for step, state in (decisions or {}).items():
            if step not in self._states:
                raise ValueError(f"unknown sub-step in decisions: {step!r}")
            self._states[step] = state
        self.rules: list[Rule] = list(rules or [])

    # ------------------------------------------------------------------ plan

    def state(self, step: str) -> SubStepState:
        return self._states[self._check_step(step)]

    def plan(self) -> tuple[SubStepPlan, ...]:
        """One entry per sub-step, in reading order. Derived from the decisions."""
        return tuple(
            SubStepPlan(
                step=step,
                state=self._states[step],
                default=DEFAULTS[step],
                note=NOTES[step],
                action=self.action(step),
            )
            for step in SUBSTEPS
        )

    def counts(self) -> dict[str, int]:
        """How many sub-steps are in each state, including ``pending``."""
        counts = {state.value: 0 for state in SubStepState}
        for state in self._states.values():
            counts[state.value] += 1
        return counts

    def next_pending(self) -> str | None:
        for step in SUBSTEPS:
            if self._states[step] is SubStepState.PENDING:
                return step
        return None

    def action(self, step: str, *, available: bool = True) -> Action:
        """What the runner may do. ``available`` says whether the profile has an asset to fill."""
        step = self._check_step(step)
        state = self._states[step]
        if state is SubStepState.PENDING:
            return Action.NOTHING
        if state is SubStepState.DONE:
            return Action.NOTHING
        if state is SubStepState.MANUAL:
            return Action.HAND_OVER
        if state is SubStepState.AUTO:
            if step in AUTO_STEPS and available:
                return Action.FILL
            return Action.SKIP
        # SKIP
        if step in ALWAYS_DECLINED:
            return Action.DECLINE
        if step is SubStep.FOLLOW.value:
            # A skip on the follow screen is not a follow. The tool does nothing there.
            return Action.NOTHING
        return Action.SKIP

    # -------------------------------------------------------------- decisions

    def apply_defaults(self) -> tuple[SubStepPlan, ...]:
        """Resolve every pending sub-step to its documented default."""
        for step in SUBSTEPS:
            if self._states[step] is SubStepState.PENDING:
                self._states[step] = DEFAULTS[step]
        return self.plan()

    def decide(self, step: str, state: str | SubStepState) -> SubStepPlan:
        """Record one decision. Refuses anything the defaults forbid."""
        step = self._check_step(step)
        try:
            decision = SubStepState(str(state))
        except ValueError as exc:
            raise OnboardingError(
                f"unknown decision {state!r}; use {', '.join(s.value for s in SubStepState)}",
                code=E_ONBOARD_DECISION,
            ) from exc

        if decision is SubStepState.AUTO and step in ALWAYS_DECLINED:
            raise OnboardingError(
                f"{step!r} is always declined; it cannot be turned on",
                code=E_ONBOARD_DECLINED,
            )
        if decision is SubStepState.AUTO and step not in AUTO_STEPS:
            raise OnboardingError(
                f"{step!r} is never automatic; the operator decides it",
                code=E_ONBOARD_OPERATOR,
            )
        if decision is SubStepState.DONE and self._states[step] is SubStepState.PENDING:
            raise OnboardingError(
                f"decide {step!r} before marking it done",
                code=E_ONBOARD_DECISION,
            )

        self._states[step] = decision
        return next(entry for entry in self.plan() if entry.step == step)

    def mark_done(self, step: str) -> SubStepPlan:
        """Record that a sub-step finished. A skip stays a skip; it is already an outcome."""
        step = self._check_step(step)
        if self._states[step] is SubStepState.SKIP:
            return next(entry for entry in self.plan() if entry.step == step)
        return self.decide(step, SubStepState.DONE)

    # ------------------------------------------------------------------ rules

    def remember(self, marker: str, state: str | SubStepState) -> Rule:
        """Record a reusable answer for a prompt the marker table did not know."""
        try:
            decision = SubStepState(str(state))
        except ValueError as exc:
            raise OnboardingError(
                f"unknown decision {state!r}; use auto, skip, manual or done",
                code=E_ONBOARD_DECISION,
            ) from exc
        if decision is SubStepState.PENDING:
            raise OnboardingError("a rule cannot decide nothing", code=E_ONBOARD_DECISION)
        if decision is SubStepState.AUTO:
            raise OnboardingError(
                "an unknown prompt is never automatic; decide it by hand",
                code=E_ONBOARD_OPERATOR,
            )
        rule = Rule(
            marker=check_marker(marker),
            decision=decision,
            platform=self.platform,
            locale=self.locale,
        )
        self.rules = [
            item
            for item in self.rules
            if not (item.marker == rule.marker and item.platform == rule.platform)
        ]
        self.rules.append(rule)
        return rule

    def observe(self, text: str) -> Observation:
        """Name the sub-step a page text belongs to, using a remembered rule first."""
        haystack = normalise(text)
        for rule in self.rules:
            if rule.platform == self.platform and rule.marker in haystack:
                return Observation(step=None, rule=rule)
        return Observation(step=identify(text), rule=None)

    # ------------------------------------------------------------ persistence

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": ONBOARDING_SCHEMA,
            "platform": self.platform,
            "locale": self.locale,
            "decisions": {step: self._states[step].value for step in SUBSTEPS},
            "rules": [rule.to_dict() for rule in self.rules],
        }

    @classmethod
    def from_dict(cls, payload: Any) -> Onboarding:
        if not isinstance(payload, dict):
            raise ValueError("an onboarding document must be an object")
        schema = payload.get("schema")
        if schema != ONBOARDING_SCHEMA:
            raise ValueError(f"unsupported onboarding schema: {schema!r}")
        extra = set(payload) - ONBOARDING_KEYS
        if extra:
            raise ValueError(f"unexpected onboarding field(s): {', '.join(sorted(extra))}")

        raw = payload.get("decisions", {})
        if not isinstance(raw, dict):
            raise ValueError("onboarding decisions must be an object")
        decisions: dict[str, SubStepState] = {}
        for step, value in raw.items():
            if step not in SUBSTEPS:
                raise ValueError(f"unknown sub-step in decisions: {step!r}")
            try:
                decisions[str(step)] = SubStepState(str(value))
            except ValueError as exc:
                raise ValueError(f"unknown state for {step!r}: {value!r}") from exc

        rules = payload.get("rules", [])
        if not isinstance(rules, list):
            raise ValueError("onboarding rules must be a list")

        return cls(
            platform=str(payload.get("platform", "x")),
            locale=str(payload.get("locale", "en")),
            decisions=decisions,
            rules=[Rule.from_dict(item) for item in rules],
        )

    def save(self, path: str | Path) -> Path:
        """Write the decisions atomically, owner-readable only."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n"

        descriptor, temporary = tempfile.mkstemp(
            dir=target.parent, prefix=".onboarding-", suffix=".tmp"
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
    def load(cls, path: str | Path) -> Onboarding:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    # ---------------------------------------------------------------- render

    def render(self) -> str:
        counts = self.counts()
        lines = [
            f"onboarding  platform {self.platform}  locale {self.locale}"
            f"  done {counts['done']}  skipped {counts['skip']}"
            f"  pending {counts['pending']}"
        ]
        lines.append(f"  {'#':>2}  {'sub-step':<14} {'state':<8} {'action':<9} note")
        for index, entry in enumerate(self.plan(), start=1):
            lines.append(
                f"  {index:>2}  {entry.step:<14} {entry.state.value:<8} "
                f"{entry.action.value:<9} {entry.note}".rstrip()
            )
        if self.rules:
            lines.append(f"  rules: {len(self.rules)} remembered")
        return "\n".join(lines)

    # ---------------------------------------------------------------- helpers

    def _check_step(self, step: str) -> str:
        if step not in SUBSTEPS:
            raise OnboardingError(
                f"unknown sub-step {step!r}; use {', '.join(SUBSTEPS)}",
                code=E_ONBOARD_STEP,
            )
        return step


#: The run states in which an unknown prompt is a pause, not a failure.
PAUSE_STATE = RunState.PAUSED


def pause_for_unknown(run: Any) -> None:
    """Pause a running run because the page asked something unrecognised.

    Kept here rather than in the step map so the rule has one home: an unknown prompt is a pause
    with the page in front of the operator, never a guess and never a click.
    """
    if run.state is RunState.RUNNING:
        run.transition(PAUSE_STATE)


def default_plan() -> tuple[SubStepPlan, ...]:
    """The documented plan, with every default applied. Used by the docs and the tests."""
    return Onboarding().apply_defaults()


__all__ = [
    "ALWAYS_DECLINED",
    "AUTO_STEPS",
    "Action",
    "DEFAULTS",
    "E_ONBOARD_AMBIGUOUS",
    "E_ONBOARD_DECLINED",
    "E_ONBOARD_DECISION",
    "E_ONBOARD_OPERATOR",
    "E_ONBOARD_PRIVATE",
    "E_ONBOARD_STEP",
    "E_ONBOARD_UNKNOWN",
    "MARKERS",
    "NOTES",
    "ONBOARDING_SCHEMA",
    "OPERATOR_ONLY",
    "SUBSTEPS",
    "Observation",
    "Onboarding",
    "OnboardingError",
    "Rule",
    "SubStep",
    "SubStepPlan",
    "SubStepState",
    "check_marker",
    "default_plan",
    "identify",
    "normalise",
    "pause_for_unknown",
]
