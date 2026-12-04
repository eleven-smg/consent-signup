"""Offline half of the visible browser layer (#6, #14).

``pages`` names a page state from a url, a title and visible text. ``selectors`` is the single
checklist of elements the step map needs; every one is unverified until a live pass records it.
``rehearse`` walks a scripted page sequence and proves the take-over and resume rules.

No module here opens a browser.
"""

from .errors import (
    E_BROWSER_NO_DRIVER,
    E_BROWSER_SCRIPT,
    E_BROWSER_SELECTOR,
    E_BROWSER_UNKNOWN,
    BrowserError,
)
from .pages import (
    RULES,
    TAKEOVER_STATES,
    PageSignal,
    PageState,
    Verdict,
    classify,
    render_verdict,
)
from .rehearse import (
    STEP_ACTIONS,
    Observation,
    RehearsalReport,
    RehearsalScript,
    StepRecord,
    refuse_live_drive,
    render_report,
    run_rehearsal,
)
from .selectors import (
    SELECTORS,
    Selector,
    ready_count,
    require_ready,
    selectors_for,
    unverified,
)

__all__ = [
    "E_BROWSER_NO_DRIVER",
    "E_BROWSER_SCRIPT",
    "E_BROWSER_SELECTOR",
    "E_BROWSER_UNKNOWN",
    "RULES",
    "SELECTORS",
    "STEP_ACTIONS",
    "TAKEOVER_STATES",
    "BrowserError",
    "Observation",
    "PageSignal",
    "PageState",
    "RehearsalReport",
    "RehearsalScript",
    "Selector",
    "StepRecord",
    "Verdict",
    "classify",
    "ready_count",
    "refuse_live_drive",
    "render_report",
    "render_verdict",
    "require_ready",
    "run_rehearsal",
    "selectors_for",
    "unverified",
]
