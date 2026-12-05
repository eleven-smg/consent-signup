"""Reading a verification code out of a mailbox, without a second browser tab.

The audited tools either logged into a webmail page and scraped a list, or assumed one provider's
domain. Both tie mailbox reading to the browser, which is the part that breaks. IMAP is smaller: one
connection, one search, one parse, no second tab and no page selectors.

The mailbox is a protocol so the rest of the code never imports ``imaplib``. The real adapter is
:class:`ImapMailbox`; tests use a fake client injected through ``factory`` and never open a socket.

Two rules hold in every method:

* the password is fetched from the vault at connect time, never stored on the object and never
  written to a log;
* a message body is parsed and discarded. The log records how many messages were inspected and how
  many codes were found, and nothing else.
"""

from __future__ import annotations

import contextlib
import email
import imaplib
import logging
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta, timezone
from email.message import Message
from email.utils import getaddresses, parsedate_to_datetime
from typing import Any, Protocol

from .clock import Clock, SystemClock
from .otp import (
    DEFAULT_ATTEMPTS,
    DEFAULT_INTERVAL,
    DEFAULT_TIMEOUT,
    DEFAULT_TTL,
    Code,
    extract_code,
    wait_for_code,
)

LOGGER = logging.getLogger(__name__)

#: How many of the newest matching messages one scan may inspect.
DEFAULT_MAX_MESSAGES = 25

DEFAULT_FOLDER = "INBOX"
DEFAULT_PORT = 993

#: How long the TLS connection may take before the run gives up and says so.
CONNECT_TIMEOUT = 20.0


def _connect(host: str, port: int) -> Any:
    return imaplib.IMAP4_SSL(host, port, timeout=CONNECT_TIMEOUT)


class MailboxError(RuntimeError):
    """A mailbox could not be reached or refused the sign-in. ``code`` is the taxonomy code."""

    code = "E-MAILBOX-AUTH"


class MailboxAuth(MailboxError):
    """The mailbox refused the credentials."""

    code = "E-MAILBOX-AUTH"


class MailboxUnavailable(MailboxError):
    """The mailbox could not be reached at all."""

    code = "E-MAILBOX-DOWN"


class Mailbox(Protocol):
    """What the signup flow needs from a mailbox."""

    def connect(self) -> None:
        """Open the connection and authenticate."""

    def codes_since(
        self,
        since: datetime,
        *,
        sender: str | None = None,
        recipient: str | None = None,
    ) -> Sequence[Code]:
        """Every code in messages received at or after ``since``, newest last."""

    def wait_for_code(
        self,
        since: datetime,
        *,
        sender: str | None = None,
        recipient: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        interval: float = DEFAULT_INTERVAL,
        attempts: int = DEFAULT_ATTEMPTS,
    ) -> Code:
        """Wait for one fresh code, or raise the typed error that says why not."""

    def close(self) -> None:
        """Close the connection. Safe to call twice."""


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _message_date(message: Message, fallback: datetime) -> datetime:
    raw = message.get("Date")
    if not raw:
        return fallback
    try:
        return _aware(parsedate_to_datetime(raw))
    except (TypeError, ValueError):
        return fallback


def _addresses(message: Message) -> set[str]:
    """Every address in the headers that can name the recipient.

    Gmail keeps the exact spelling in ``To:`` even though every spelling of the local part reaches
    the same inbox, which is what makes an alias usable as a match key. ``Delivered-To`` and
    ``X-Original-To`` are included because some providers add them during delivery.
    """
    found: set[str] = set()
    for header in ("To", "Cc", "Delivered-To", "X-Original-To"):
        for value in message.get_all(header) or []:
            for _, address in getaddresses([value]):
                if address:
                    found.add(address.strip().lower())
    return found


def _text_parts(message: Message) -> list[str]:
    """Plain text and HTML parts, decoded. The body never leaves this function as bytes."""
    parts: list[str] = []
    if message.is_multipart():
        for part in message.walk():
            if part.get_content_maintype() != "text":
                continue
            payload = part.get_payload(decode=True)
            if not isinstance(payload, bytes):
                continue
            charset = part.get_content_charset() or "utf-8"
            try:
                parts.append(payload.decode(charset, errors="replace"))
            except LookupError:
                parts.append(payload.decode("utf-8", errors="replace"))
    else:
        payload = message.get_payload(decode=True)
        if isinstance(payload, bytes):
            charset = message.get_content_charset() or "utf-8"
            try:
                parts.append(payload.decode(charset, errors="replace"))
            except LookupError:
                parts.append(payload.decode("utf-8", errors="replace"))
    return parts


class ImapMailbox:
    """The real adapter: ``imaplib`` over TLS, one folder, read-only.

    ``password`` is a callable rather than a string on purpose. The vault returns the secret at the
    moment of the login and the object never keeps a copy that could be printed by accident. A plain
    string is accepted for a test or a one-off script.
    """

    def __init__(
        self,
        *,
        host: str,
        username: str,
        password: str | Callable[[], str],
        port: int = DEFAULT_PORT,
        folder: str = DEFAULT_FOLDER,
        ttl: timedelta = DEFAULT_TTL,
        max_messages: int = DEFAULT_MAX_MESSAGES,
        clock: Clock | None = None,
        factory: Callable[[str, int], Any] = _connect,
    ) -> None:
        if max_messages < 1:
            raise ValueError("max_messages must be at least one")
        self.host = host
        self.username = username
        self._password = password
        self.port = port
        self.folder = folder
        self.ttl = ttl
        self.max_messages = max_messages
        self.clock: Clock = clock or SystemClock()
        self._factory = factory
        self._client: Any | None = None

    # ------------------------------------------------------------------ connection

    def connect(self) -> None:
        if self._client is not None:
            return
        try:
            client = self._factory(self.host, self.port)
        except OSError as exc:
            raise MailboxUnavailable(
                "The mailbox could not be reached. Check the host and the network, then resume."
            ) from exc

        secret = self._password() if callable(self._password) else self._password
        try:
            client.login(self.username, secret)
        except imaplib.IMAP4.error as exc:
            self._safe_logout(client)
            raise MailboxAuth(
                "The mailbox refused the sign-in. Use an app password for the mailbox, "
                "not the account password, then resume."
            ) from exc
        finally:
            secret = ""

        try:
            client.select(self.folder, readonly=True)
        except imaplib.IMAP4.error as exc:
            self._safe_logout(client)
            raise MailboxUnavailable(
                "The mailbox connected but the folder could not be opened. Check the folder name."
            ) from exc

        self._client = client

    def close(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            self._safe_logout(client)

    @staticmethod
    def _safe_logout(client: Any) -> None:
        for method in ("close", "logout"):
            with contextlib.suppress(imaplib.IMAP4.error, OSError):
                getattr(client, method)()

    def __enter__(self) -> ImapMailbox:
        self.connect()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # ------------------------------------------------------------------ reading

    def codes_since(
        self,
        since: datetime,
        *,
        sender: str | None = None,
        recipient: str | None = None,
    ) -> Sequence[Code]:
        self.connect()
        assert self._client is not None  # connect() either raises or sets it

        moment = _aware(since)
        criterion = f"(SINCE {moment.strftime('%d-%b-%Y')}"
        if sender:
            criterion += f' FROM "{sender}"'
        criterion += ")"

        try:
            status, data = self._client.search(None, criterion)
        except imaplib.IMAP4.error as exc:
            raise MailboxUnavailable(
                "The mailbox refused the search. Reconnect and try once more."
            ) from exc
        if status != "OK":
            raise MailboxUnavailable("The mailbox did not answer the search.")

        numbers = self._message_numbers(data)
        numbers = numbers[-self.max_messages :]

        codes: list[Code] = []
        inspected = 0
        for number in numbers:
            raw = self._fetch_raw(number)
            if raw is None:
                continue
            inspected += 1
            message = email.message_from_bytes(raw)
            received = _message_date(message, self.clock.now())
            if received < moment:
                continue
            if recipient and recipient.strip().lower() not in _addresses(message):
                continue
            subject = message.get("Subject") or ""
            body = "\n".join(_text_parts(message))
            found = extract_code_for(subject, body)
            if found is None:
                continue
            codes.append(
                Code(
                    value=found,
                    received_at=received,
                    expires_at=received + self.ttl,
                    source=f"imap:{self.folder}",
                )
            )

        # Only counts. A subject can carry an address, and a body can carry anything.
        LOGGER.info("mailbox scan: %d inspected, %d code(s)", inspected, len(codes))
        return codes

    @staticmethod
    def _message_numbers(data: Sequence[Any]) -> list[bytes]:
        if not data or not data[0]:
            return []
        first = data[0]
        if isinstance(first, bytes):
            return first.split()
        return []

    def _fetch_raw(self, number: bytes) -> bytes | None:
        assert self._client is not None
        try:
            status, data = self._client.fetch(number, "(RFC822)")
        except imaplib.IMAP4.error:
            return None
        if status != "OK":
            return None
        for part in data:
            if isinstance(part, tuple) and len(part) >= 2 and isinstance(part[1], bytes):
                return part[1]
        return None

    # ------------------------------------------------------------------ waiting

    def wait_for_code(
        self,
        since: datetime,
        *,
        sender: str | None = None,
        recipient: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        interval: float = DEFAULT_INTERVAL,
        attempts: int = DEFAULT_ATTEMPTS,
    ) -> Code:
        """Poll :meth:`codes_since` until a fresh code arrives or a bound is reached.

        Returns the code rather than ``None``: "no code" is a failure with its own code
        (``E-OTP-TIMEOUT``) and its own sentence, not a silent empty value the caller must remember
        to check.
        """
        return wait_for_code(
            lambda start: self.codes_since(start, sender=sender, recipient=recipient),
            since=since,
            clock=self.clock,
            timeout=timeout,
            interval=interval,
            attempts=attempts,
        )


def extract_code_for(subject: str, body: str) -> str | None:
    """Try the subject first, then the body.

    A subject is short and usually says "your code is 123456", so a hit there is the strongest
    signal available. Falling back to the body only when the subject has nothing keeps a quoted
    older message in the body from winning.
    """
    return extract_code(subject) or extract_code(body)
