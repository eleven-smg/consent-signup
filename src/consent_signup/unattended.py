"""Unattended headed mode: what it refuses, and what makes it stop (#43).

Headless is the one thing this project will not do. If the browser is invisible, the operator cannot
consent to what is happening, so the window is always real and always visible. "Start it and walk
away" is still allowed - the window may be minimised after consent - but every point that needs a
human is a hard pause, never a guess.

This module owns the two parts that need no display:

* :func:`refuse_headless` - the refusal. ``--headless`` is a usage error with :data:`E_HEADLESS`,
  and an environment variable cannot turn it on. No environment variable at all is read, which is
  the only version of "cannot be turned on" that is true.
* :func:`pause_decision` - the pause matrix. A challenge, a checkpoint, a rate limit, an unknown
  page, a pending consent action or a failure that needs a choice all stop the run; nothing else
  does. The answer is a list of reasons, not a boolean, so the operator is told which one fired.

The live view (one downscaled screenshot per second with the fields covered) and the
minimise/restore buttons belong to the window itself, which is #6; they are not built here.
"""

from __future__ import annotations

from dataclasses import dataclass

from .browser.captcha import CaptchaDetection, CaptchaObservation, detect_captcha
from .browser.errors import E_HEADLESS
from .browser.pages import STOP_STATES, TAKEOVER_STATES, PageState, Verdict
from .captcha_policy import CaptchaMode
from .failures import lookup

#: :data:`E_HEADLESS` is re-exported from :mod:`browser.errors` so the two layers cannot disagree
#: about the code.


class UnattendedError(RuntimeError):
    """A refusal with a stable code, like the other layers."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = lookup(code).code

    def __str__(self) -> str:
        return f"{self.code}: {super().__str__()}"


def refuse_headless(requested: bool = False) -> None:
    """Refuse a headless request, whatever asked for it.

    There is no environment variable to read and no argument that overrides this. The refusal names
    the reason and the issue, because "unrecognized arguments" would send the operator looking for a
    typo instead of an answer.
    """
    if not requested:
        return
    raise UnattendedError(
        "this tool never runs headless: the window must stay visible so you can see and stop what "
        "is happening. Start it headed and minimise the window instead (see #43)",
        code=E_HEADLESS,
    )


#: The page states that always stop an unattended run. ``unknown`` is included on purpose: a page
#: the tool cannot name is a page it must not act on.
HARD_PAUSE_STATES: frozenset[PageState] = TAKEOVER_STATES | STOP_STATES | {PageState.UNKNOWN}


@dataclass(frozen=True)
class PauseDecision:
    """Whether an unattended run stops here, and every reason that says so."""

    reasons: tuple[str, ...] = ()

    @property
    def pause(self) -> bool:
        return bool(self.reasons)

    def render(self) -> str:
        if not self.reasons:
            return "continue  nothing needs a human"
        return "pause     " + ", ".join(self.reasons)


def pause_decision(
    *,
    verdict: Verdict,
    captcha: CaptchaDetection | CaptchaObservation | None = None,
    captcha_mode: CaptchaMode = CaptchaMode.MANUAL,
    consent_pending: bool = False,
    needs_decision: bool = False,
) -> PauseDecision:
    """Decide whether an unattended run must stop at this page.

    ``captcha`` may be a detection or a raw observation; an observation is detected here so callers
    cannot accidentally pass "no challenge found" as "no challenge present".
    """
    present = _challenge_present(captcha)
    reasons: list[str] = []

    if present and captcha_mode is not CaptchaMode.AUTO:
        reasons.append("captcha")
    if verdict.state is PageState.UNKNOWN:
        reasons.append("unknown-page")
    elif verdict.stops or (verdict.state in TAKEOVER_STATES and "captcha" not in reasons):
        reasons.append(verdict.state.value)
    if consent_pending:
        reasons.append("consent")
    if needs_decision:
        reasons.append("decision")
    return PauseDecision(reasons=tuple(reasons))


def _challenge_present(captcha: CaptchaDetection | CaptchaObservation | None) -> bool:
    """Whether a challenge is present, detecting a raw observation rather than trusting it.

    ``None`` means nobody looked: that is not a clear page, but it is not a challenge either, and
    the verdict's own state still decides. A caller with an observation must pass it.
    """
    if captcha is None:
        return False
    if isinstance(captcha, CaptchaDetection):
        return captcha.present
    return detect_captcha(captcha).present


__all__ = [
    "E_HEADLESS",
    "HARD_PAUSE_STATES",
    "PauseDecision",
    "UnattendedError",
    "pause_decision",
    "refuse_headless",
]
