# Testing

The project is testable **before** it is useful. That ordering is deliberate: the audited
repositories all shipped first and became untestable, so their failures show up as screenshots in an
issue titled "full of errors".

## What runs today

```console
$ pytest -q
```

| File | Covers | Style |
| --- | --- | --- |
| `tests/test_state.py` | every permitted and refused transition, checkpoint round trip, checkpoint schema | pure unit |
| `tests/test_redact.py` | OTPs, emails, bearer tokens, `auth_token`/`ct0`, key-shaped strings, idempotence, log filter, recursive mapping | pure unit |
| `tests/test_cli.py` | `--dry-run`, `--report`, exit codes, help text | pure unit + `tmp_path` |

No test opens a socket, launches a browser or reads a real mailbox. CI would fail if one did; see
the fixture policy below.

## Rules for new tests

1. **No live signups in CI.** A test that creates an account, or calls a captcha solver, or hits a
   real inbox does not belong in this repository.
2. **Fixtures, not the internet.** HTML is stored under `tests/fixtures/<page>/<case>.html` and
   parsed offline. A fixture is a small, hand-trimmed page — never a full saved session with
   cookies or tokens in it.
3. **Every fixed bug gets a regression test** named after the behaviour, not the ticket
   (`test_stale_continue_does_not_authorise_next_step`).
4. **Timeouts are asserted, not assumed.** A test for a bounded wait proves it raises within the
   bound using a fake clock, not by sleeping.
5. **Redaction has no "trust me" cases.** If a value is sensitive, there is a test that the value
   does not appear in the output.

## Planned harness (issues #12, #13, #22)

- `tests/fixtures/` — one directory per page, one file per UI variant (locale, A/B layout, error
  state).
- A `FakePage` object implementing the same read/type/click interface as the browser layer, so the
  step logic is testable without a driver.
- A `FakeClock` for bounded-wait tests.
- `pytest -m live`, excluded by default, for the operator's own manual verification. It requires an
  environment variable to be set twice, on purpose.

## CI

`.github/workflows/ci.yml` runs on every push and pull request:

1. `ruff check` and `ruff format --check`
2. `mypy` (strict, `src` only)
3. `pytest` on Python 3.10, 3.11 and 3.12
4. `gitleaks detect --no-git` on the working tree and full history on release tags

A red build is never overridden by a maintainer. If a check is wrong, the check is fixed in its own
pull request with a note in the changelog.

## Manual verification checklist

Before tagging a release, a human runs `--dry-run`, reads the output against
[SPEC.md](../SPEC.md) section 2, and confirms three things by hand:

- the step order matches the document,
- no step can be skipped without an explicit `skipped` record,
- `--report` on a real checkpoint prints no email, code or token.
