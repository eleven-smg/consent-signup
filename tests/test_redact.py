"""Tests for redaction (``SPEC.md`` section 6).

Every case here is a value that appeared in one of the eleven audited repositories.
"""

from __future__ import annotations

import logging

import pytest

from consent_signup.redact import MASK, RedactingFilter, redact, redact_mapping


@pytest.mark.parametrize(
    "text",
    [
        "sending OTP 483920 to the operator",
        "code: 019283",
        "your verification code is 774411, do not share it",
    ],
)
def test_otp_is_removed(text: str) -> None:
    out = redact(text)
    assert MASK in out
    assert not any(run.isdigit() and len(run) >= 6 for run in out.replace(MASK, " ").split())


def test_email_is_removed() -> None:
    out = redact("account owner: devine@example.com")
    assert "devine@example.com" not in out
    assert MASK in out


def test_authorization_header_is_removed() -> None:
    out = redact("Authorization: Bearer AAAAAAAAAAAAAAAAAAAAAAj4AQAAAAAAPraK64zCZ9CSzdLesbE7LB")
    assert "AAAA" not in out
    assert "Bearer" in out


def test_auth_token_cookie_is_removed() -> None:
    out = redact("cookie: auth_token=8f3ac1d29b7e4f0a; ct0=deadbeefcafe1234")
    assert "8f3ac1d29b7e4f0a" not in out
    assert "deadbeefcafe1234" not in out


@pytest.mark.parametrize(
    "text",
    [
        "api_key = sk-live-EXAMPLE-ONLY-NOT-A-KEY",
        "SMS_ACTIVATION_API_KEY=EXAMPLE-ONLY-NOT-A-KEY",
        "ghp_EXAMPLEONLYNOTAREALTOKEN0000000000",
        "client_secret: EXAMPLE-ONLY-NOT-A-KEY",
    ],
)
def test_keys_and_secrets_are_removed(text: str) -> None:
    out = redact(text)
    assert MASK in out
    assert "EXAMPLE" not in out
    assert "NOT-A-KEY" not in out


def test_redaction_is_idempotent() -> None:
    once = redact("password=hunter2 for devine@example.com")
    twice = redact(once)
    assert once == twice


def test_plain_text_survives() -> None:
    text = "step verify: waiting for the operator to paste the code"
    assert redact(text) == text


def test_filter_scrubs_arguments() -> None:
    record = logging.LogRecord(
        name="consent_signup",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="otp %s for %s",
        args=("123456", "devine@example.com"),
        exc_info=None,
    )
    assert RedactingFilter().filter(record) is True
    assert "123456" not in record.getMessage()
    assert "devine@example.com" not in record.getMessage()


def test_mapping_redaction_is_recursive() -> None:
    payload = {
        "step": "verify",
        "nested": [{"email": "devine@example.com", "code": "123456"}],
        "count": 3,
    }
    safe = redact_mapping(payload)
    assert safe["step"] == "verify"
    assert safe["count"] == 3
    assert safe["nested"][0]["email"] == MASK
    assert safe["nested"][0]["code"] == MASK
