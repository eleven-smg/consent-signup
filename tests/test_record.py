from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from consent_signup.browser import record
from consent_signup.browser.record import (
    ButtonFact,
    PageCapture,
    capture,
    fingerprint,
    render_record,
    run_recorder,
    strip_query,
    write_capture,
)
from consent_signup.clock import FakeClock

ENTRY_PAGE: dict[str, Any] = {
    "url": "https://x.com/i/flow/signup?token=secret-flow-token#fragment",
    "title": "X - The Everything App",
    "text": "Create your account\nName\nEmail\nDate of birth",
    "fields": [
        {
            "tag": "INPUT",
            "type": "text",
            "name": "name",
            "element_id": "react-aria-12",
            "autocomplete": "name",
            "data_testid": "signup-name",
            "aria_label": "Name",
            "placeholder": "Name",
            "label": "Name",
            "visible": True,
        }
    ],
    "buttons": [
        {
            "tag": "BUTTON",
            "text": "Continue",
            "role": "",
            "aria_label": "",
            "data_testid": "signup-continue",
            "visible": True,
            "disabled": False,
        }
    ],
}


class FakeReader:
    """A page reader that returns one snapshot per poll, then repeats the last one."""

    def __init__(self, *snapshots: dict[str, Any]) -> None:
        self._snapshots = list(snapshots)
        self.calls = 0

    def snapshot(self) -> dict[str, Any]:
        index = min(self.calls, len(self._snapshots) - 1)
        self.calls += 1
        return self._snapshots[index]


def test_a_capture_never_stores_a_value_or_a_query_string() -> None:
    page = capture(ENTRY_PAGE, taken_at="2026-12-07T10:00:00+0000")
    payload = json.dumps(page.to_dict())

    assert "secret-flow-token" not in payload
    assert "fragment" not in payload
    assert "value" not in payload
    assert page.url == "https://x.com/i/flow/signup"
    assert page.page == "signup-form"


def test_stable_attributes_are_proposed_before_a_label() -> None:
    page = capture(ENTRY_PAGE, taken_at="2026-12-07T10:00:00+0000")
    candidates = page.fields[0].candidates()

    assert candidates[0] == '[data-testid="signup-name"]'
    assert 'input[name="name"]' in candidates
    assert 'input[autocomplete="name"]' in candidates
    # A generated React id is never proposed, even though it is present on the element.
    assert not any("react-aria-12" in item for item in candidates)


def test_a_generated_id_is_recorded_but_never_proposed() -> None:
    raw = {
        "url": "https://x.com/i/flow/signup",
        "title": "X",
        "text": "Create your account",
        "fields": [
            {
                "tag": "INPUT",
                "type": "text",
                "name": "",
                "element_id": "r-4f9d2c1b8a7e6f5d",
                "autocomplete": "",
                "data_testid": "",
                "aria_label": "",
                "placeholder": "Name",
                "label": "",
                "visible": True,
            }
        ],
        "buttons": [],
    }
    page = capture(raw, taken_at="2026-12-07T10:00:00+0000")
    assert page.fields[0].element_id == "r-4f9d2c1b8a7e6f5d"
    assert page.fields[0].candidates() == ()


def test_a_blank_page_is_unknown_not_an_error() -> None:
    page = capture({"url": "", "title": "", "text": "", "fields": [], "buttons": []}, taken_at="t")
    assert page.page == "unknown"
    assert "blank" in page.reason


def test_a_snapshot_without_lists_is_refused() -> None:
    with pytest.raises(ValueError):
        capture({"url": "https://x.com"}, taken_at="t")


def test_the_recorder_saves_a_settled_page_once(tmp_path: Path) -> None:
    clock = FakeClock()
    reader = FakeReader(ENTRY_PAGE, ENTRY_PAGE, ENTRY_PAGE, ENTRY_PAGE, ENTRY_PAGE)

    result = run_recorder(
        reader,
        tmp_path,
        minutes=0.05,
        poll=1,
        settle=2,
        clock=clock,
    )

    assert result.count == 1
    assert len(list(tmp_path.iterdir())) == 1
    assert reader.calls >= 2


def test_the_recorder_writes_one_file_per_settled_page(tmp_path: Path) -> None:
    clock = FakeClock()
    first = dict(ENTRY_PAGE)
    second = json.loads(json.dumps(ENTRY_PAGE))
    second["url"] = "https://x.com/i/flow/signup/verify"
    second["text"] = "We sent you a code\nEnter the code"
    second["fields"] = [
        {
            "tag": "INPUT",
            "type": "text",
            "name": "verification_code",
            "element_id": "",
            "autocomplete": "one-time-code",
            "data_testid": "ocfEnterTextTextInput",
            "aria_label": "Verification code",
            "placeholder": "",
            "label": "Verification code",
            "visible": True,
        }
    ]
    reader = FakeReader(first, first, first, second, second, second)

    result = run_recorder(
        reader,
        tmp_path,
        minutes=0.2,
        poll=1,
        settle=2,
        clock=clock,
    )

    assert result.count == 2
    files = sorted(item.name for item in tmp_path.iterdir())
    assert files[0].startswith("capture-01-")
    assert files[1].startswith("capture-02-")
    written = json.loads((tmp_path / files[1]).read_text(encoding="utf-8"))
    assert written["page"] == "verify-code"
    assert written["candidates"]["field-0"][0] == '[data-testid="ocfEnterTextTextInput"]'
    assert written["url"] == "https://x.com/i/flow/signup/verify"


def test_a_page_that_never_settles_is_not_saved(tmp_path: Path) -> None:
    clock = FakeClock()
    a = dict(ENTRY_PAGE)
    b = json.loads(json.dumps(ENTRY_PAGE))
    b["fields"] = b["fields"] + [
        {
            "tag": "INPUT",
            "type": "password",
            "name": "password",
            "element_id": "",
            "autocomplete": "new-password",
            "data_testid": "",
            "aria_label": "Password",
            "placeholder": "",
            "label": "Password",
            "visible": True,
        }
    ]

    result = run_recorder(
        FakeReader(a, b, a, b, a, b),
        tmp_path,
        minutes=0.05,
        poll=1,
        settle=3,
        clock=clock,
    )

    assert result.count == 0
    assert not list(tmp_path.iterdir())


def test_a_bad_budget_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        run_recorder(FakeReader(ENTRY_PAGE), tmp_path, minutes=0)
    with pytest.raises(ValueError):
        run_recorder(FakeReader(ENTRY_PAGE), tmp_path, minutes=1, poll=0)
    with pytest.raises(ValueError):
        run_recorder(FakeReader(ENTRY_PAGE), tmp_path, minutes=1, settle=0)


def test_the_fingerprint_ignores_the_query_string() -> None:
    one = capture(ENTRY_PAGE, taken_at="t")
    two = capture({**ENTRY_PAGE, "url": "https://x.com/i/flow/signup?other=1"}, taken_at="t")
    assert one.fingerprint == two.fingerprint


def test_the_fingerprint_changes_with_the_structure() -> None:
    one = capture(ENTRY_PAGE, taken_at="t")
    two = capture(
        {**ENTRY_PAGE, "fields": ENTRY_PAGE["fields"] + ENTRY_PAGE["fields"]}, taken_at="t"
    )
    assert one.fingerprint != two.fingerprint


def test_strip_query_keeps_the_path() -> None:
    assert strip_query("https://x.com/a/b?c=1#d") == "https://x.com/a/b"
    assert strip_query("https://x.com/a/b") == "https://x.com/a/b"


def test_a_button_candidate_prefers_its_testid() -> None:
    button = ButtonFact(
        tag="button",
        text="Continue",
        role="",
        aria_label="Continue",
        testid="signup-continue",
        visible=True,
        disabled=False,
    )
    assert button.candidates()[0] == '[data-testid="signup-continue"]'
    assert "text=Continue" in button.candidates()


def test_the_report_names_the_capture_and_the_best_candidate(tmp_path: Path) -> None:
    page = capture(ENTRY_PAGE, taken_at="2026-12-07T10:00:00+0000")
    path = write_capture(tmp_path, page, 1)
    assert path.exists()

    result = record.RecordResult(captures=[page], paths=[path], polls=3)
    text = render_record(result, tmp_path)

    assert "captured 1 page(s)" in text
    assert "signup-form" in text
    assert '[data-testid="signup-name"]' in text
    assert "button Continue" in text


def test_an_empty_report_says_what_to_do(tmp_path: Path) -> None:
    text = render_record(record.RecordResult(), tmp_path)
    assert "no page settled" in text


def test_a_capture_round_trips_through_json(tmp_path: Path) -> None:
    page = capture(ENTRY_PAGE, taken_at="2026-12-07T10:00:00+0000")
    path = write_capture(tmp_path, page, 1)
    payload = json.loads(path.read_text(encoding="utf-8"))

    rebuilt = PageCapture(
        url=payload["url"],
        title=payload["title"],
        page=payload["page"],
        reason=payload["reason"],
        fields=page.fields,
        buttons=page.buttons,
        fingerprint=payload["fingerprint"],
        taken_at=payload["taken_at"],
    )
    assert rebuilt.fingerprint == fingerprint(page.url, page.fields, page.buttons)
