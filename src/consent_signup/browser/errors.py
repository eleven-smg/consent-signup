"""Typed refusals for the browser package."""

from __future__ import annotations

E_BROWSER_SELECTOR = "E-BROWSER-SELECTOR"
E_BROWSER_SCRIPT = "E-BROWSER-SCRIPT"
E_BROWSER_UNKNOWN = "E-BROWSER-UNKNOWN"
E_BROWSER_NO_DRIVER = "E-BROWSER-NO-DRIVER"
E_SELECTOR_MOVED = "E-SELECTOR-MOVED"

#: Re-exported so the browser package and the unattended rules cannot disagree about the code.
E_HEADLESS = "E-HEADLESS"


class BrowserError(RuntimeError):
    """A refusal with a stable code, so the CLI and the docs cannot drift."""

    def __init__(self, message: str, *, code: str = E_BROWSER_SCRIPT) -> None:
        super().__init__(message)
        self.code = code

    def __str__(self) -> str:
        return f"{self.code}: {super().__str__()}"
