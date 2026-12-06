"""The visible browser layer (#6, #14).

``pages`` names a page state from a url, a title and visible text. ``captcha`` detects a challenge
fail-safe and owns the paused-step contract. ``selectors`` is the single checklist of elements the
step map needs. ``rehearse`` walks a scripted page sequence and proves the take-over and resume
rules. ``driver`` opens one headed window only when its ``launch`` is called; importing this package
never imports Playwright.
"""

from .captcha import (
    CAPTCHA_HELP_URL,
    CONTINUE_LABEL,
    CaptchaDetection,
    CaptchaObservation,
    CaptchaPause,
    CaptchaSource,
    ContainerSignal,
    FrameSignal,
    continue_after_captcha,
    detect_captcha,
    pause_for_captcha,
)
from .driver import (
    CONTINUE_TEXT,
    DEFAULT_TIMEOUT_MS,
    SIGNUP_URL,
    ControlFact,
    ControlState,
    Driver,
    PlaywrightDriver,
    StepResult,
    choose_control,
    render_step,
    run_email_step,
    selector_value,
    with_screenshot,
)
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
    "CAPTCHA_HELP_URL",
    "CONTINUE_LABEL",
    "E_BROWSER_NO_DRIVER",
    "E_BROWSER_SCRIPT",
    "E_BROWSER_SELECTOR",
    "E_BROWSER_UNKNOWN",
    "CONTINUE_TEXT",
    "DEFAULT_TIMEOUT_MS",
    "SIGNUP_URL",
    "RULES",
    "SELECTORS",
    "STEP_ACTIONS",
    "TAKEOVER_STATES",
    "BrowserError",
    "CaptchaDetection",
    "CaptchaObservation",
    "CaptchaPause",
    "CaptchaSource",
    "ContainerSignal",
    "ControlFact",
    "ControlState",
    "Driver",
    "FrameSignal",
    "Observation",
    "PlaywrightDriver",
    "PageSignal",
    "PageState",
    "RehearsalReport",
    "RehearsalScript",
    "Selector",
    "StepRecord",
    "StepResult",
    "Verdict",
    "choose_control",
    "classify",
    "continue_after_captcha",
    "detect_captcha",
    "pause_for_captcha",
    "ready_count",
    "render_report",
    "render_step",
    "render_verdict",
    "require_ready",
    "run_email_step",
    "run_rehearsal",
    "selector_value",
    "selectors_for",
    "unverified",
    "with_screenshot",
]
