"""Tests for opt-in notifications (#46): no socket in ``off``, no secret in a payload."""

from __future__ import annotations

import json
import socket
from collections.abc import Mapping
from typing import Any

import pytest

from consent_signup.notify import (
    E_NOTIFY_INVALID,
    E_NOTIFY_NO_CREDENTIAL,
    Credentials,
    Delivery,
    KeyringNotifyStore,
    NotificationEvent,
    Notifier,
    NotifyConfig,
    NotifyError,
    NotifyUnavailable,
    Response,
    build_payload,
    load_credentials,
    mask_username,
    render_text,
)

TOKEN = "123456789:AAF-not-a-real-token"
CHAT = "42"
WEBHOOK = "https://discord.com/api/webhooks/1/not-a-real-webhook"


class FakeTransport:
    def __init__(self, responses: list[Response] | None = None) -> None:
        self.responses = responses or [Response(200)]
        self.calls: list[tuple[str, Mapping[str, Any]]] = []

    def post(self, url: str, payload: Mapping[str, Any]) -> Response:
        self.calls.append((url, payload))
        index = min(len(self.calls) - 1, len(self.responses) - 1)
        return self.responses[index]


class FakeStore:
    def __init__(self, values: dict[tuple[str, str], str]) -> None:
        self.values = values
        self.reads: list[tuple[str, str]] = []

    def get(self, name: str, field_name: str) -> str:
        self.reads.append((name, field_name))
        try:
            return self.values[(name, field_name)]
        except KeyError as exc:
            raise NotifyError("missing", code=E_NOTIFY_NO_CREDENTIAL) from exc


def event(kind: str = "started", **kwargs: Any) -> NotificationEvent:
    payload: dict[str, Any] = {"kind": kind, "run_id": "run-1"}
    payload.update(kwargs)
    return NotificationEvent(**payload)


# ------------------------------------------------------------------------- the switch


def test_off_opens_no_socket(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("a socket was opened in off mode")

    monkeypatch.setattr(socket, "socket", refuse)
    notifier = Notifier(Credentials(mode="off"))

    delivery = notifier.deliver(event())

    assert delivery == Delivery(ok=True, status="off", attempts=0)


def test_off_reads_no_credential() -> None:
    store = FakeStore({})

    credentials = load_credentials("off", store)

    assert credentials.mode == "off"
    assert store.reads == []


def test_a_bad_mode_is_refused() -> None:
    with pytest.raises(NotifyError) as exc:
        NotifyConfig("email")  # type: ignore[arg-type]
    assert exc.value.code == E_NOTIFY_INVALID


# ---------------------------------------------------------------------- credentials


def test_telegram_reads_only_the_two_fields_it_needs() -> None:
    store = FakeStore({("telegram", "bot-token"): TOKEN, ("telegram", "chat-id"): CHAT})

    credentials = load_credentials("telegram", store)

    assert credentials.token == TOKEN
    assert credentials.chat_id == CHAT
    assert store.reads == [("telegram", "bot-token"), ("telegram", "chat-id")]


def test_discord_reads_the_webhook() -> None:
    store = FakeStore({("discord", "webhook"): WEBHOOK})

    credentials = load_credentials("discord", store)

    assert credentials.webhook == WEBHOOK
    assert store.reads == [("discord", "webhook")]


def test_a_missing_credential_is_a_typed_error() -> None:
    with pytest.raises(NotifyError) as exc:
        load_credentials("telegram", FakeStore({}))
    assert exc.value.code == E_NOTIFY_NO_CREDENTIAL


def test_repr_hides_every_secret() -> None:
    credentials = Credentials(mode="telegram", token=TOKEN, chat_id=CHAT, webhook=WEBHOOK)

    text = repr(credentials)

    assert TOKEN not in text
    assert CHAT not in text
    assert WEBHOOK not in text
    assert "telegram" in text


def test_no_keyring_is_a_typed_error(monkeypatch: pytest.MonkeyPatch) -> None:
    import consent_signup.notify as module

    def unavailable(name: str) -> object:
        raise ModuleNotFoundError(name)

    monkeypatch.setattr(module.importlib, "import_module", unavailable)
    with pytest.raises(NotifyUnavailable):
        KeyringNotifyStore()


# -------------------------------------------------------------------------- payload


def test_username_is_masked() -> None:
    assert mask_username("devine") == "d***e"
    assert mask_username("devine_x") == "d***x"
    assert mask_username("ab") == "a***"
    assert mask_username("") == "-"


def test_payload_has_no_address_otp_or_credential() -> None:
    credentials = Credentials(mode="telegram", token=TOKEN, chat_id=CHAT)
    text_event = event(
        "failed",
        step="verify",
        status="E-OTP-TIMEOUT",
        count=3,
        username="devine_x",
        detail="contact devine@example.com or use 493102",
    )

    url, payload = build_payload(credentials, text_event)
    body = json.dumps(payload)

    assert "devine@example.com" not in body
    assert "493102" not in body
    assert "devine_x" not in body
    assert "d***x" in body
    assert TOKEN not in body
    assert TOKEN in url


def test_discord_never_pings_everyone() -> None:
    credentials = Credentials(mode="discord", webhook=WEBHOOK)

    url, payload = build_payload(credentials, event("finished", count=10, status="done"))

    assert url == WEBHOOK
    assert payload["allowed_mentions"] == {"parse": []}
    assert "run-1" in str(payload["content"])


def test_each_event_renders_one_short_message() -> None:
    started = render_text(event("started", step="email"))
    failed = render_text(event("failed", step="signup", status="E-STEP-FAILED", count=2))
    waiting = render_text(event("waiting", step="captcha", count=4))
    finished = render_text(event("finished", status="done", count=7))

    assert "started" in started
    assert "failed" in failed and "E-STEP-FAILED" in failed
    assert "waiting" in waiting
    assert "finished" in finished
    assert all(len(line) < 200 for line in (started, failed, waiting, finished))


def test_an_unknown_event_kind_is_refused() -> None:
    with pytest.raises(NotifyError) as exc:
        NotificationEvent(kind="progress", run_id="run-1")  # type: ignore[arg-type]
    assert exc.value.code == E_NOTIFY_INVALID


# ------------------------------------------------------------------------- delivery


def test_one_successful_attempt() -> None:
    transport = FakeTransport()
    notifier = Notifier(
        Credentials(mode="telegram", token=TOKEN, chat_id=CHAT), transport=transport
    )

    delivery = notifier.deliver(event())

    assert delivery == Delivery(ok=True, status="sent", attempts=1)
    assert len(transport.calls) == 1


def test_a_429_waits_the_advertised_time() -> None:
    transport = FakeTransport(
        [Response(429, retry_after=7.0, body='{"retry_after": 7}'), Response(200)]
    )
    sleeps: list[float] = []
    notifier = Notifier(
        Credentials(mode="telegram", token=TOKEN, chat_id=CHAT),
        transport=transport,
        sleep=sleeps.append,
    )

    delivery = notifier.deliver(event())

    assert delivery.ok
    assert delivery.attempts == 2
    assert sleeps == [7.0]


def test_a_429_without_a_value_uses_the_last_backoff() -> None:
    transport = FakeTransport([Response(429), Response(200)])
    sleeps: list[float] = []
    notifier = Notifier(
        Credentials(mode="discord", webhook=WEBHOOK),
        transport=transport,
        sleep=sleeps.append,
    )

    notifier.deliver(event())

    assert sleeps == [2.0]


def test_three_failures_stop_and_do_not_raise() -> None:
    transport = FakeTransport([Response(500), Response(500), Response(500)])
    sleeps: list[float] = []
    notifier = Notifier(
        Credentials(mode="telegram", token=TOKEN, chat_id=CHAT),
        transport=transport,
        sleep=sleeps.append,
    )

    delivery = notifier.deliver(event())

    assert delivery == Delivery(ok=False, status="failed", attempts=3, detail="http 500")
    assert sleeps == [1.0, 2.0]


def test_an_exception_is_reported_without_the_url() -> None:
    class Broken:
        def post(self, url: str, payload: Mapping[str, Any]) -> Response:
            raise OSError(f"cannot reach {url}")

    sleeps: list[float] = []
    notifier = Notifier(
        Credentials(mode="telegram", token=TOKEN, chat_id=CHAT),
        transport=Broken(),
        sleep=sleeps.append,
    )

    delivery = notifier.deliver(event())

    assert not delivery.ok
    assert delivery.detail == "OSError"
    assert TOKEN not in delivery.detail


def test_send_safe_never_raises_and_logs_one_line() -> None:
    class Exploding:
        def post(self, url: str, payload: Mapping[str, Any]) -> Response:
            raise RuntimeError("boom")

    lines: list[str] = []
    notifier = Notifier(
        Credentials(mode="discord", webhook=WEBHOOK),
        transport=Exploding(),
        sleep=lambda seconds: None,
    )

    delivery = notifier.send_safe(event(), log=lines.append)

    assert not delivery.ok
    assert lines == ["notification started not delivered: failed"]


def test_send_safe_returns_a_result_even_for_a_broken_payload() -> None:
    notifier = Notifier(
        Credentials(mode="telegram", token="", chat_id=""), transport=FakeTransport()
    )

    delivery = notifier.send_safe(event())

    assert delivery == Delivery(ok=False, status="error", attempts=0, detail="NotifyError")


# ------------------------------------------------------------------------ inbound


def test_there_is_no_inbound_surface() -> None:
    notifier = Notifier(Credentials(mode="off"))

    for name in ("poll", "get_updates", "listen", "receive", "handle_command"):
        assert not hasattr(notifier, name)
    assert not hasattr(notifier.transport, "get")
