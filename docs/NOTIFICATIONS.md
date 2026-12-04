# Notifications

Telegram or Discord, opt-in, so a long queue can run without someone watching the screen. The
default is `off`, and `off` never builds a transport, so no socket opens.

This is a **convenience channel, not a control channel**. The tool only sends. There is no polling
loop, no `getUpdates` call and no command parser: nothing typed in the chat can start, stop or
approve a step.

## The switch

```json
{ "notify": { "mode": "off" } }
```

| Mode | Behaviour |
| --- | --- |
| `off` | default; no credential is read, no socket is opened, `deliver()` returns `status: "off"` |
| `telegram` | posts to `https://api.telegram.org/bot<token>/sendMessage` |
| `discord` | posts to the saved webhook URL |

A per-run toggle overrides the saved setting for that run. A bad mode is `E-NOTIFY-INVALID`.

## Credentials

Keyring only, never `config.json`, a log or an event. The store names are
`consent-signup/notify/telegram` (`bot-token`, `chat-id`) and `consent-signup/notify/discord`
(`webhook`). Store them once, without printing them:

```console
$ python -c "import keyring; keyring.set_password('consent-signup/notify/telegram', 'bot-token', input())"
$ python -c "import keyring; keyring.set_password('consent-signup/notify/telegram', 'chat-id', input())"
$ python -c "import keyring; keyring.set_password('consent-signup/notify/discord', 'webhook', input())"
```

`input()` keeps the value out of shell history. `Credentials.__repr__` shows the mode only, and a
delivery result never contains the URL, so the token cannot leak through a log line. No keyring is
`E-NOTIFY-NO-KEYRING`; a missing field is `E-NOTIFY-NO-CREDENTIAL`.

## Events and messages

One message per event, never one per step. These are the real strings the module renders:

| Event | Message |
| --- | --- |
| run started | `Run 8f3c1d2e started at email.` |
| step failed | `Run 8f3c1d2e failed at verify (E-STEP-FAILED); 3 account(s) handled. Username d***e.` |
| challenge waiting | `Run 8f3c1d2e is waiting for you at captcha; 4 account(s) handled so far.` |
| run finished | `Run 8f3c1d2e finished (done); 7 account(s) handled.` |

The body carries the run id, step, status and a count. A username is masked to `d***e`; an address,
OTP or credential-shaped string is replaced with `[redacted]` by the same filter the logger uses.
A test feeds a payload an email address, a six-digit code and the bot token, and asserts none of
them appear in the body or in `repr`.

## Delivery

- Three attempts, then stop. Backoff is 1 s, then 2 s.
- A `429` waits the advertised `retry_after` (header or Telegram's `parameters.retry_after`) instead
  of the backoff.
- An exception is recorded by type name only — an exception message can contain the request URL.
- `send_safe()` never raises. A failed notification is logged once and **cannot change the run
  result**; the account work keeps going.

```console
$ consent-signup ...            # a run with notify.mode = "telegram"
notification finished not delivered: failed
```

## Python

```python
from consent_signup.notify import (
    KeyringNotifyStore,
    NotificationEvent,
    Notifier,
    load_credentials,
)

credentials = load_credentials("telegram", KeyringNotifyStore())
notifier = Notifier(credentials)
notifier.send_safe(
    NotificationEvent("failed", run_id, step="verify", status="E-STEP-FAILED", count=3)
)
```

Tests inject a fake `Transport` and a fake `sleep`, so the suite never opens a socket and never
waits. Real Telegram and Discord delivery needs your own credentials and is **not verified** in CI.

## Error codes

| Code | Meaning |
| --- | --- |
| `E-NOTIFY-INVALID` | unknown mode, unknown event kind, empty run id, non-http URL |
| `E-NOTIFY-NO-KEYRING` | no OS keyring backend |
| `E-NOTIFY-NO-CREDENTIAL` | the chosen mode's keyring fields are missing |
