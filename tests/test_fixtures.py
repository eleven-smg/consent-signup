"""The fixture harness (#12): a step runs end to end with no browser, and a live test needs a gate.

The step tests here use :class:`tests.fakes.PageDriver` over :class:`tests.fakes.FakePage`, which
is the same interface ``PlaywrightDriver`` implements. Nothing opens a window, nothing resolves a
host, and the only file that is read is a fixture under ``tests/fixtures``.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from consent_signup.browser.driver import (
    CONTINUE_TEXT,
    SIGNUP_URL,
    ControlState,
    render_step,
    run_email_step,
)
from consent_signup.browser.pages import PageSignal, classify
from consent_signup.consent import ActionKind, ConsentGate
from consent_signup.state import Run
from fakes import ENTRY_TEXT, FakePage, PageDriver, live_ready

FIXTURES = Path(__file__).resolve().parent / "fixtures"

#: The hard ceiling from #12. A fixture bigger than this was not trimmed.
MAX_FIXTURE_BYTES = 200 * 1024

#: Shapes that must never appear in a fixture: a session, a credential or an address.
FORBIDDEN = ("token", "csrf", "set-cookie", "authorization", "bearer", "sessionid")


def test_the_email_step_runs_end_to_end_with_no_browser() -> None:
    page = FakePage(text=ENTRY_TEXT)
    result = run_email_step(PageDriver(page), address="preview@example.invalid")

    assert result.ready
    assert result.page == "signup-form"
    assert result.submitted is False
    assert page.typed == [('input[name="username_or_email"]', "preview@example.invalid")]
    assert page.waited == ['input[name="username_or_email"]']
    assert page.clicks == [], "the step must not click without consent"


def test_a_submit_with_consent_clicks_once_and_re_reads_the_page() -> None:
    page = FakePage(text=ENTRY_TEXT, after_click="Check your email to continue")
    driver = PageDriver(page)
    run = Run()
    run.start()
    gate = ConsentGate()
    action = gate.ask(run=run, step="email", kind=ActionKind.SUBMIT)

    result = run_email_step(
        driver,
        address="preview@example.invalid",
        submit=True,
        run=run,
        gate=gate,
        action=action,
    )

    assert result.submitted is True
    assert page.clicks == [CONTINUE_TEXT]
    assert result.page == "verify-code"


def test_a_missing_field_fails_safe_instead_of_raising() -> None:
    page = FakePage(field_present=False)

    result = run_email_step(PageDriver(page), address="preview@example.invalid")

    assert result.ready is False
    assert result.page == "challenge"
    assert result.control == ControlState.ABSENT.value
    assert "confirm by eye" in result.reason


def test_the_rendered_line_names_the_step_and_the_page() -> None:
    result = run_email_step(PageDriver(FakePage()), address="preview@example.invalid")

    text = render_step(result)

    assert "step email" in text
    assert "signup-form" in text


def test_a_challenge_stops_the_step_before_the_field_is_touched() -> None:
    page = FakePage(text="Verify you are a human. Please solve the puzzle.")

    result = run_email_step(PageDriver(page), address="preview@example.invalid")

    assert result.ready is False
    assert page.typed == []
    assert page.clicks == []


def test_the_entry_fixture_describes_the_field_without_a_value() -> None:
    payload = json.loads((FIXTURES / "signup-x-entry.json").read_text(encoding="utf-8"))

    assert payload["url"].startswith("https://x.com/"), "a fixture keeps the public URL only"
    assert payload["fields"][0]["name"] == "username_or_email"
    for field in payload["fields"]:
        assert "value" not in field, "a fixture never carries a typed value"


def test_the_real_entry_text_names_the_signup_form() -> None:
    verdict = classify(PageSignal(url=SIGNUP_URL, title="X", text=ENTRY_TEXT))

    assert verdict.state.value == "signup-form"


def test_every_fixture_is_small_and_carries_no_session_data() -> None:
    files = sorted(FIXTURES.glob("*.json"))
    assert files, "the fixture tree must not be empty"

    for path in files:
        assert path.stat().st_size < MAX_FIXTURE_BYTES, f"{path.name} is over 200 KB"
        text = path.read_text(encoding="utf-8").lower()
        for shape in FORBIDDEN:
            assert shape not in text, f"{path.name} contains {shape!r}"


def test_a_fixture_has_a_note_saying_where_it_came_from() -> None:
    for path in sorted(FIXTURES.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert str(payload.get("note", "")).strip(), f"{path.name} needs a note"


@pytest.mark.live
def test_the_live_page_is_reachable_only_behind_the_gate() -> None:
    """Reaches a real page. Skipped unless both gate variables are set.

    It opens one headed window, waits for the address field (X shows a spinner on a cold
    profile), reads the page, closes it and removes the profile it created. It never types and
    never clicks.
    """
    if not live_ready():  # pragma: no cover - the conftest skip normally wins
        pytest.skip("live test: set CONSENT_LIVE_URL and CONSENT_LIVE_ACK=i-am-watching")

    import shutil

    from consent_signup.browser.driver import PlaywrightDriver, selector_value

    url = os.environ["CONSENT_LIVE_URL"]
    profile = Path(os.environ.get("CONSENT_LIVE_PROFILE", ".runs/live-check"))
    driver = PlaywrightDriver.launch(profile_dir=profile, headless=False, timeout_ms=30000)
    try:
        driver.open(url)
        driver.wait_for(selector_value("email_input"), timeout_ms=30000)
        verdict = classify(driver.signal())
    finally:
        driver.close()
        shutil.rmtree(profile, ignore_errors=True)

    assert verdict.state.value != "unknown", f"no marker matched at {url}"


def test_the_default_url_is_the_public_entry_page() -> None:
    assert SIGNUP_URL.startswith("https://x.com/")
    assert SIGNUP_URL == "https://x.com/i/flow/signup"
