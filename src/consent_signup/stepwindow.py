"""The visible step-map window (#6). A thin Tk shell over :class:`stepview.StepView`.

Tkinter is imported **inside** :func:`open_window`, never at module scope: the dev container and CI
have no display and no Tk, and the rest of the tool must keep working there. Asking for a window on
such a machine is a typed refusal (:data:`E_UI_NO_TOOLKIT`), not a traceback.

The shell owns no rules. It draws what :class:`StepView` offers, forwards a click as a button id and
a key as a key name, and routes the window manager's close request to :meth:`StepView.close`, which
pauses the run and saves the checkpoint. There is no second copy of the take-over logic here.
"""

from __future__ import annotations

from typing import Any

from .failures import lookup
from .stepview import StepView

E_UI_NO_TOOLKIT = "E-UI-NO-TOOLKIT"

#: Keys the window binds. Tk names them; the view decides what they mean.
KEYS = (
    "Up",
    "Down",
    "Left",
    "Right",
    "Home",
    "End",
    "Return",
    "KP_Enter",
    "Tab",
    "Shift-Tab",
    "Escape",
    "space",
    "t",
    "h",
    "c",
    "s",
)


class WindowError(RuntimeError):
    """A window could not be opened. ``code`` is the taxonomy code."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = lookup(code).code

    def __str__(self) -> str:
        return f"{self.code}: {super().__str__()}"


def toolkit() -> Any | None:
    """The tkinter module, or ``None`` where there is no display or no Tk.

    Both failure modes look the same to the caller: no window is possible. Importing Tk on a
    headless Linux box succeeds and only fails on ``Tk()``, so the probe has to try a root window.
    """
    try:
        import tkinter  # noqa: PLC0415 - deliberately imported on demand only
    except ImportError:
        return None
    return tkinter


def open_window(
    view: StepView, *, title: str = "Consent signup", withdraw: bool = False
) -> StepWindow:
    """Build the window, or refuse with :data:`E_UI_NO_TOOLKIT`.

    ``withdraw`` builds the widgets without showing them. It exists so a test can exercise real
    buttons, real focus and the real close handler without flashing a window at the operator.
    """
    tk = toolkit()
    if tk is None:
        raise WindowError(
            "this Python has no tkinter. The terminal map works everywhere: consent-signup --map",
            code=E_UI_NO_TOOLKIT,
        )
    try:
        root = tk.Tk()
    except Exception as exc:  # noqa: BLE001 - Tk raises TclError, which is not importable everywhere
        raise WindowError(
            f"no display is available for a window ({exc}). The terminal map works everywhere: "
            "consent-signup --map",
            code=E_UI_NO_TOOLKIT,
        ) from exc
    return StepWindow(view, root, title=title, withdraw=withdraw)


class StepWindow:
    """One window: the rows, their buttons, a transcript and the close handler."""

    def __init__(self, view: StepView, root: Any, *, title: str, withdraw: bool = False) -> None:
        import tkinter as tk  # noqa: PLC0415 - the caller already proved Tk exists

        self.view = view
        self.root = root
        self.tk = tk
        self.root.title(title)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.body = tk.Frame(root, padx=12, pady=12)
        self.body.pack(fill="both", expand=True)
        self.status = tk.Label(root, anchor="w", padx=12)
        self.status.pack(fill="x")
        self.log = tk.Text(root, height=8, width=72, state="disabled")
        self.log.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        for key in KEYS:
            self.root.bind(f"<{key}>", self._on_key)
        self._buttons: dict[str, Any] = {}
        self._destroyed = False
        self.refresh()
        if withdraw:
            self.root.withdraw()

    # ------------------------------------------------------------------ drawing

    def refresh(self) -> None:
        """Redraw from the view. The view is the only source of what a row may do."""
        tk = self.tk
        for child in self.body.winfo_children():
            child.destroy()
        self._buttons.clear()
        for index, row in enumerate(self.view.rows()):
            frame = tk.Frame(self.body)
            frame.pack(fill="x", pady=2)
            marker = "> " if index == self.view.selected else "  "
            label = tk.Label(frame, text=f"{marker}{row.step}: {row.status}", width=34, anchor="w")
            label.pack(side="left")
            for button in row.buttons:
                widget = tk.Button(
                    frame,
                    text=button.label,
                    command=lambda bid=button.id: self.press(bid),
                )
                widget.pack(side="left", padx=4)
                self._buttons[button.id] = widget
        for button in self.view.global_buttons():
            widget = tk.Button(
                self.body,
                text=button.label,
                command=lambda bid=button.id: self.press(bid),
            )
            widget.pack(side="left", padx=4, pady=8)
            self._buttons[button.id] = widget
        self.status.config(text=f"state {self.view.map.run.state.value}")
        self._write_log()

    def _write_log(self) -> None:
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("end", "\n".join(self.view.transcript[-8:]))
        self.log.config(state="disabled")

    # ------------------------------------------------------------------ events

    def press(self, button_id: str) -> str:
        if button_id == "map.close":
            return self.close()
        message = self.view.press(button_id)
        if not self._destroyed:
            self.refresh()
        return message

    def _on_key(self, event: Any) -> str:
        if event.keysym == "Escape":
            self.close()
            return "break"
        key = event.keysym
        # Shift-Tab arrives as Tab with the shift bit set; the view calls it ISO_Left_Tab.
        if key == "Tab" and getattr(event, "state", 0) & 0x1:
            key = "ISO_Left_Tab"
        self.view.key(key)
        if not self._destroyed:
            self.refresh()
        return "break"

    def focus_chain(self) -> list[str]:
        """The buttons a keyboard user can reach, in tab order. A test reads this."""
        return [button_id for button_id, _ in self._buttons.items()]

    def close(self) -> str:
        """The window manager's close: pause and save first, then destroy the widgets."""
        message = self.view.close()
        if not self._destroyed:
            self._destroyed = True
            self.root.destroy()
        return message

    def run(self) -> str:
        """Block until the operator closes the window, then return the closing message."""
        self.root.mainloop()
        if not self.view.closed:
            return self.view.close()
        return self.view.transcript[-1] if self.view.transcript else ""


__all__ = ["E_UI_NO_TOOLKIT", "KEYS", "StepWindow", "WindowError", "open_window", "toolkit"]
