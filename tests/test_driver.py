"""Tests for the visible driver (#6). No window is opened and no network is used."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pytest

from consent_signup.browser.captcha import CaptchaObservation, ContainerSignal, FrameSignal
from consent_signup.browser.driver import (
    CONTINUE_TEXT,
    SIGNUP_URL,
    ControlFact,
    ControlState,
    PlaywrightDriver,
    StepResult,
    choose_control,
    render_step,
    run_email_step,
    selector_value,
    with_screenshot,
)
from consent_signup.browser.errors import E_BROWSER_SELECTOR, BrowserError
from consent_signup.browser.fields import FieldMoved
from consent_signup.browser.pages import PageSignal
from consent_signup.consent import ActionKind, ConsentError, ConsentGate
from consent_signup.state import Run

REPO = Path(__file__).resolve().parents[1]


class FakeDriver:
    """The five page operations, scripted. It records every call that could touch the page."""

    def __init__(
        self,
        *,
        before: PageSignal,
        after: PageSignal | None = None,
        field: bool = True,
        control: ControlState = ControlState.ENABLED,
        frames: tuple[FrameSignal, ...] = (),
        containers: tuple[ContainerSignal, ...] = (),
    ) -> None:
        self.signals = [before] + ([after] if after is not None else [])
        self.field = field
        self.control_state = control
        self.frames = frames
        self.containers = containers
        self.opened: list[str] = []
        self.filled: list[tuple[str, str]] = []
        self.waited: str = ""
        self.control_text: str = ""
        self.clicked: list[str] = []
        self.shots: list[Path] = []
        self.closed = False

    def open(self, url: str) -> None:
        self.opened.append(url)

    def signal(self) -> PageSignal:
        if len(self.signals) > 1:
            return self.signals.pop(0)
        return self.signals[0]

    def captcha_observation(self, *, timed_out: bool = False) -> CaptchaObservation:
        return CaptchaObservation(
            page=self.signal(),
            frames=self.frames,
            containers=self.containers,
            timed_out=timed_out,
        )

    def wait_for(self, selector: str, *, timeout_ms: int = 15000) -> bool:
        self.waited = selector
        return self.field

    def fill(self, selector: str, value: str) -> None:
        self.filled.append((selector, value))

    def control(self, text: str, *, timeout_ms: int = 15000) -> ControlState:
        self.control_text = text
        return self.control_state

    def click(self, text: str) -> None:
        self.clicked.append(text)

    def settle(self, previous: PageSignal, *, timeout_ms: int = 15000) -> PageSignal:
        return self.signal()

    def screenshot(self, path: Path) -> None:
        self.shots.append(path)

    def close(self) -> None:
        self.closed = True


def entry(text: str = "Sign in. Create account.") -> PageSignal:
    return PageSignal(url=SIGNUP_URL, title="X", text=text)


# ---------------------------------------------------------------- the decision


def test_no_visible_match_is_absent() -> None:
    facts = [ControlFact(visible=False, in_button=True)]

    assert choose_control(facts, text=CONTINUE_TEXT) is ControlState.ABSENT
    assert choose_control([], text=CONTINUE_TEXT) is ControlState.ABSENT


def test_a_visible_match_outside_a_button_is_disabled() -> None:
    facts = [ControlFact(visible=True, in_button=False)]

    assert choose_control(facts, text=CONTINUE_TEXT) is ControlState.DISABLED


def test_a_visible_match_inside_a_button_is_enabled() -> None:
    facts = [ControlFact(visible=False, in_button=False), ControlFact(visible=True, in_button=True)]

    assert choose_control(facts, text=CONTINUE_TEXT) is ControlState.ENABLED


def test_two_visible_matches_are_refused() -> None:
    facts = [ControlFact(visible=True, in_button=True), ControlFact(visible=True, in_button=True)]

    with pytest.raises(FieldMoved, match="2 visible controls"):
        choose_control(facts, text=CONTINUE_TEXT)


# ---------------------------------------------------------------- the registry


def test_the_selector_values_come_from_the_registry() -> None:
    assert selector_value("email_input") == 'input[name="username_or_email"]'
    assert selector_value("email_continue") == CONTINUE_TEXT


def test_an_unverified_selector_is_refused() -> None:
    with pytest.raises(BrowserError) as exc:
        selector_value("signup_name")

    assert exc.value.code == E_BROWSER_SELECTOR
    assert "not verified" in str(exc.value)


def test_an_unknown_selector_is_refused() -> None:
    with pytest.raises(BrowserError):
        selector_value("nope")


# ---------------------------------------------------------------- the email step


def test_a_challenge_is_a_waiting_result_not_an_exception() -> None:
    driver = FakeDriver(before=PageSignal(text="Verify you are human"))

    result = run_email_step(driver, address="person@example.test")

    assert result.page == "challenge"
    assert result.filled is False
    assert result.control == ControlState.ABSENT.value
    assert "operator has the page" in result.note
    assert driver.filled == []


def test_a_missing_field_fails_safe_as_a_timeout_challenge() -> None:
    driver = FakeDriver(before=entry(), field=False)

    result = run_email_step(driver, address="person@example.test")

    assert result.page == "challenge"
    assert result.control == ControlState.ABSENT.value
    assert "confirm by eye" in result.reason
    assert driver.filled == []


def test_the_timeout_is_asserted_without_sleeping() -> None:
    """#12: a bounded-wait test must not actually wait, or the suite would be minutes long.

    The driver asks for the default 15-second wait; the fake answers at once, so the timeout
    decision is exercised in milliseconds.
    """
    driver = FakeDriver(before=entry(), field=False)
    started = time.monotonic()

    result = run_email_step(driver, address="person@example.test", timeout_ms=15_000)

    elapsed = time.monotonic() - started
    assert result.page == "challenge"
    assert driver.waited, "the bounded wait was never asked for"
    assert elapsed < 5, f"the timeout test really waited {elapsed:.1f}s"


def test_a_disabled_control_is_a_waiting_result() -> None:
    driver = FakeDriver(before=entry(), control=ControlState.DISABLED)

    result = run_email_step(driver, address="person@example.test")

    assert result.filled is True
    assert result.control == ControlState.DISABLED.value
    assert result.submitted is False
    assert "disabled" in result.note
    assert driver.clicked == []


def test_a_preview_fills_and_never_clicks() -> None:
    driver = FakeDriver(before=entry())

    result = run_email_step(driver, address="person@example.test")

    assert driver.opened == [SIGNUP_URL]
    assert driver.filled == [('input[name="username_or_email"]', "person@example.test")]
    assert driver.control_text == CONTINUE_TEXT
    assert driver.clicked == []
    assert result.ready is True
    assert result.submitted is False
    assert "submit withheld" in result.note


def test_an_empty_preview_still_reaches_the_enabled_control() -> None:
    driver = FakeDriver(before=entry())

    result = run_email_step(driver)

    assert driver.filled == []
    assert result.filled is False
    assert result.control == ControlState.ENABLED.value


def test_a_submit_without_a_gate_is_a_programming_error() -> None:
    driver = FakeDriver(before=entry())

    with pytest.raises(ValueError, match="consent gate"):
        run_email_step(driver, address="person@example.test", submit=True)

    assert driver.clicked == []


def test_a_submit_without_an_address_is_refused() -> None:
    driver = FakeDriver(before=entry())

    with pytest.raises(ValueError, match="needs an address"):
        run_email_step(driver, submit=True)


def test_a_granted_submit_clicks_once_and_re_reads_the_page() -> None:
    driver = FakeDriver(
        before=entry(), after=PageSignal(url="https://x.com/verify", text="Enter the code")
    )
    run = Run()
    run.start()
    gate = ConsentGate()
    action = gate.ask(run=run, step="email", kind=ActionKind.SUBMIT)

    result = run_email_step(
        driver,
        address="person@example.test",
        submit=True,
        run=run,
        gate=gate,
        action=action,
    )

    assert driver.clicked == [CONTINUE_TEXT]
    assert result.submitted is True
    assert result.page == "verify-code"
    assert len(gate.history) == 1 and gate.history[0].granted is True


def test_an_address_refusal_on_open_stops_before_filling() -> None:
    driver = FakeDriver(
        before=PageSignal(
            text="Sorry, something is not right. Please try using a different method to sign up."
        )
    )

    result = run_email_step(driver, address="person@example.test")

    assert result.page == "address-refused"
    assert result.ready is False
    assert result.filled is False
    assert result.control == ControlState.ABSENT.value
    assert driver.filled == []
    assert driver.clicked == []
    assert "stops the run" in result.note


def test_a_suspended_account_on_open_stops_before_filling() -> None:
    driver = FakeDriver(before=PageSignal(text="Your account is suspended"))

    result = run_email_step(driver, address="person@example.test")

    assert result.page == "suspended"
    assert result.ready is False
    assert driver.filled == []
    assert driver.clicked == []


def test_a_refusal_after_submit_is_not_ready_and_says_the_run_stopped() -> None:
    driver = FakeDriver(
        before=entry(),
        after=PageSignal(
            text=(
                "Continue Sorry, something is not right. "
                "Please try using a different method to sign up."
            )
        ),
    )
    run = Run()
    run.start()
    gate = ConsentGate()
    action = gate.ask(run=run, step="email", kind=ActionKind.SUBMIT)

    result = run_email_step(
        driver,
        address="person@example.test",
        submit=True,
        run=run,
        gate=gate,
        action=action,
    )

    assert result.submitted is True
    assert result.page == "address-refused"
    assert result.ready is False
    assert "stopped the signup" in result.note


def test_a_challenge_after_submit_is_not_ready() -> None:
    driver = FakeDriver(
        before=entry(),
        after=PageSignal(
            url="https://x.com/i/jf/onboarding/web?mode=signup#/s/face_liveness/r-abc",
            text="Confirm you're a human. Confirm with Face.",
        ),
    )
    run = Run()
    run.start()
    gate = ConsentGate()
    action = gate.ask(run=run, step="email", kind=ActionKind.SUBMIT)

    result = run_email_step(
        driver,
        address="person@example.test",
        submit=True,
        run=run,
        gate=gate,
        action=action,
    )

    assert result.page == "challenge"
    assert result.ready is False
    assert "operator has the page" in result.note


def test_a_verify_code_after_submit_is_ready() -> None:
    driver = FakeDriver(
        before=entry(),
        after=PageSignal(url="https://x.com/verify", text="We sent a security code to your email"),
    )
    run = Run()
    run.start()
    gate = ConsentGate()
    action = gate.ask(run=run, step="email", kind=ActionKind.SUBMIT)

    result = run_email_step(
        driver,
        address="person@example.test",
        submit=True,
        run=run,
        gate=gate,
        action=action,
    )

    assert result.page == "verify-code"
    assert result.ready is True


class _ScriptedSignals(PlaywrightDriver):
    """PlaywrightDriver with only ``signal`` swapped for a script; no browser is opened."""

    def __init__(self, signals: list[PageSignal]) -> None:
        self.scripted = list(signals)

    def signal(self) -> PageSignal:
        if len(self.scripted) > 1:
            return self.scripted.pop(0)
        return self.scripted[0]


def test_settle_waits_for_the_page_to_leave_the_state_before_the_click() -> None:
    entry_signal = PageSignal(
        url=SIGNUP_URL, text="Create your account. Phone, email, or username."
    )
    refusal = PageSignal(url=SIGNUP_URL, text="Sorry, something is not right.")
    driver = _ScriptedSignals([entry_signal, entry_signal, refusal])

    signal = driver.settle(entry_signal, timeout_ms=1000)

    assert "something is not right" in signal.text


def test_settle_is_bounded_and_returns_the_last_page_when_nothing_changes() -> None:
    entry_signal = PageSignal(
        url=SIGNUP_URL, text="Create your account. Phone, email, or username."
    )
    driver = _ScriptedSignals([entry_signal])

    started = time.monotonic()
    signal = driver.settle(entry_signal, timeout_ms=50)

    assert signal == entry_signal
    assert time.monotonic() - started < 1


def test_a_stale_action_never_clicks() -> None:
    now = [0.0]
    driver = FakeDriver(before=entry())
    run = Run()
    run.start()
    gate = ConsentGate(ttl=10, clock=lambda: now[0])
    action = gate.ask(run=run, step="email", kind=ActionKind.SUBMIT)
    now[0] = 11.0

    with pytest.raises(ConsentError) as exc:
        run_email_step(
            driver,
            address="person@example.test",
            submit=True,
            run=run,
            gate=gate,
            action=action,
        )

    assert exc.value.outcome.code == "E-CONSENT-STALE"
    assert driver.clicked == []


def test_the_driver_module_does_not_import_playwright() -> None:
    """The base package stays dependency-free; Playwright loads only in ``launch``."""
    code = (
        "import sys; import consent_signup.browser.driver; "
        "assert 'playwright' not in sys.modules, 'playwright imported at module load'"
    )

    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr


# ---------------------------------------------------------------- the report


def test_render_step_names_every_fact() -> None:
    result = StepResult(
        step="email",
        page="logged-out",
        reason="a public landing page is on screen",
        filled=True,
        control=ControlState.ENABLED.value,
        submitted=False,
        note="submit withheld",
    )

    rendered = render_step(result)

    assert "step email" in rendered
    assert "control: enabled" in rendered
    assert "submitted: no" in rendered
    assert "submit withheld" in rendered


def test_a_screenshot_is_attached_without_mutating_the_result() -> None:
    result = StepResult("email", "logged-out", "reason", True, "enabled", False, "note")

    updated = with_screenshot(result, "shot.png")

    assert updated.screenshot == "shot.png"
    assert result.screenshot == ""
    assert updated.ready is True


def test_the_default_run_id_is_a_safe_directory_name() -> None:
    from consent_signup.browser.cli import _default_run_id
    from consent_signup.session import RUN_ID

    run_id = _default_run_id()

    assert RUN_ID.match(run_id)
    assert ".." not in run_id


def test_the_repo_still_has_no_top_level_playwright_import() -> None:
    for path in (REPO / "src").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            if line.startswith(("import playwright", "from playwright")):
                raise AssertionError(f"{path} imports playwright at module level")
