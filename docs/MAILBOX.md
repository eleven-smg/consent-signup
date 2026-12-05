# Reading the code from the mailbox

A verification code arrives by email. The tempting way to read it is a second browser tab on the
webmail page: another login, another set of selectors, another session to lose. The audited tools do
exactly that, and one of them assumes the domain is `hotmail.com`.

This project reads the mailbox over IMAP instead: one connection, one search, one parse. No second
tab, no page selectors, nothing to break when the webmail redesigns.

`consent_signup.mailbox` is shipped and tested offline against a fake IMAP client. The live form fill
that consumes the code is part of the browser layer
([#6](https://github.com/eleven-smg/consent-signup/issues/6),
[#14](https://github.com/eleven-smg/consent-signup/issues/14)).

## The interface

| Method | What it does |
| --- | --- |
| `connect()` | Open TLS, log in, select the folder **read-only** |
| `codes_since(since, sender=None, recipient=None)` | Every code in messages at or after `since`, newest last |
| `wait_for_code(since, sender=None, recipient=None, timeout=, interval=, attempts=)` | Poll until a fresh code arrives, or raise the typed error |
| `close()` | Close and log out; safe to call twice |

`Mailbox` is a protocol, so the rest of the code never imports `imaplib` and a test never opens a
socket.

## Configuring it

| Setting | Default | Notes |
| --- | --- | --- |
| `host` | — | `imap.gmail.com` for Gmail |
| `port` | `993` | TLS only; there is no plaintext mode |
| `username` | — | the full address |
| `password` | — | a **callable**, so the vault is read at login time and no copy lives on the object |
| `folder` | `INBOX` | selected `readonly=True`; the tool never marks, moves or deletes |
| `ttl` | 10 minutes | how long a found code is considered fresh |
| `max_messages` | 25 | how many of the newest matches one scan may inspect |

```python
import keyring

from consent_signup.mailbox import ImapMailbox

box = ImapMailbox(
    host="imap.gmail.com",
    username="devine@gmail.com",
    password=lambda: keyring.get_password("consent-signup", "mailbox"),
)
code = box.wait_for_code(step_started_at, sender="noreply@x.com", timeout=120)
value = code.consume()  # once
```

### Gmail app password, click by click

Gmail refuses your normal account password over IMAP. It wants an **app password**:

1. Open <https://myaccount.google.com/security>.
2. Turn on **2-Step Verification** if it is off; app passwords only exist after that.
3. Open <https://myaccount.google.com/apppasswords>.
4. Type a name such as `consent-signup`, click **Create**, and copy the 16-character password.
5. Store it in the OS keyring, not in a text file. The error message says "use an app password"
   because that is the single most common setup problem.

```console
$ python -c "import keyring; keyring.set_password('consent-signup', 'mailbox', '<app password>')"
```

The ref is `consent-signup/mailbox`, the same one `consent_signup.passwords.MAILBOX_SECRET` names, so
the CLI and the code never disagree about where the secret lives.

## Check it before the first run

```console
$ consent-signup --mailbox-check imap.gmail.com --mailbox-user you@gmail.com
mailbox ok: imap.gmail.com INBOX, 0 code(s) in the last 10 minutes
```

That command proves the app password, the host name, TLS and the read-only selection in one step,
and it prints counts only. `--mailbox-folder NAME` changes the folder. A refused login is
`E-MAILBOX-AUTH` and an unreachable host is `E-MAILBOX-DOWN`; both exit `3`, because a wrong password
does not become right on a retry. The check reads the secret from the keyring, so it never appears in
a command line, a shell history or a log.

## Matching the alias

One Gmail inbox receives every spelling: `devine@gmail.com`, `devine+x01@gmail.com` and
`d.e.v.in.e@gmail.com`. The `To:` header keeps the spelling the site used, so `recipient=` matches on
the **exact address**, lowercased:

```python
code = box.wait_for_code(step_started_at, sender="noreply@x.com", recipient="devine+x01@gmail.com")
```

Exact spelling, not the delivery identity, is the point: `devine+x01@` and `devine+x02@` share one
inbox, and matching by identity would hand the first code to whichever account asked first. `To:`,
`Cc:`, `Delivered-To:` and `X-Original-To:` are all read, and the match is case-insensitive.

If a site rewrites the recipient header, leave `recipient` out and match on `sender` and `since`
instead. The reader never guesses.

## Bounds and codes

The wait is the one from [OTP.md](OTP.md): interval, total timeout and attempt count, all enforced,
and the first look is immediate. The errors are separate because the fixes are different:

| Situation | Code | What to do |
| --- | --- | --- |
| Wrong password, or an account password instead of an app password | `E-MAILBOX-AUTH` | create an app password and store it in the keyring |
| Host unreachable, or the folder will not open | `E-MAILBOX-DOWN` | check the network and the host name |
| A code was found but its window closed | `E-OTP-EXPIRED` | ask the site for a new one |
| Nothing arrived inside the bounds | `E-OTP-TIMEOUT` | ask the site to send one again |

Every message is written for a non-technical reader, and none contains the address, the password or
the code. The generated table is in [FAILURES.md](FAILURES.md).

## What the log records

One line per scan, with counts only:

```text
mailbox scan: 3 inspected, 1 code(s)
```

No subject, no body, no address. A subject can carry an address and a body can carry anything, so
neither is logged, and a test asserts that a body string cannot reach a log sink.

## What is not built yet

- Filling the form and handling the site's rejection of a code (#6, #14).

## How it is tested

`tests/test_mailbox.py` injects a fake client through `factory` and never imports a socket. It
covers a plain-text message, an HTML message, a non-UTF-8 body, a message older than the step, the
sender and date in the search criterion, the `max_messages` bound, the read-only selection, login
failure, an unreachable host, teardown, the log-sink rule, and the alias matching. Six more tests
cover `--mailbox-check`: the success line with counts only, the keyring ref it reads, a missing
address, a missing secret with the store hint, a refused login, and an unreachable host.
