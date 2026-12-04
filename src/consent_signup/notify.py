"""Opt-in Telegram or Discord notifications (#46).

Notifications are a convenience, not a control channel. Nothing in a chat message can start, stop
or approve a step: this module only ever **sends**, and there is no polling loop, no ``getUpdates``
call and no command parser anywhere in it.

* ``notify.mode`` is ``off`` by default, and ``off`` never builds a transport, so no socket opens.
* Credentials live in the OS keyring and are held in a dataclass whose ``repr`` hides them. The
  bot token appears only in the request URL, which is never stored in a delivery result or a log.
* One message per event: run started, step failed, challenge waiting, run finished. Never one per
  step; that is noise nobody reads.
* The rendered text goes through :func:`consent_signup.redact.redact`, and the username is masked
  before that. No address, OTP, password, cookie or token is sent.
* Delivery is best effort: three attempts with backoff, a 429 waits its advertised ``retry_after``,
  and a failure is reported, never raised. A failed notification cannot fail a run.

The network call is a single injected ``Transport.post``. Tests use a fake transport and a fake
clock, so the suite never opens a socket.
"""

from __future__ import annotations

import importlib
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from .redact import redact

NOTIFY_MODES = ("off", "telegram", "discord")
NotifyMode = Literal["off", "telegram", "discord"]

EVENT_KINDS = ("started", "failed", "waiting", "finished")
EventKind = Literal["started", "failed", "waiting", "finished"]

E_NOTIFY_INVALID = "E-NOTIFY-INVALID"
E_NOTIFY_NO_KEYRING = "E-NOTIFY-NO-KEYRING"
E_NOTIFY_NO_CREDENTIAL = "E-NOTIFY-NO-CREDENTIAL"

DEFAULT_ATTEMPTS = 3
DEFAULT_BACKOFF = (1.0, 2.0)
TELEGRAM_API = "https://api.telegram.org"


class NotifyError(RuntimeError):
    """Notification configuration or delivery cannot proceed."""

    code = E_NOTIFY_INVALID

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code or type(self).code


class NotifyUnavailable(NotifyError):
    code = E_NOTIFY_NO_KEYRING


@dataclass(frozen=True)
class NotifyConfig:
    """``notify.mode``: off by default, as in the issue."""

    mode: NotifyMode = "off"

    def __post_init__(self) -> None:
        if self.mode not in NOTIFY_MODES:
            raise NotifyError(
                f"notify.mode must be one of {', '.join(NOTIFY_MODES)}", code=E_NOTIFY_INVALID
            )


@dataclass(frozen=True)
class Credentials:
    """What the transport needs. Every secret field is hidden from ``repr``."""

    mode: NotifyMode
    token: str = field(default="", repr=False)
    chat_id: str = field(default="", repr=False)
    webhook: str = field(default="", repr=False)

    def __post_init__(self) -> None:
        if self.mode not in NOTIFY_MODES:
            raise NotifyError(f"unknown notify mode {self.mode!r}", code=E_NOTIFY_INVALID)


def mask_username(username: str) -> str:
    """``devine_x`` becomes ``d***e``. An empty name becomes ``-``."""
    name = username.strip()
    if not name:
        return "-"
    if len(name) < 3:
        return f"{name[0]}***"
    return f"{name[0]}***{name[-1]}"


@dataclass(frozen=True)
class NotificationEvent:
    """One of the four events that is allowed to produce a message."""

    kind: EventKind
    run_id: str
    step: str = "-"
    status: str = ""
    count: int = 0
    username: str = ""
    detail: str = ""

    def __post_init__(self) -> None:
        if self.kind not in EVENT_KINDS:
            raise NotifyError(
                f"event kind must be one of {', '.join(EVENT_KINDS)}", code=E_NOTIFY_INVALID
            )
        if not self.run_id.strip():
            raise NotifyError("an event needs a run id", code=E_NOTIFY_INVALID)
        if self.count < 0:
            raise NotifyError("count cannot be negative", code=E_NOTIFY_INVALID)


def render_text(event: NotificationEvent) -> str:
    """The message body: short, redacted, and never a per-step mirror of the log."""
    count = f"{event.count} account(s)"
    if event.kind == "started":
        text = f"Run {event.run_id} started at {event.step}."
    elif event.kind == "failed":
        text = (
            f"Run {event.run_id} failed at {event.step} "
            f"({event.status or 'unknown'}); {count} handled."
        )
    elif event.kind == "waiting":
        text = f"Run {event.run_id} is waiting for you at {event.step}; {count} handled so far."
    else:
        text = f"Run {event.run_id} finished ({event.status or 'done'}); {count} handled."

    if event.username:
        text += f" Username {mask_username(event.username)}."
    if event.detail:
        text += f" {event.detail}"
    return redact(text)


def build_payload(credentials: Credentials, event: NotificationEvent) -> tuple[str, dict[str, Any]]:
    """Return ``(url, json body)``. The URL holds the secret; the body does not."""
    text = render_text(event)

    if credentials.mode == "telegram":
        if not credentials.token or not credentials.chat_id:
            raise NotifyError(
                "telegram needs a bot token and a chat id", code=E_NOTIFY_NO_CREDENTIAL
            )
        url = f"{TELEGRAM_API}/bot{credentials.token}/sendMessage"
        payload: dict[str, Any] = {
            "chat_id": credentials.chat_id,
            "text": text,
            "disable_web_page_preview": True,
        }
        return url, payload

    if credentials.mode == "discord":
        if not credentials.webhook:
            raise NotifyError("discord needs a webhook URL", code=E_NOTIFY_NO_CREDENTIAL)
        return credentials.webhook, {"content": text, "allowed_mentions": {"parse": []}}

    raise NotifyError("off mode has no payload", code=E_NOTIFY_INVALID)


@dataclass(frozen=True)
class Response:
    status: int
    retry_after: float | None = None
    body: str = ""


@dataclass(frozen=True)
class Delivery:
    ok: bool
    status: str
    attempts: int
    detail: str = ""


class Transport(Protocol):
    def post(self, url: str, payload: Mapping[str, Any]) -> Response:  # pragma: no cover - protocol
        ...


def _retry_after(headers: Any, body: str) -> float | None:
    if headers:
        raw = headers.get("Retry-After") or headers.get("retry-after")
        if raw:
            try:
                return float(raw)
            except ValueError:
                pass
    try:
        data = json.loads(body)
    except (TypeError, ValueError):
        return None
    if isinstance(data, dict):
        parameters = data.get("parameters")
        if isinstance(parameters, dict) and "retry_after" in parameters:
            try:
                return float(parameters["retry_after"])
            except (TypeError, ValueError):
                return None
        if "retry_after" in data:
            try:
                return float(data["retry_after"])
            except (TypeError, ValueError):
                return None
    return None


class UrllibTransport:
    """The only place a socket opens. Nothing here runs in ``off`` mode."""

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    def post(self, url: str, payload: Mapping[str, Any]) -> Response:
        if not url.startswith(("https://", "http://")):
            raise NotifyError(
                "refusing a notification URL that is not http(s)", code=E_NOTIFY_INVALID
            )
        data = json.dumps(dict(payload)).encode("utf-8")
        request = urllib.request.Request(  # noqa: S310 - scheme checked above
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(  # noqa: S310 - scheme checked above
                request, timeout=self.timeout
            ) as response:
                body = response.read().decode("utf-8", "replace")
                return Response(status=int(response.status), body=body)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            return Response(
                status=int(exc.code),
                retry_after=_retry_after(exc.headers, body),
                body=body,
            )


class NotifyStore(Protocol):
    def get(self, name: str, field_name: str) -> str:  # pragma: no cover - protocol
        ...


class KeyringNotifyStore:
    """Telegram token/chat id and the Discord webhook, keyring only."""

    service = "consent-signup/notify"

    def __init__(self) -> None:
        try:
            self._module: Any = importlib.import_module("keyring")
            backend = self._module.get_keyring()
        except Exception as exc:  # noqa: BLE001 - any import failure means no keyring
            raise NotifyUnavailable(
                "no keyring backend; install it with: pip install -e '.[secrets]' "
                "(see docs/VAULTS.md)",
                code=E_NOTIFY_NO_KEYRING,
            ) from exc
        if backend is None or type(backend).__name__.endswith("FailKeyring"):
            raise NotifyUnavailable(
                "keyring found no usable backend; see docs/VAULTS.md",
                code=E_NOTIFY_NO_KEYRING,
            )

    def get(self, name: str, field_name: str) -> str:
        try:
            value = self._module.get_password(f"{self.service}/{name}", field_name)
        except Exception as exc:  # noqa: BLE001
            raise NotifyUnavailable(
                f"keyring could not read {name}/{field_name}", code=E_NOTIFY_NO_KEYRING
            ) from exc
        if not value:
            raise NotifyError(
                f"no {name}/{field_name} in the keyring; store it before enabling notifications",
                code=E_NOTIFY_NO_CREDENTIAL,
            )
        return str(value)


def load_credentials(mode: NotifyMode, store: NotifyStore) -> Credentials:
    """Read only the fields the chosen mode needs."""
    if mode not in NOTIFY_MODES:
        raise NotifyError(f"unknown notify mode {mode!r}", code=E_NOTIFY_INVALID)
    if mode == "off":
        return Credentials(mode="off")
    if mode == "telegram":
        return Credentials(
            mode="telegram",
            token=store.get("telegram", "bot-token"),
            chat_id=store.get("telegram", "chat-id"),
        )
    return Credentials(mode="discord", webhook=store.get("discord", "webhook"))


class Notifier:
    """Send at most one message per event, with bounded retries."""

    def __init__(
        self,
        credentials: Credentials,
        *,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        max_attempts: int = DEFAULT_ATTEMPTS,
        backoff: tuple[float, ...] = DEFAULT_BACKOFF,
    ) -> None:
        if max_attempts < 1:
            raise NotifyError("max_attempts must be at least 1", code=E_NOTIFY_INVALID)
        self.credentials = credentials
        self.transport: Transport = transport or UrllibTransport()
        self._sleep = sleep
        self.max_attempts = max_attempts
        self.backoff = backoff or DEFAULT_BACKOFF

    def deliver(self, event: NotificationEvent) -> Delivery:
        """Best effort. Returns a result; raises only on a configuration error."""
        if self.credentials.mode == "off":
            return Delivery(ok=True, status="off", attempts=0)

        url, payload = build_payload(self.credentials, event)
        detail = "no attempt"

        for attempt in range(1, self.max_attempts + 1):
            try:
                response = self.transport.post(url, payload)
            except Exception as exc:  # noqa: BLE001 - delivery must not raise
                # Only the type is kept: an exception message can contain the request URL.
                detail = type(exc).__name__
                if attempt < self.max_attempts:
                    self._sleep(self.backoff[min(attempt - 1, len(self.backoff) - 1)])
                continue

            if 200 <= response.status < 300:
                return Delivery(ok=True, status="sent", attempts=attempt)

            if response.status == 429:
                detail = "rate limited"
                if attempt < self.max_attempts:
                    wait = (
                        response.retry_after
                        if response.retry_after is not None
                        else self.backoff[-1]
                    )
                    self._sleep(wait)
                continue

            detail = f"http {response.status}"
            if attempt < self.max_attempts:
                self._sleep(self.backoff[min(attempt - 1, len(self.backoff) - 1)])

        return Delivery(ok=False, status="failed", attempts=self.max_attempts, detail=detail)

    def send_safe(
        self,
        event: NotificationEvent,
        *,
        log: Callable[[str], None] | None = None,
    ) -> Delivery:
        """Never raise. A failed notification cannot change a run's result."""
        try:
            delivery = self.deliver(event)
        except Exception as exc:  # noqa: BLE001
            delivery = Delivery(ok=False, status="error", attempts=0, detail=type(exc).__name__)

        if not delivery.ok and log is not None:
            log(f"notification {event.kind} not delivered: {delivery.status}")
        return delivery
