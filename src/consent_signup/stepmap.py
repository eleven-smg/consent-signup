"""A terminal step map: the operator's control surface (#6).

The map renders the six steps from :data:`~consent_signup.state.STEPS` and accepts one command
per line. Every rule lives in :class:`~consent_signup.state.Run`; the map derives the rows from
that object and never keeps a second copy of the run state.

No browser is involved. This is the offline control surface the visible driver will sit under:
take-over hands the step to the operator, ``continue`` resumes at the next step, ``handback``
resumes at the same one, and a skipped or entered step is recorded in the checkpoint history.
"""

from __future__ import annotations

import sys
from contextlib import suppress
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import TextIO

from .browser.captcha import (
    CAPTCHA_HELP_URL,
    CONTINUE_LABEL,
    E_CHALLENGE_PRESENT,
    TIMEOUT_REASON,
    UNKNOWN_REASON,
    CaptchaDetection,
    CaptchaPause,
    CaptchaSource,
    continue_after_captcha,
    pause_for_captcha,
)
from .failures import lookup
from .onboarding import (
    E_ONBOARD_AMBIGUOUS,
    E_ONBOARD_UNKNOWN,
    Onboarding,
    OnboardingError,
    pause_for_unknown,
)
from .state import STEPS, Run, RunState, TransitionError

DEFAULT_MAP_PATH = Path(".runs/stepmap.json")

HELP = (
    "commands: start, done, takeover, handback, continue, resume, skip, "
    "enter <step>, stuck [code|reason], captcha [frame|container|page|timeout], solved, "
    "onboard [step [state]], unknown <prompt>, remember <state>, save, map, quit"
)


def onboarding_path_for(checkpoint: Path) -> Path:
    """The decisions file that sits next to a checkpoint."""
    return checkpoint.with_name(checkpoint.stem + ".onboarding.json")


def captcha_path_for(checkpoint: Path) -> Path:
    """The fail-safe CAPTCHA pause reason that sits next to a checkpoint."""
    return checkpoint.with_name(checkpoint.stem + ".captcha.json")


class RowStatus(str, Enum):
    """How one row looks. Derived from ``Run`` plus the operator's skip and stuck notes."""

    PENDING = "pending"
    ACTIVE = "active"
    WAITING = "waiting"
    DONE = "done"
    SKIPPED = "skipped"
    STUCK = "stuck"


@dataclass(frozen=True)
class Row:
    step: str
    status: RowStatus
    note: str = ""


class StepMap:
    """Wrap one :class:`Run` and apply operator commands to it."""

    def __init__(
        self,
        run: Run | None = None,
        *,
        checkpoint: Path | None = None,
        stuck: dict[str, str] | None = None,
        onboarding: Onboarding | None = None,
        captcha: CaptchaPause | None = None,
    ) -> None:
        self.run = run or Run()
        self.checkpoint = checkpoint
        self.stuck: dict[str, str] = dict(stuck or {})
        self.onboarding = onboarding or Onboarding()
        self.captcha = captcha
        self.pending_prompt = ""

    @classmethod
    def load_or_new(cls, path: str | Path) -> StepMap:
        """Resume the checkpoint and its decisions if they exist, otherwise start fresh."""
        target = Path(path)
        decisions = onboarding_path_for(target)
        pause_path = captcha_path_for(target)
        onboarding = Onboarding.load(decisions) if decisions.exists() else None
        captcha = CaptchaPause.load(pause_path) if pause_path.exists() else None
        if target.exists():
            run = Run.load(target)
            # The sidecar is written before a pausing checkpoint and removed after a resuming one.
            # A hard stop between those writes must therefore fail safe, never lose the pause.
            if captcha is not None and run.step == "captcha" and run.state is RunState.RUNNING:
                run.transition(RunState.PAUSED)
            if run.step == "captcha" and run.state is RunState.PAUSED and captcha is None:
                captcha = CaptchaPause(
                    reason=(
                        "the run is paused at captcha; look at the visible page before continuing"
                    )
                )
            if run.step != "captcha" or run.state not in (RunState.RUNNING, RunState.PAUSED):
                captcha = None
            return cls(run, checkpoint=target, onboarding=onboarding, captcha=captcha)
        return cls(checkpoint=target, onboarding=onboarding)

    # ------------------------------------------------------------------ rows

    @property
    def current_index(self) -> int:
        if self.run.step in STEPS:
            return STEPS.index(self.run.step)
        if self.run.state is RunState.IDLE:
            return 0
        return len(STEPS)

    def rows(self) -> tuple[Row, ...]:
        """One row per step, in map order. Nothing is hardcoded here."""
        rows: list[Row] = []
        for index, step in enumerate(STEPS):
            if step in self.run.completed:
                rows.append(Row(step, RowStatus.DONE))
            elif step in self.stuck:
                rows.append(Row(step, RowStatus.STUCK, self.stuck[step]))
            elif step == self.run.step and self.run.state is RunState.RUNNING:
                rows.append(Row(step, RowStatus.ACTIVE, "take-over is available on this row"))
            elif step == self.run.step and self.run.state in (
                RunState.TAKEOVER,
                RunState.PAUSED,
            ):
                note = (
                    self.captcha.reason
                    if step == "captcha" and self.captcha is not None
                    else "the operator has the page"
                )
                rows.append(Row(step, RowStatus.WAITING, note))
            elif index < self.current_index:
                rows.append(Row(step, RowStatus.SKIPPED, "not completed; passed by the operator"))
            else:
                rows.append(Row(step, RowStatus.PENDING))
        return tuple(rows)

    def render(self) -> str:
        """A plain-text table. No colour, no cursor movement, safe in any terminal."""
        lines = [
            f"consent-signup step map  run {self.run.run_id[:4]}  state {self.run.state.value}"
            + (f"  step {self.run.step}" if self.run.step else "")
        ]
        lines.append(f"  {'#':>2}  {'step':<8} {'status':<8} note")
        for index, row in enumerate(self.rows(), start=1):
            note = row.note
            if row.status is RowStatus.STUCK:
                note = f"stuck: {note}; take over to finish it by hand"
            lines.append(f"  {index:>2}  {row.step:<8} {row.status.value:<8} {note}".rstrip())
        if self.run.state is RunState.TAKEOVER:
            lines.append("take over: finish this page, then `continue` (next step) or `handback`")
        lines.append("")
        lines.append(self.onboarding.render())
        if (
            self.captcha is not None
            and self.run.step == "captcha"
            and self.run.state is RunState.PAUSED
        ):
            lines.append("")
            lines.append(f"captcha paused: {self.captcha.reason}")
            lines.append(f"What is a CAPTCHA? {CAPTCHA_HELP_URL}")
            lines.append(f"`solved` = {CONTINUE_LABEL}")
            if self.captcha.confirmation_required:
                lines.append("the last signal was a timeout; confirm the page is clear by eye")
        lines.append(HELP)
        return "\n".join(lines)

    # --------------------------------------------------------------- commands

    def apply(self, line: str) -> tuple[str, bool]:
        """Apply one command. Returns ``(message, keep_going)``."""
        parts = line.strip().split(maxsplit=1)
        if not parts:
            return ("", True)
        command = parts[0].lower()
        argument = parts[1].strip() if len(parts) > 1 else ""
        handler = {
            "start": self._start,
            "done": self._done,
            "takeover": self._takeover,
            "handback": self._handback,
            "continue": self._continue,
            "resume": self._resume,
            "skip": self._skip,
            "enter": self._enter,
            "stuck": self._stuck,
            "captcha": self._captcha,
            "solved": self._solved,
            "onboard": self._onboard,
            "unknown": self._unknown,
            "remember": self._remember,
            "save": self._save,
            "map": self._map,
            "help": lambda _: (HELP, True),
            "quit": self._quit,
            "exit": self._quit,
        }.get(command)
        if handler is None:
            return (f"unknown command {command!r}; {HELP}", True)
        try:
            return handler(argument)
        except (TransitionError, OnboardingError) as exc:
            return (f"refused: {exc}", True)

    def _start(self, _: str) -> tuple[str, bool]:
        if self.run.state is not RunState.IDLE:
            return (f"already {self.run.state.value}", True)
        step = self.run.start()
        return (f"started at {step}", True)

    def _done(self, _: str) -> tuple[str, bool]:
        if self.run.state is RunState.TAKEOVER:
            return (
                "the operator has the page; use `continue` for the next step or "
                "`handback` for this one",
                True,
            )
        if self.run.state is not RunState.RUNNING:
            return (f"cannot finish a step while {self.run.state.value}", True)
        finished = self.run.step
        following = self.run.advance()
        return (f"{finished} done; next {following or 'none (run complete)'}", True)

    def _takeover(self, _: str) -> tuple[str, bool]:
        if self.run.state is not RunState.RUNNING:
            return (f"cannot take over while {self.run.state.value}", True)
        self.run.transition(RunState.TAKEOVER)
        return (f"take over {self.run.step}; the run will not move until you continue", True)

    def _handback(self, _: str) -> tuple[str, bool]:
        if self.run.state is not RunState.TAKEOVER:
            return ("nothing to hand back", True)
        self.run.transition(RunState.RUNNING)
        return (f"running again at {self.run.step}, same step", True)

    def _continue(self, _: str) -> tuple[str, bool]:
        if self.run.state is not RunState.TAKEOVER:
            return ("`continue` only applies after a take-over", True)
        finished = self.run.step
        self.run.transition(RunState.RUNNING)
        following = self.run.advance()
        return (
            f"continued past {finished}; next {following or 'none (run complete)'}",
            True,
        )

    def _resume(self, _: str) -> tuple[str, bool]:
        if self.run.state is not RunState.PAUSED:
            return (f"nothing to resume while {self.run.state.value}", True)
        if self.captcha is not None and self.run.step == "captcha":
            return (f"use `solved` for {CONTINUE_LABEL}", True)
        self.run.transition(RunState.RUNNING)
        return (f"resumed at {self.run.step}", True)

    def _skip(self, _: str) -> tuple[str, bool]:
        if self.run.state is not RunState.RUNNING:
            return (f"cannot skip while {self.run.state.value}", True)
        skipped = self.run.step
        following = self.run.skip()
        return (f"skipped {skipped}; next {following or 'none (run complete)'}", True)

    def _enter(self, argument: str) -> tuple[str, bool]:
        if not argument:
            return (f"enter needs a step: {', '.join(STEPS)}", True)
        if self.captcha is not None:
            return (f"finish the CAPTCHA pause with `solved` before entering {argument}", True)
        step = self.run.enter(argument)
        return (f"entered at {step}; earlier steps are recorded as skipped", True)

    def _stuck(self, argument: str) -> tuple[str, bool]:
        if self.run.state is not RunState.RUNNING:
            return (f"cannot mark stuck while {self.run.state.value}", True)
        step = self.run.step or ""
        reason = argument or "no reason given"
        if argument:
            with suppress(KeyError):
                reason = lookup(argument).message
                if argument.upper() == E_CHALLENGE_PRESENT and step == "captcha":
                    return self._pause_captcha(
                        CaptchaDetection(
                            present=True,
                            source=CaptchaSource.PAGE,
                            reason=reason,
                        )
                    )
        self.stuck[step] = reason
        self.run.transition(RunState.TAKEOVER)
        return (f"{step} is stuck: {self.stuck[step]}; take over to finish it by hand", True)

    def _captcha(self, argument: str) -> tuple[str, bool]:
        source_name = argument or "page"
        try:
            source = CaptchaSource(source_name)
        except ValueError:
            return ("captcha needs frame, container, page or timeout", True)
        if source in (CaptchaSource.NONE,):
            return ("captcha needs frame, container, page or timeout", True)
        reasons = {
            CaptchaSource.FRAME: "a visible challenge frame is on the page",
            CaptchaSource.CONTAINER: "a visible challenge container is on the page",
            CaptchaSource.PAGE: UNKNOWN_REASON,
            CaptchaSource.TIMEOUT: TIMEOUT_REASON,
        }
        return self._pause_captcha(
            CaptchaDetection(
                present=True,
                source=source,
                reason=reasons[source],
                confirmation_required=source is CaptchaSource.TIMEOUT,
            )
        )

    def _pause_captcha(self, detection: CaptchaDetection) -> tuple[str, bool]:
        self.captcha = pause_for_captcha(self.run, detection)
        if self.checkpoint is not None:
            self._persist(self.checkpoint)
        return (
            f"captcha paused: {self.captcha.reason}; `{CONTINUE_LABEL}` is `solved`",
            True,
        )

    def _solved(self, _: str) -> tuple[str, bool]:
        if self.captcha is None:
            return ("no detected CAPTCHA pause to continue from", True)
        following = continue_after_captcha(self.run)
        self.captcha = None
        if self.checkpoint is not None:
            self._persist(self.checkpoint)
        return (f"continued past captcha; next {following or 'none (run complete)'}", True)

    def _onboard(self, argument: str) -> tuple[str, bool]:
        parts = argument.split()
        if not parts:
            return (self.onboarding.render(), True)
        if parts[0] == "defaults":
            self.onboarding.apply_defaults()
            return (self.onboarding.render(), True)
        step = parts[0]
        if len(parts) == 1:
            entry = next((item for item in self.onboarding.plan() if item.step == step), None)
            if entry is None:
                return (f"unknown sub-step {step!r}", True)
            return (
                f"{entry.step}: {entry.state.value} ({entry.action.value}); {entry.note}",
                True,
            )
        entry = self.onboarding.decide(step, parts[1])
        return (f"{entry.step}: {entry.state.value} ({entry.action.value})", True)

    def _unknown(self, argument: str) -> tuple[str, bool]:
        if not argument.strip():
            return ("unknown needs the prompt text you can see", True)
        try:
            observation = self.onboarding.observe(argument)
        except OnboardingError as exc:
            if exc.code != E_ONBOARD_UNKNOWN:
                if exc.code == E_ONBOARD_AMBIGUOUS:
                    pause_for_unknown(self.run)
                return (f"refused: {exc}", True)
            self.pending_prompt = argument
            pause_for_unknown(self.run)
            return (
                f"{lookup(E_ONBOARD_UNKNOWN).message} Paused; look at the page, then "
                "`remember skip`, `remember manual` or `remember done`.",
                True,
            )
        if observation.rule is not None:
            rule = observation.rule
            return (
                f"a remembered rule applies: {rule.decision.value} for {rule.marker!r}",
                True,
            )
        return (
            f"this looks like the {observation.step} prompt; "
            f"use `onboard {observation.step} <state>`",
            True,
        )

    def _remember(self, argument: str) -> tuple[str, bool]:
        if not self.pending_prompt:
            return ("nothing to remember; use `unknown <prompt>` first", True)
        rule = self.onboarding.remember(self.pending_prompt, argument)
        self.pending_prompt = ""
        return (
            f"remembered {rule.decision.value} for {rule.marker!r} "
            f"on {rule.platform}/{rule.locale}",
            True,
        )

    def _persist(self, target: Path) -> tuple[Path, Path]:
        """Save the reason before the pausing checkpoint, and clear it after the resume."""
        pause_path = captcha_path_for(target)
        if self.captcha is not None:
            self.captcha.save(pause_path)
        written = self.run.save(target)
        if self.captcha is None:
            pause_path.unlink(missing_ok=True)
        decisions = self.onboarding.save(onboarding_path_for(written))
        return written, decisions

    def _save(self, argument: str) -> tuple[str, bool]:
        target = Path(argument) if argument else self.checkpoint
        if target is None:
            return ("no checkpoint path; use `save <path>`", True)
        written, decisions = self._persist(target)
        self.checkpoint = written
        return (f"saved {written} and {decisions}", True)

    def _map(self, _: str) -> tuple[str, bool]:
        return (self.render(), True)

    def _quit(self, _: str) -> tuple[str, bool]:
        message = self.finish()
        return (message, False)

    # --------------------------------------------------------------- lifecycle

    def finish(self) -> str:
        """Pause a live run, save the checkpoint, and return the closing message."""
        if self.run.state in (RunState.RUNNING, RunState.TAKEOVER):
            self.run.transition(RunState.PAUSED)
        saved = ""
        if self.checkpoint is not None:
            written, decisions = self._persist(self.checkpoint)
            saved = f"; saved {written} and {decisions}"
        if self.run.state is RunState.DONE:
            return f"finished{saved}"
        return f"paused at {self.run.step or 'none'}{saved}"


def run_console(map_state: StepMap, source: TextIO, sink: TextIO) -> int:
    """Read one command per line until ``quit`` or end of input."""
    sink.write(map_state.render() + "\n")
    for line in source:
        message, keep_going = map_state.apply(line)
        if message:
            sink.write(message + "\n")
        if not keep_going:
            return 0
    sink.write(map_state.finish() + "\n")
    return 0


def console(path: str | Path = DEFAULT_MAP_PATH, source: TextIO | None = None) -> int:
    """Entry point used by ``consent-signup --map``."""
    try:
        map_state = StepMap.load_or_new(path)
    except (ValueError, OSError) as exc:
        print(f"cannot open the step map: {exc}", file=sys.stderr)
        return 2
    return run_console(map_state, source or sys.stdin, sys.stdout)
