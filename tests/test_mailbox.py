from __future__ import annotations

import imaplib
import logging
from datetime import timedelta
from typing import Any

import pytest

from consent_signup.clock import FakeClock
from consent_signup.failures import lookup
from consent_signup.mailbox import (
    ImapMailbox,
    MailboxAuth,
    MailboxUnavailable,
    extract_code_for,
)
from consent_signup.otp import OtpTimeout
from consent_signup.passwords import PasswordError

START = "Sat, 05 Dec 2026 12:00:00 +0000"


class FakeImap:
    """A tiny stand-in for ``imaplib.IMAP4_SSL``. No socket, no network."""

    def __init__(
        self,
        messages: list[tuple[int, bytes]] | None = None,
        *,
        refuse_login: bool = False,
        fail_search: bool = False,
    ) -> None:
        self.messages = messages or []
        self.refuse_login = refuse_login
        self.fail_search = fail_search
        self.logged_in: tuple[str, str] | None = None
        self.selected: tuple[str, bool] | None = None
        self.search_calls: list[str] = []
        self.fetched: list[bytes] = []
        self.closed = False
        self.logged_out = False

    def login(self, user: str, password: str) -> tuple[str, list[bytes]]:
        if self.refuse_login:
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")
        self.logged_in = (user, password)
        return ("OK", [b"logged in"])

    def select(self, folder: str, readonly: bool = False) -> tuple[str, list[bytes]]:
        self.selected = (folder, readonly)
        return ("OK", [b"1"])

    def search(self, charset: str | None, criterion: str) -> tuple[str, list[bytes]]:
        if self.fail_search:
            raise imaplib.IMAP4.error("SEARCH failed")
        self.search_calls.append(criterion)
        numbers = b" ".join(str(number).encode() for number, _ in self.messages)
        return ("OK", [numbers])

    def fetch(self, number: bytes, parts: str) -> tuple[str, list[Any]]:
        self.fetched.append(number)
        wanted = int(number)
        for candidate, raw in self.messages:
            if candidate == wanted:
                header = f"1 (RFC822 {len(raw)})".encode()
                return ("OK", [(header, raw), b")"])
        return ("OK", [None])

    def close(self) -> tuple[str, list[bytes]]:
        self.closed = True
        return ("OK", [b"closed"])

    def logout(self) -> tuple[str, list[bytes]]:
        self.logged_out = True
        return ("BYE", [b"bye"])


def message(
    number: int,
    *,
    sender: str = "noreply@x.com",
    to: str = "someone@example.com",
    subject: str = "Your code",
    body: str = "Your verification code is 123456.",
    date: str = START,
    content_type: str = "text/plain",
    charset: str = "utf-8",
) -> tuple[int, bytes]:
    raw = (
        f"From: {sender}\r\n"
        f"To: {to}\r\n"
        f"Subject: {subject}\r\n"
        f"Date: {date}\r\n"
        "MIME-Version: 1.0\r\n"
        f"Content-Type: {content_type}; charset={charset}\r\n"
        "Content-Transfer-Encoding: 8bit\r\n"
        "\r\n"
        f"{body}"
    ).encode(charset)
    return number, raw


def mailbox(
    fake: FakeImap,
    clock: FakeClock,
    *,
    seen: list[tuple[str, int]] | None = None,
    password: str | Any = "app-password",
    max_messages: int = 25,
) -> ImapMailbox:
    def factory(host: str, port: int) -> FakeImap:
        if seen is not None:
            seen.append((host, port))
        return fake

    return ImapMailbox(
        host="imap.example.com",
        username="someone@example.com",
        password=password,
        folder="INBOX",
        clock=clock,
        factory=factory,
        max_messages=max_messages,
    )


def since(clock: FakeClock, minutes: int = 5) -> Any:
    return clock.now() - timedelta(minutes=minutes)


# ---------------------------------------------------------------- connecting


def test_connect_logs_in_and_selects_read_only() -> None:
    clock = FakeClock()
    fake = FakeImap()
    seen: list[tuple[str, int]] = []
    box = mailbox(fake, clock, seen=seen)
    box.connect()
    assert seen == [("imap.example.com", 993)]
    assert fake.logged_in == ("someone@example.com", "app-password")
    assert fake.selected == ("INBOX", True)


def test_the_password_is_read_at_connect_time_not_at_construction() -> None:
    clock = FakeClock()
    fake = FakeImap()
    calls: list[int] = []

    def secret() -> str:
        calls.append(1)
        return "app-password"

    box = mailbox(fake, clock, password=secret)
    assert calls == []
    box.connect()
    assert calls == [1]


def test_a_refused_login_is_a_typed_error_that_says_app_password() -> None:
    clock = FakeClock()
    fake = FakeImap(refuse_login=True)
    box = mailbox(fake, clock)
    with pytest.raises(MailboxAuth) as caught:
        box.connect()
    assert caught.value.code == "E-MAILBOX-AUTH"
    assert "app password" in str(caught.value)
    assert "app-password" not in str(caught.value)
    assert fake.logged_out is True


def test_an_unreachable_host_is_a_typed_error() -> None:
    clock = FakeClock()

    def factory(host: str, port: int) -> FakeImap:
        raise OSError("connection refused")

    box = ImapMailbox(
        host="imap.example.com",
        username="someone@example.com",
        password="app-password",
        clock=clock,
        factory=factory,
    )
    with pytest.raises(MailboxUnavailable) as caught:
        box.connect()
    assert caught.value.code == "E-MAILBOX-DOWN"


def test_a_failed_search_is_a_typed_error() -> None:
    clock = FakeClock()
    fake = FakeImap(fail_search=True)
    box = mailbox(fake, clock)
    with pytest.raises(MailboxUnavailable):
        box.codes_since(since(clock))


def test_close_closes_and_logs_out_and_is_safe_twice() -> None:
    clock = FakeClock()
    fake = FakeImap()
    box = mailbox(fake, clock)
    box.connect()
    box.close()
    assert fake.closed is True
    assert fake.logged_out is True
    box.close()


# ---------------------------------------------------------------- reading


def test_a_plain_text_message_yields_a_code() -> None:
    clock = FakeClock()
    fake = FakeImap([message(1)])
    box = mailbox(fake, clock)
    codes = box.codes_since(since(clock))
    assert len(codes) == 1
    assert codes[0].consume(now=clock.now()) == "123456"
    assert codes[0].source == "imap:INBOX"
    assert codes[0].expires_at - codes[0].received_at == timedelta(minutes=10)


def test_an_html_message_yields_a_code() -> None:
    clock = FakeClock()
    fake = FakeImap([message(1, body="<p>Code: <b>445566</b></p>", content_type="text/html")])
    box = mailbox(fake, clock)
    assert [code.consume(now=clock.now()) for code in box.codes_since(since(clock))] == ["445566"]


def test_a_message_without_a_code_yields_nothing() -> None:
    clock = FakeClock()
    fake = FakeImap([message(1, body="Welcome aboard.")])
    box = mailbox(fake, clock)
    assert list(box.codes_since(since(clock))) == []


def test_a_message_older_than_the_step_is_ignored() -> None:
    clock = FakeClock()
    old = message(1, date="Sat, 05 Dec 2026 11:00:00 +0000")
    fake = FakeImap([old])
    box = mailbox(fake, clock)
    assert list(box.codes_since(since(clock, minutes=5))) == []


def test_the_search_names_the_date_and_the_sender() -> None:
    clock = FakeClock()
    fake = FakeImap([message(1)])
    box = mailbox(fake, clock)
    box.codes_since(since(clock), sender="noreply@x.com")
    assert fake.search_calls == ['(SINCE 05-Dec-2026 FROM "noreply@x.com")']


def test_the_scan_inspects_only_the_newest_messages() -> None:
    clock = FakeClock()
    fake = FakeImap([message(number) for number in range(1, 6)])
    box = mailbox(fake, clock, max_messages=2)
    box.codes_since(since(clock))
    assert fake.fetched == [b"4", b"5"]


def test_a_non_utf8_body_is_decoded() -> None:
    clock = FakeClock()
    fake = FakeImap([message(1, body="Bonjour, votre code est 778812.", charset="latin-1")])
    box = mailbox(fake, clock)
    assert [code.consume(now=clock.now()) for code in box.codes_since(since(clock))] == ["778812"]


def test_the_body_never_reaches_a_log_sink(caplog: pytest.LogCaptureFixture) -> None:
    clock = FakeClock()
    body = "Private body text with 998877 and a reset link"
    fake = FakeImap([message(1, body=body)])
    box = mailbox(fake, clock)
    with caplog.at_level(logging.DEBUG, logger="consent_signup.mailbox"):
        box.codes_since(since(clock))
    assert "998877" not in caplog.text
    assert "Private body text" not in caplog.text
    assert "mailbox scan: 1 inspected, 1 code(s)" in caplog.text


# ---------------------------------------------------------------- waiting


def test_waiting_returns_a_fresh_code_without_sleeping() -> None:
    clock = FakeClock()
    fake = FakeImap([message(1)])
    box = mailbox(fake, clock)
    code = box.wait_for_code(since(clock), timeout=10, interval=2, attempts=5)
    assert code.consume(now=clock.now()) == "123456"
    assert clock.sleeps == []


def test_waiting_ends_with_the_timeout_code() -> None:
    clock = FakeClock()
    fake = FakeImap()
    box = mailbox(fake, clock)
    with pytest.raises(OtpTimeout) as caught:
        box.wait_for_code(since(clock), timeout=100, interval=1, attempts=3)
    assert caught.value.code == "E-OTP-TIMEOUT"
    assert clock.monotonic() == 2


def test_the_subject_wins_over_an_older_code_in_the_body() -> None:
    assert extract_code_for("Your code is 111111", "Earlier code was 999999") == "111111"
    assert extract_code_for("Hello", "Your code is 222222") == "222222"


def test_every_mailbox_code_exists_in_the_taxonomy() -> None:
    assert lookup("E-MAILBOX-AUTH").code == "E-MAILBOX-AUTH"
    assert lookup("E-MAILBOX-DOWN").code == "E-MAILBOX-DOWN"


# ---------------------------------------------------------------- alias matching


def test_a_code_is_matched_to_the_exact_alias_that_received_it() -> None:
    clock = FakeClock()
    fake = FakeImap([message(1, to="devine+x01@gmail.com")])
    box = mailbox(fake, clock)
    found = box.codes_since(since(clock), recipient="devine+x01@gmail.com")
    assert [code.consume(now=clock.now()) for code in found] == ["123456"]

    other = box.codes_since(since(clock), recipient="devine+x02@gmail.com")
    assert list(other) == []


def test_a_dot_streak_matches_its_exact_spelling_only() -> None:
    clock = FakeClock()
    fake = FakeImap([message(1, to="d.e.v.in.e@gmail.com")])
    box = mailbox(fake, clock)
    assert list(box.codes_since(since(clock), recipient="d.e.v.in.e@gmail.com"))
    assert list(box.codes_since(since(clock), recipient="devine@gmail.com")) == []


def test_alias_matching_is_case_insensitive() -> None:
    clock = FakeClock()
    fake = FakeImap([message(1, to="Devine+X01@Gmail.com")])
    box = mailbox(fake, clock)
    assert list(box.codes_since(since(clock), recipient="devine+x01@gmail.com"))


def test_a_generated_alias_is_readable_by_the_same_inbox() -> None:
    from consent_signup.aliases import AliasGenerator

    alias = AliasGenerator("devine@gmail.com", seed=7).next_alias()
    assert alias is not None
    assert alias != "devine@gmail.com"

    clock = FakeClock()
    fake = FakeImap([message(1, to=alias, body="Your verification code is 556677.")])
    box = mailbox(fake, clock)
    found = box.codes_since(since(clock), recipient=alias)
    assert [code.consume(now=clock.now()) for code in found] == ["556677"]


def test_two_aliases_in_one_inbox_do_not_share_a_code() -> None:
    clock = FakeClock()
    fake = FakeImap(
        [
            message(1, to="devine+x01@gmail.com", body="Your code is 111111."),
            message(2, to="devine+x02@gmail.com", body="Your code is 222222."),
        ]
    )
    box = mailbox(fake, clock)
    first = box.codes_since(since(clock), recipient="devine+x01@gmail.com")
    second = box.codes_since(since(clock), recipient="devine+x02@gmail.com")
    assert [code.consume(now=clock.now()) for code in first] == ["111111"]
    assert [code.consume(now=clock.now()) for code in second] == ["222222"]


# ---------------------------------------------------------------- the pre-flight check


class FakeStore:
    def __init__(self, password: str | None = "app-password") -> None:
        self.password = password
        self.asked: list[str] = []

    def get_secret(self, ref: str) -> str:
        self.asked.append(ref)
        if self.password is None:
            raise PasswordError(
                "no secret stored at consent-signup/mailbox", code="E-VAULT-NO-PASSWORD"
            )
        return self.password


def check(
    fake: FakeImap | None,
    clock: FakeClock,
    *,
    user: str = "someone@example.com",
    store: FakeStore | None = None,
    capsys: pytest.CaptureFixture[str] | None = None,
) -> tuple[int, str, str]:
    from consent_signup.cli import mailbox_check

    def factory(host: str, port: int) -> FakeImap:
        if fake is None:
            raise OSError("connection refused")
        return fake

    code = mailbox_check(
        "imap.example.com",
        user=user,
        factory=factory,
        clock=clock,
        store=store or FakeStore(),
    )
    captured = capsys.readouterr() if capsys is not None else None
    return code, captured.out if captured else "", captured.err if captured else ""


def test_the_check_passes_and_prints_counts_only(capsys: pytest.CaptureFixture[str]) -> None:
    clock = FakeClock()
    fake = FakeImap([message(1)])
    code, out, err = check(fake, clock, capsys=capsys)
    assert code == 0
    assert out.strip() == "mailbox ok: imap.example.com INBOX, 1 code(s) in the last 10 minutes"
    assert err == ""
    assert "123456" not in out + err
    assert fake.logged_out is True


def test_the_check_reads_the_mailbox_secret_from_the_keyring(
    capsys: pytest.CaptureFixture[str],
) -> None:
    clock = FakeClock()
    store = FakeStore()
    code, _, _ = check(FakeImap(), clock, store=store, capsys=capsys)
    assert code == 0
    assert store.asked == ["consent-signup/mailbox"]


def test_the_check_refuses_without_an_address(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = check(FakeImap(), FakeClock(), user="  ", capsys=capsys)
    assert code == 2
    assert "--mailbox-user" in err
    assert out == ""


def test_the_check_says_how_to_store_a_missing_password(capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = check(FakeImap(), FakeClock(), store=FakeStore(password=None), capsys=capsys)
    assert code == 3
    assert "E-VAULT-NO-PASSWORD" in err
    assert "keyring.set_password" in err


def test_a_wrong_password_is_refused_with_the_app_password_hint(
    capsys: pytest.CaptureFixture[str],
) -> None:
    clock = FakeClock()
    fake = FakeImap(refuse_login=True)
    code, out, err = check(fake, clock, store=FakeStore("not-the-app-password"), capsys=capsys)
    assert code == 3
    assert err.startswith("E-MAILBOX-AUTH:")
    assert "app password" in err
    assert "not-the-app-password" not in out + err


def test_an_unreachable_host_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = check(None, FakeClock(), capsys=capsys)
    assert code == 3
    assert err.startswith("E-MAILBOX-DOWN:")
