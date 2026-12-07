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
| `tests/test_fixtures.py` | a step end to end over `FakePage`, fixture size and forbidden shapes, the live gate | pure unit |
| `tests/test_captcha.py` | signal order, hidden elements, unknown-page fail-safe, timeout confirmation, pause/restart UI, no provider path | fixture + pure unit |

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

## The harness (#12)

- `tests/fakes.py` holds `FakePage` (the page: URL, field present, control state, what a click
  does) and `PageDriver` (the same `Driver` interface `PlaywrightDriver` implements). The email
  step runs end to end against them with no browser installed.
- `FakeClock` lives in `consent_signup.clock`, not in `tests/`: one clock, used by the code and
  by the tests, so a bounded wait is proven against the clock the code actually reads.
- `pytest -m live` is excluded by default, and now **deselected** rather than skipped:
  `addopts` carries `-m "not live"`, so a plain `pytest` does not even collect a test that can open
  a browser. `pytest -m live` is the only way to select one, and it still needs **two** variables:
  `CONSENT_LIVE_URL` and `CONSENT_LIVE_ACK=i-am-watching`. The second one is typed by a human,
  so a stray export cannot start a browser in CI. `tests/test_live_gate.py` proves both halves by
  collecting the suite in a subprocess: 2 deselected by default, exactly those 2 selected with
  `-m live`, and no offline test swept in.
- A bounded wait is asserted without sleeping: `test_the_timeout_is_asserted_without_sleeping`
  asks the driver for the default 15-second wait, the fake answers at once, and the test fails if
  the call really took five seconds.
- `tests/fixtures/README.md` is the trimming recipe: copy one container's outerHTML, strip
  scripts, values, session attributes and comments, keep the attributes a selector needs, and
  check the size and the forbidden words before committing. A fixture must be under 200 KB;
  `tests/test_fixtures.py` fails the build above that.

The only real captured page is the entry page (`signup-x-entry.json`, attributes only). The CAPTCHA
fixtures are explicitly hand-written detector inputs, not claims about a provider's live markup.
Real hand-trimmed pages for the other five steps still need an operator-authorized live signup, so
they are tracked in #12 and #14 rather than invented.

The browser driver (#6) is not a test dependency. Every test uses a fake page; the `browser`
extra is installed only for a live run. The #8 spike that chose Playwright ran headed on a real
page and is recorded in `docs/adr/0004-automation-surface.md`, not in the suite.

## CI

`.github/workflows/ci.yml` runs on every push and pull request. Four jobs, each with one reason to
exist:

| Job | What it runs | Why it blocks a merge |
| --- | --- | --- |
| `lint` (3.10, 3.11, 3.12) | `ruff check`, `ruff format --check`, `mypy` strict on `src` | Style and types are cheap to fix now and expensive to fix later |
| `test` (3.10, 3.11, 3.12) | `pytest -q --maxfail=1`, then `python -m consent_signup --dry-run` | A test that passes only on one version is not a test; the dry run proves the CLI still starts |
| `devcontainer` | builds `.devcontainer/Dockerfile` and runs `pytest -q` plus the dry run **inside** the image | The documented contributor environment is a claim until CI proves it works with no host step |
| `audit` | `pip-audit -r requirements.audit.txt --strict` over the resolved set | A known vulnerability in a dependency is a real defect, not a warning |
| `secrets` | `gitleaks` over the full history (`fetch-depth: 0`) | One committed credential cannot be un-committed |

### The container is the same base image as CI

`test` runs on a stock GitHub runner; `devcontainer` runs on the image a contributor gets. Both use
the same base (`python:3.12-slim`, pinned by digest), the same extras and the same `pytest` line, so a
green `test` and a green `devcontainer` mean the difference between the two environments has been
measured rather than assumed. The image bakes Chromium in, so the browser layer's dependency is
present without a first-run download; the browser tests themselves stay offline.

Every third-party action is pinned to a commit SHA with the tag in a comment, so a moved tag cannot
change what runs. `.github/dependabot.yml` opens one grouped pull request a week for Python and one
for the actions, so the pins do not rot.

### Proving the secret scan works

A scan nobody has seen fail is a scan nobody can trust. The check was proven on a throwaway branch
(never merged): a file containing a synthetic `ghp_` token failed `secret scan` in 9 seconds, and
the branch was deleted.

Use a synthetic token, not AWS's documentation key: `gitleaks` allowlists
`AKIAIOSFODNN7EXAMPLE` on purpose, so that probe passes and proves nothing. If you add a probe,
remove it and the branch afterwards; a credential in a commit stays in the history.

### The dependency-audit policy

1. A vulnerability **with a published fix** fails the job. Bump the lower bound in `pyproject.toml`
   and merge the fix; do not pin around it.
2. A vulnerability **with no fix** is recorded in the workflow as an `--ignore-vuln <ID>` line with
   the issue number that tracks it, and in the changelog. It is never ignored silently.
3. The audit covers the package plus the `dev`, `secrets`, `profiles` and `totp` extras. The
   `browser` extra is excluded because its Playwright download is the only heavy one; it is covered
   by Dependabot.
4. The audit runs against a frozen requirements file with the project itself removed, so the job
   audits dependencies rather than the package it just built.

A red build is never overridden by a maintainer. If a check is wrong, the check is fixed in its own
pull request with a note in the changelog.

## Manual verification checklist

Before tagging a release, a human runs `--dry-run`, reads the output against
[SPEC.md](../SPEC.md) section 2, and confirms three things by hand:

- the step order matches the document,
- no step can be skipped without an explicit `skipped` record,
- `--report` on a real checkpoint prints no email, code or token.
