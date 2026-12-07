"""The step-map window's logic, with no pixels in it (#6).

The window itself is a thin shell over this class, and this class is a thin shell over
:class:`consent_signup.stepmap.StepMap`. That is deliberate: the terminal map already knows how to
take over, hand back, continue, skip and pause on close, and a second implementation of those rules
would be a second place for them to go wrong.

So everything here is a *view* decision:

* which buttons a row offers, given its status;
* which row is selected, and what the arrow keys do to that selection;
* what a button press means, as one command string for :meth:`StepMap.apply`;
* what closing the window does - exactly what ``quit`` does in the terminal: pause a live run and
  save the checkpoint.

No toolkit is imported at module scope, so this module works on a machine with no display and in the
dev container, and the whole model is testable without opening a window.
"""

from __future__ import annotations

from dataclasses import dataclass

from .browser.captcha import CONTINUE_LABEL
from .state import RunState
from .stepmap import RowStatus, StepMap

#: Closing the window is the same decision as typing ``quit``: pause and save, never abandon.
CLOSE_COMMAND = "quit"


@dataclass(frozen=True)
class Button:
    """One clickable thing. ``command`` is exactly what the terminal map would read."""

    id: str
    label: str
    command: str

    def __str__(self) -> str:
        return f"{self.label} [{self.command}]"


@dataclass(frozen=True)
class RowView:
    """A step, how it looks, and what the operator may do to it right now."""

    step: str
    status: str
    note: str
    buttons: tuple[Button, ...] = ()

    @property
    def selected_text(self) -> str:
        return f"{self.step}: {self.status}"


#: Buttons per row status. A row that cannot be acted on offers nothing, rather than a button that
#: would only print a refusal.
def row_buttons(
    step: str,
    status: RowStatus,
    *,
    state: RunState = RunState.IDLE,
    captcha: bool = False,
) -> tuple[Button, ...]:
    """What the operator may do to this row, given the run state behind it.

    ``waiting`` covers two different situations and they do not take the same buttons: after a
    take-over the choices are hand back or continue, while a paused run needs resume, and a paused
    CAPTCHA needs its own confirmation. Offering ``skip`` after a take-over would only print a
    refusal, so it is not offered.
    """
    if status is RowStatus.ACTIVE:
        return (
            Button(f"{step}.takeover", "Take over", "takeover"),
            Button(f"{step}.skip", "Skip", "skip"),
        )
    if status is RowStatus.WAITING:
        if captcha:
            return (Button(f"{step}.solved", CONTINUE_LABEL, "solved"),)
        if state is RunState.TAKEOVER:
            return (
                Button(f"{step}.handback", "Hand back", "handback"),
                Button(f"{step}.continue", "Continue", "continue"),
            )
        return (Button(f"{step}.resume", "Resume", "resume"),)
    if status is RowStatus.PENDING:
        return (Button(f"{step}.enter", "Go to step", f"enter {step}"),)
    if status is RowStatus.STUCK:
        return (Button(f"{step}.enter", "Try again", f"enter {step}"),)
    return ()


#: One-key shortcuts, for an operator who never touches the mouse. These are the same words the
#: terminal accepts, so muscle memory transfers.
SHORTCUTS: dict[str, str] = {
    "t": "takeover",
    "h": "handback",
    "c": "continue",
    "s": "skip",
}


class StepView:
    """Selection, buttons and close semantics for one :class:`StepMap`."""

    def __init__(self, map_state: StepMap) -> None:
        self.map = map_state
        self.selected = 0
        self.closed = False
        self.transcript: list[str] = []
        self.follow()

    # ------------------------------------------------------------------ rows

    def rows(self) -> tuple[RowView, ...]:
        result: list[RowView] = []
        for index, row in enumerate(self.map.rows()):
            buttons = row_buttons(
                row.step,
                row.status,
                state=self.map.run.state,
                captcha=self.map.captcha is not None and row.step == "captcha",
            )
            # Only the selected row is actionable, which is what keeps one click from acting on a
            # row the operator was not looking at.
            result.append(
                RowView(
                    step=row.step,
                    status=row.status.value,
                    note=row.note,
                    buttons=buttons if index == self.selected else (),
                )
            )
        return tuple(result)

    @property
    def current(self) -> RowView:
        rows = self.rows()
        if not rows:
            return RowView(step="", status="empty", note="")
        return rows[min(self.selected, len(rows) - 1)]

    def buttons(self) -> tuple[Button, ...]:
        """The selected row's buttons, then the ones that always apply."""
        return self.current.buttons + self.global_buttons()

    def global_buttons(self) -> tuple[Button, ...]:
        return (
            Button("map.start", "Start", "start"),
            Button("map.save", "Save checkpoint", "save"),
            Button("map.close", "Close and pause", CLOSE_COMMAND),
        )

    # ------------------------------------------------------------------ selection

    def select(self, index: int) -> int:
        count = len(self.map.rows())
        if count:
            self.selected = max(0, min(index, count - 1))
        return self.selected

    def select_step(self, step: str) -> int:
        for index, row in enumerate(self.map.rows()):
            if row.step == step:
                return self.select(index)
        return self.selected

    def move(self, delta: int) -> int:
        return self.select(self.selected + delta)

    # ------------------------------------------------------------------ actions

    def press(self, button_id: str) -> str:
        """Click a button by id. Unknown or currently-offered-nowhere buttons do nothing harmful."""
        if self.closed:
            return "the window is closed; the checkpoint is saved"
        button = next((item for item in self.buttons() if item.id == button_id), None)
        if button is None:
            return f"no button {button_id} on this row"
        return self.command(button.command)

    def command(self, line: str) -> str:
        """Run one command through the real step map and keep the transcript."""
        if self.closed:
            return "the window is closed; the checkpoint is saved"
        message, keep_going = self.map.apply(line)
        if message:
            self.transcript.append(message)
        self.follow()
        if not keep_going:
            self.closed = True
        return message

    def follow(self) -> int:
        """Keep the selection on the step the run is actually on.

        After ``continue`` the next row becomes active, and its buttons must be the ones on screen
        without the operator having to arrow down to find them.
        """
        step = self.map.run.step
        if step:
            return self.select_step(step)
        return self.selected

    def key(self, key: str) -> str:
        """One key press. Returns a message when the key did something, else an empty string."""
        if self.closed:
            return "the window is closed; the checkpoint is saved"
        if key in {"Down", "Tab", "Right"}:
            self.move(1)
            return ""
        if key in {"Up", "ISO_Left_Tab", "Left"}:
            self.move(-1)
            return ""
        if key == "Home":
            self.select(0)
            return ""
        if key == "End":
            self.select(len(self.map.rows()) - 1)
            return ""
        if key in {"Return", "KP_Enter", "space"}:
            buttons = self.current.buttons
            return self.press(buttons[0].id) if buttons else "nothing to do on this row"
        if key.lower() in SHORTCUTS:
            return self.command(SHORTCUTS[key.lower()])
        if key == "Escape":
            return self.close()
        return ""

    # ------------------------------------------------------------------ close

    def close(self) -> str:
        """The window's close button: pause a live run and save, exactly once."""
        if self.closed:
            return "the window is closed; the checkpoint is saved"
        message = self.map.finish()
        self.closed = True
        self.transcript.append(message)
        return message

    # ------------------------------------------------------------------ text

    def render(self) -> str:
        """What the window shows, as text. Used by the shell and by tests."""
        lines = [f"run {self.map.run.run_id}  state {self.map.run.state.value}"]
        for index, row in enumerate(self.rows()):
            marker = ">" if index == self.selected else " "
            buttons = "  ".join(f"[{item.label}]" for item in row.buttons)
            lines.append(f"{marker} {row.step:<10} {row.status:<8} {buttons}".rstrip())
        if self.transcript:
            lines.append("")
            lines.extend(self.transcript[-5:])
        return "\n".join(lines)


__all__ = [
    "CLOSE_COMMAND",
    "Button",
    "RowView",
    "SHORTCUTS",
    "StepView",
    "row_buttons",
]
