# Privacy

The assistant runs on the operator's machine and keeps its state there. There is no server, no
telemetry, no analytics and no account with this project.

## What is stored, and where

| Data | Location | Lifetime |
| --- | --- | --- |
| Run checkpoints (state, step, history, CAPTCHA mode and secret-free solve accounting) | `.runs/<run_id>/checkpoint.json` | until the operator deletes the run |
| CAPTCHA pause (detection source, fixed reason, timeout flag; no page contents) | `<checkpoint>.captcha.json` | removed when the operator continues, or when the run is deleted |
| CAPTCHA switch and budgets (`solve`, `max_solves`, `max_consecutive_failures`; no key) | `data/captcha-settings.json` | until the operator changes or deletes it |
| Onboarding decisions and remembered prompt rules | `<checkpoint>.onboarding.json` | until the operator deletes the run |
| Connection details for a mailbox (host, port, username) | local vault | until revoked |
| Mailbox app password | OS keyring, key `consent-signup/mailbox` | until revoked |
| CAPTCHA solver API key (only if `captcha.solve = auto`) | OS keyring, key `consent-signup/captcha` | until revoked |
| Account record (platform, username, alias, status, health, stage) | `data/accounts.jsonl` | until the operator deletes it |
| Password for a created account | OS keyring, key `consent-signup/accounts/<id>/password` | until revoked |
| Email queue and its history | `data/emails.txt`, `data/emails.state.json` | until the operator deletes them |
| Password pool and its assignment history | `data/passwords.txt`, `data/passwords.state.json` | until the operator deletes them |
| Redacted JSONL event log | `.runs/<run_id>/events.jsonl` | until the operator deletes the run |
| Browser profile: cookies, cache, history, local storage | `.runs/<run_id>/profile`, or `.runs/profiles/<account_id>` | deleted on reset and on exit, unless kept |
| Profile registry: account id, profile directory, proxy label, created/used stamps | `data/identities.state.json` | until the operator deletes it |

Nothing is written outside the working directory except the keyring entry. A run directory is
created with the owner's permissions and contains no HTML dumps and no screenshots.

`consent-browser record` writes one JSON file per settled page: field and control *attributes*,
the classified page state and a structural fingerprint. It never reads an input's `value`, never
stores page text and cuts the query string off the URL, so a capture cannot carry a typed address,
a code or a flow token.

The profile is the one place a cookie lives. There is one profile per run and, for the account
registry, one per account: `.runs/profiles/<account_id>`. Each is created empty, used by that one
account only, and removed on reset and on exit. The removal is checked, not assumed. `--keep-profile`
keeps a run profile for debugging, and then deleting it is the operator's job; a kept profile holds
live session cookies for every account that run touched.

A profile directory is disposable by design. It holds cookies, localStorage, cache, service workers
and whatever files the site writes there — nothing the tool itself needs to keep, because a loss is
recovered by signing in again. The registry that names those directories holds only the account id,
the path, the proxy label and two timestamps: no password, no address, no cookie. Deleting a profile
with `consent-browser profiles reset <account_id>` removes the directory and its registry entry, or
`--all` removes every one. The tool never reads, writes or deletes anything under your own Chrome,
Edge or Firefox data directory, and it never closes a browser it did not start.

`data/accounts.jsonl` is personal data: it names accounts and the addresses they used. It is
append-only, owner-only, and never contains a password or a TOTP secret — only a keyring reference
(`password_ref`) and how the password was chosen (`password_source`). Delete it with
The store itself, the backend order and the proof that a record is gone are in
[VAULT.md](VAULT.md). What each stored item is worth to an attacker, and what is still
missing, is in [THREAT-MODEL.md](THREAT-MODEL.md).

`rm data/accounts.jsonl`; delete one keyring entry with
`python -m keyring del consent-signup accounts/<account_id>/password`. See `docs/ACCOUNTS.md`.

## What is deliberately never stored

- A password or TOTP secret inside a checkpoint, event log, account record, CSV export or the email
  queue. Passwords live only in the OS keyring, addressable by `password_ref`.
- OTPs, after the step completes.
- Cookies, `auth_token`, `ct0`, `kdt` or session storage **outside** `.runs/<run_id>/profile`,
  and any copy of a profile in a checkpoint, an event log, a diagnostics bundle, a CSV export or
  a commit.
- CAPTCHA tokens or solver API keys. An attempt record contains public accounting facts and a
  hash of public frame facts, never the provider response or the token.
- Any copy of a message body beyond the extracted code.

## Redaction

Every string that reaches a log handler, checkpoint or export is passed through
`consent_signup.redact.redact` (see [SPEC.md](../SPEC.md) section 6). The rule is blunt: emails,
6–8 digit codes, bearer tokens, credential cookies and key-shaped strings are replaced with
`[redacted]`.

Tests in `tests/test_redact.py` are written from real leaked values found in the repositories this
project studied. If a new class of secret appears, it gets a failing test first.

## Network

- The assistant talks to the signup site and, if the operator connected one, to their mailbox over
  IMAP. Nothing else.
- The egress health check makes one request to a neutral endpoint, `https://api.country.is/` by
  default, through the route the operator chose. It records the exit IP and country in the run
  checkpoint. The endpoint is configurable, and no other request is made for the check.
- No update checks, no usage pings, no crash reporting endpoint.
- Dependencies are pinned in `pyproject.toml`; CI runs a dependency audit. A dependency that
  downloads and executes code at runtime is rejected on sight — one audited repository installs a
  CRX from a third-party domain on every start.

## Deleting your data

```console
$ rm -rf .runs/
$ python -m keyring del consent-signup you@example.com
```

Uninstalling the package does not touch either location. That is intentional: a tool that deletes
your records silently is worse than one that leaves them.
