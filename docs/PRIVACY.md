# Privacy

The assistant runs on the operator's machine and keeps its state there. There is no server, no
telemetry, no analytics and no account with this project.

## What is stored, and where

| Data | Location | Lifetime |
| --- | --- | --- |
| Run checkpoints (state, step, history) | `.runs/<run_id>/checkpoint.json` | until the operator deletes the run |
| Connection details for a mailbox (host, port, username) | local vault | until revoked |
| Mailbox password or app password | OS keyring, key `consent-signup/<address>` | until revoked |
| CAPTCHA solver API key (only if `captcha.solve = auto`) | OS keyring, key `consent-signup/captcha` | until revoked |
| Redacted JSONL event log | `.runs/<run_id>/events.jsonl` | until the operator deletes the run |

Nothing is written outside the working directory except the keyring entry. A run directory is
created with the owner's permissions and contains no HTML dumps, screenshots or session storage.

## What is deliberately never stored

- Passwords created for the new account (the operator is asked to save them in their password
  manager; the assistant prints them once, masked in logs).
- OTPs, after the step completes.
- Cookies, `auth_token`, `ct0`, `kdt`, session storage, or browser profiles.
- CAPTCHA tokens or solver API keys.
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
