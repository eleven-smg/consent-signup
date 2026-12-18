"""Unattended headed mode (#43): the refusal and the pause matrix. No display is touched."""

from __future__ import annotations

from pathlib import Path

import pytest

from consent_signup.browser import cli as browser_cli
from consent_signup.browser.captcha import (
    CaptchaDetection,
    CaptchaObservation,
    CaptchaSource,
    ContainerSignal,
    FrameSignal,
)
from consent_signup.browser.driver import PlaywrightDriver
from consent_signup.browser.errors import E_HEADLESS, BrowserError
from consent_signup.browser.pages import PageSignal, PageState, Verdict, classify
from consent_signup.captcha_policy import CaptchaMode
from consent_signup.failures import lookup
from consent_signup.unattended import (
    HARD_PAUSE_STATES,
    PauseDecision,
    UnattendedError,
    pause_decision,
    refuse_headless,
)

CLEAR = Verdict(state=PageState.SIGNUP_FORM, reason="the form is on screen")


def verdict(state: PageState) -> Verdict:
    return Verdict(state=state, reason=f"the page is {state.value}")


# --------------------------------------------------------------------------- the refusal


def test_headless_is_refused_with_its_own_code() -> None:
    with pytest.raises(UnattendedError) as caught:
        refuse_headless(True)

    assert caught.value.code == E_HEADLESS
    assert "visible" in str(caught.value)
    assert "minimise" in str(caught.value)


def test_not_asking_for_headless_is_not_a_refusal() -> None:
    refuse_headless(False)
    refuse_headless()


def test_the_driver_refuses_headless_before_playwright_is_imported(tmp_path: Path) -> None:
    with pytest.raises(BrowserError) as caught:
        PlaywrightDriver.launch(profile_dir=tmp_path / "profile", headless=True)

    assert caught.value.code == E_HEADLESS
    # The refusal comes before any window, so the directory is not even created.
    assert not (tmp_path / "profile").exists()


def test_the_cli_refuses_drive_headless(capsys: pytest.CaptureFixture[str]) -> None:
    code = browser_cli.main(["drive", "--headless"])

    assert code == browser_cli.EXIT_USAGE
    assert E_HEADLESS in capsys.readouterr().out


def test_the_cli_refuses_record_headless(capsys: pytest.CaptureFixture[str]) -> None:
    code = browser_cli.main(["record", "--headless", "--minutes", "0"])

    assert code == browser_cli.EXIT_USAGE
    assert E_HEADLESS in capsys.readouterr().out


def test_the_refusal_is_in_the_taxonomy() -> None:
    failure = lookup(E_HEADLESS)
    assert failure.code == E_HEADLESS
    assert "headless" in failure.meaning


# --------------------------------------------------------------------------- the pause matrix


@pytest.mark.parametrize(
    "state",
    [PageState.CHALLENGE, PageState.CHECKPOINT, PageState.RATE_LIMITED, PageState.UNKNOWN],
)
def test_every_hard_pause_state_stops_the_run(state: PageState) -> None:
    decision = pause_decision(verdict=verdict(state))

    assert decision.pause
    assert decision.reasons


@pytest.mark.parametrize(
    "state",
    [PageState.LOGGED_OUT, PageState.LOGIN_FORM, PageState.SIGNUP_FORM, PageState.VERIFY_CODE],
)
def test_a_normal_step_does_not_pause(state: PageState) -> None:
    decision = pause_decision(verdict=verdict(state))

    assert not decision.pause
    assert decision.reasons == ()


def test_the_unknown_page_reason_is_named() -> None:
    decision = pause_decision(verdict=verdict(PageState.UNKNOWN))

    assert decision.reasons == ("unknown-page",)


def test_a_challenge_pauses_when_the_captcha_mode_is_manual() -> None:
    detection = CaptchaDetection(
        present=True,
        source=CaptchaSource.FRAME,
        reason="a frame from a challenge host is visible",
    )

    decision = pause_decision(verdict=CLEAR, captcha=detection, captcha_mode=CaptchaMode.MANUAL)

    assert decision.reasons == ("captcha",)


def test_a_challenge_does_not_pause_when_auto_is_switched_on() -> None:
    detection = CaptchaDetection(
        present=True,
        source=CaptchaSource.FRAME,
        reason="a frame from a challenge host is visible",
    )

    decision = pause_decision(verdict=CLEAR, captcha=detection, captcha_mode=CaptchaMode.AUTO)

    assert not decision.pause


def test_a_raw_observation_is_detected_rather_than_trusted() -> None:
    observation = CaptchaObservation(
        page=PageSignal(url="https://x.com/i/jf/onboarding/web", title="Sign up"),
        frames=(FrameSignal(role="iframe", name="verify you are human"),),
    )

    decision = pause_decision(verdict=CLEAR, captcha=observation)

    assert decision.reasons == ("captcha",)


def test_a_container_signal_is_enough_to_pause() -> None:
    observation = CaptchaObservation(
        page=PageSignal(title="Sign up"),
        containers=(ContainerSignal(role="div", name="captcha challenge"),),
    )

    assert pause_decision(verdict=CLEAR, captcha=observation).reasons == ("captcha",)


def test_nothing_observed_is_not_claimed_as_a_challenge() -> None:
    decision = pause_decision(verdict=CLEAR, captcha=None)

    assert not decision.pause


def test_a_pending_consent_always_pauses() -> None:
    decision = pause_decision(verdict=CLEAR, consent_pending=True)

    assert decision.reasons == ("consent",)


def test_a_failure_that_needs_a_choice_pauses() -> None:
    decision = pause_decision(verdict=CLEAR, needs_decision=True)

    assert decision.reasons == ("decision",)


def test_every_reason_is_reported_not_just_the_first() -> None:
    detection = CaptchaDetection(
        present=True, source=CaptchaSource.PAGE, reason="the page says verify you are human"
    )

    decision = pause_decision(
        verdict=verdict(PageState.UNKNOWN),
        captcha=detection,
        consent_pending=True,
        needs_decision=True,
    )

    assert decision.reasons == ("captcha", "unknown-page", "consent", "decision")


def test_a_challenge_is_not_reported_twice() -> None:
    detection = CaptchaDetection(
        present=True, source=CaptchaSource.PAGE, reason="the page says verify you are human"
    )

    decision = pause_decision(verdict=verdict(PageState.CHALLENGE), captcha=detection)

    assert decision.reasons == ("captcha",)


def test_the_two_renderings_are_readable() -> None:
    assert PauseDecision().render() == "continue  nothing needs a human"
    assert pause_decision(verdict=verdict(PageState.CHECKPOINT)).render() == "pause     checkpoint"


def test_the_hard_pause_set_includes_unknown_on_purpose() -> None:
    assert PageState.UNKNOWN in HARD_PAUSE_STATES
    assert PageState.SUSPENDED in HARD_PAUSE_STATES
    assert HARD_PAUSE_STATES.isdisjoint({PageState.SIGNUP_FORM, PageState.LOGIN_FORM})


def test_a_face_liveness_challenge_pauses_an_unattended_run() -> None:
    verdict = classify(
        PageSignal(
            url="https://x.com/i/jf/onboarding/web?mode=signup#/s/face_liveness/r-uguy4",
            text="Confirm you're a human. Confirm with Face.",
        )
    )

    assert verdict.state is PageState.CHALLENGE
    decision = pause_decision(verdict=verdict)

    assert decision.pause is True
    assert decision.reasons == ("challenge",)


def test_a_suspended_account_pauses_an_unattended_run() -> None:
    decision = pause_decision(verdict=verdict(PageState.SUSPENDED))

    assert decision.pause is True
    assert decision.reasons == ("suspended",)
    assert decision.render() == "pause     suspended"


def test_an_address_refusal_pauses_an_unattended_run() -> None:
    assert PageState.ADDRESS_REFUSED in HARD_PAUSE_STATES

    decision = pause_decision(verdict=verdict(PageState.ADDRESS_REFUSED))

    assert decision.pause is True
    assert decision.reasons == ("address-refused",)
    assert decision.render() == "pause     address-refused"


# --------------------------------------------------------------------------- no virtual display


def test_no_virtual_display_or_off_screen_flag_exists_in_the_tree() -> None:
    """#43: a hidden window is the thing this project refuses, so no helper may smuggle one in."""
    root = Path(__file__).resolve().parents[1] / "src"
    forbidden = ("Xvfb", "xvfb", "xvfb-run", "--window-position", "window-position=-10000")
    offenders: list[str] = []
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix not in {".py", ".js", ".json", ".ts", ".txt"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        offenders.extend(f"{path.name}: {token}" for token in forbidden if token in text)
    assert offenders == []


def test_classify_does_not_call_an_unknown_page_clear() -> None:
    """The pause matrix would be meaningless if an unnameable page resolved to a normal state."""
    verdict_ = classify(PageSignal(url="https://example.test/frobnicate", title="Frobnicate"))

    assert verdict_.state is PageState.UNKNOWN
    assert pause_decision(verdict=verdict_).pause
