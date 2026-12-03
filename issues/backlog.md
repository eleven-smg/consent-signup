# Backlog

Every planned issue, written before it is published. This file is generated from
[`backlog.json`](backlog.json); edit the JSON and run `python tools/backlog.py render`.

Issue numbers here are the intended numbers, and `publish` creates them in order. If a number is
already taken, the title is matched instead, so a re-run never duplicates an issue.

| # | Title | Milestone | Labels |
| --- | --- | --- | --- |
| #1 | Specify the consent gate: what counts as an operator action | M1 — specification and safety | `area/state` `type/design` `priority/p0` `milestone/m1` |
| #2 | Run state machine with guarded transitions and JSON checkpoints | M2 — MVP | `area/state` `type/feature` `milestone/m2` `good first issue` |
| #3 | Threat model for credential handling | M1 — specification and safety | `area/security` `type/design` `priority/p0` `milestone/m1` |
| #4 | Specify the local credential vault | M1 — specification and safety | `area/security` `type/design` `priority/p0` `milestone/m1` |
| #5 | Human-in-the-loop CAPTCHA policy and detection | M1 — specification and safety | `area/browser` `type/design` `priority/p0` `milestone/m1` |
| #6 | Step map UI with manual take-over and safe resume | M2 — MVP | `area/ui` `type/feature` `priority/p0` `milestone/m2` |
| #7 | Failure taxonomy and user-facing messages | M1 — specification and safety | `area/docs` `type/design` `milestone/m1` `good first issue` |
| #8 | Decide and record the automation surface (ADR-0004) | M1 — specification and safety | `area/browser` `type/design` `priority/p0` `milestone/m1` |
| #9 | Locale-independent field and state handling | M3 — hardening and community | `area/browser` `type/bug` `milestone/m3` `help wanted` |
| #10 | Redacting logger for every sink | M2 — MVP | `area/security` `type/feature` `milestone/m2` `good first issue` |
| #11 | Platform compliance checklist and scope statement | M1 — specification and safety | `area/docs` `type/design` `milestone/m1` |
| #12 | Fixture-based test harness with no live signups | M3 — hardening and community | `area/testing` `type/feature` `milestone/m3` `help wanted` |
| #13 | CI pipeline: lint, types, tests, secret scan, dependency audit | M3 — hardening and community | `area/ci` `type/chore` `milestone/m3` `good first issue` |
| #14 | Single tested source of truth for selectors | M2 — MVP | `area/browser` `type/feature` `milestone/m2` |
| #15 | Replace every unbounded wait with a bounded one | M2 — MVP | `area/browser` `type/bug` `priority/p0` `milestone/m2` |
| #16 | Per-run session isolation and clean teardown | M2 — MVP | `area/browser` `type/feature` `milestone/m2` |
| #17 | Email adapter interface and IMAP adapter | M2 — MVP | `area/email` `type/feature` `milestone/m2` |
| #18 | OTP retrieval with expiry and bounded polling | M2 — MVP | `area/email` `type/feature` `milestone/m2` |
| #19 | Dry-run CLI and redacted checkpoint report | M2 — MVP | `area/cli` `type/feature` `milestone/m2` `good first issue` |
| #20 | Redacted JSONL export for run review | M3 — hardening and community | `area/observability` `type/feature` `milestone/m3` |
| #21 | Troubleshooting matrix for setup and first run | M3 — hardening and community | `area/docs` `type/docs` `milestone/m3` `good first issue` |
| #22 | Dev container and reproducible contributor environment | M3 — hardening and community | `area/ci` `type/chore` `milestone/m3` `good first issue` |

---

## #1 — Specify the consent gate: what counts as an operator action

**Milestone:** M1 — specification and safety  
**Labels:** `area/state`, `type/design`, `priority/p0`, `milestone/m1`

## Context

`SPEC.md` §4 says a step may only run when the operator pressed its action in the last 120 seconds, the run is `running`, and the step map shows the step as `active`. That is one sentence covering three separate mechanisms, and nothing yet defines what an "action" is.

Every audited repository fails here. `martynasjo/twitter_accounts_creator` loops forever with no input; `toxtli/twitter-accounts-creator-bot` blocks on `raw_input()` mid-flow; `Hassan-Ahmed-K/X-Account-Creator` runs `headless = True` and still expects a human to clear a captcha.

## Task

Write `docs/CONSENT.md` and refine §4 of `SPEC.md` so that these are answered precisely:

- What produces an action? Keyboard, pointer, a CLI confirmation, an API call?
- What identifies one action from another, so a "Continue" cannot be replayed for the next step?
- How long is an action valid, and why 120 seconds rather than 30 or 600?
- What happens when the window loses focus, or the operator walks away mid-step?
- How is a refusal recorded, so a later reader can tell "declined" from "timed out"?

## Acceptance criteria

- [ ] `docs/CONSENT.md` exists and is linked from `SPEC.md` §4
- [ ] Each rule has a one-line rationale
- [ ] The document names at least three behaviours the assistant must refuse to do
- [ ] `tests/test_state.py` gains cases for the refusal paths the document adds

## Hints

Start from the failure list in `docs/FIELD-NOTES.md`; each row there is a consent failure with a real repository behind it.

## #2 — Run state machine with guarded transitions and JSON checkpoints

**Milestone:** M2 — MVP  
**Labels:** `area/state`, `type/feature`, `milestone/m2`, `good first issue`

## Context

`consent_signup.state` exists in the prototype: `RunState`, a transition table, `Run.transition()`, `advance()`, `to_checkpoint()` and `from_checkpoint()`. `tests/test_state.py` covers the happy path and the refusals.

What it does not have yet is persistence. A checkpoint can be serialised but nothing writes it, and nothing reads one back into a live run.

## Task

Add checkpoint persistence with the constraints from `SPEC.md` §7.

1. Write `.runs/<run_id>/checkpoint.json` atomically after **every** transition (temp file + replace, never truncate-then-write).
2. Load a checkpoint on start, including after a hard kill.
3. Refuse to load an unknown `schema` value — a hard error, not a migration.
4. Keep credentials out of the file, and prove it with a test.

## Acceptance criteria

- [ ] `Run.save(path)` and `Run.load(path)` exist and are typed
- [ ] A test kills the process between transitions and resumes from the last checkpoint
- [ ] A test asserts no password, OTP, cookie or bearer token can reach the file
- [ ] File permissions are owner-only on POSIX
- [ ] `--report` prints the reloaded run unchanged

## Hints

`json.dumps(..., sort_keys=True)` makes the checkpoint diffable, which matters more than it sounds when a contributor is debugging a resume.

## #3 — Threat model for credential handling

**Milestone:** M1 — specification and safety  
**Labels:** `area/security`, `type/design`, `priority/p0`, `milestone/m1`

## Context

Five of the eleven audited repositories ship secrets: a live Twilio SID and auth token, a 2Captcha key in a comment, a 100-entry proxy list, a SOXS5 proxy with inline credentials, and CSV files of real generated accounts with plaintext passwords.

This project will hold mailbox credentials and, briefly, an OTP. That is a smaller surface than most, and it still needs a written model.

## Task

Write `docs/THREAT-MODEL.md` using a simple structure: asset, adversary, entry point, existing control, gap, issue number.

Assets to cover at minimum:

- the operator's mailbox password / app password
- the OTP in transit between inbox and form
- the new account's password before the operator saves it
- the checkpoint directory
- the JSONL log
- the repository history itself

Adversaries to consider: a malicious dependency, a shared machine, a future contributor pasting a log into an issue, and a supply-chain compromise in CI.

## Acceptance criteria

- [ ] Every asset has a control and a named gap
- [ ] Every gap links to an issue in this repository
- [ ] The document states which threats are explicitly accepted
- [ ] `docs/PRIVACY.md` is updated if the model changes what is stored

## Hints

`SECURITY.md` already lists what is out of scope for reports. Keep the two documents consistent; a threat model that contradicts the reporting policy is worse than none.

## #4 — Specify the local credential vault

**Milestone:** M1 — specification and safety  
**Labels:** `area/security`, `type/design`, `priority/p0`, `milestone/m1`

## Context

The prototype has no credential storage. `docs/PRIVACY.md` promises the OS keyring, keyed `consent-signup/<address>`, with nothing written outside the run directory.

That promise needs a design before code, because a vault is the one place where a mistake is unrecoverable.

## Task

Write `docs/VAULT.md` covering:

- Backends in priority order: OS keyring (`keyring`), then an age/`cryptography`-encrypted file with an operator passphrase, then refuse to run. No fourth option, and never plaintext.
- What a record holds: mailbox host, port, username, secret reference. Not the secret itself in any config file.
- How revocation works, and how the operator proves a record is gone.
- Behaviour when the keyring is locked, missing, or shared with another application.
- What happens on a machine with no keyring at all (headless Linux, CI): refuse, with a message that says what to install.

## Acceptance criteria

- [ ] `docs/VAULT.md` exists and is referenced from `PRIVACY.md`
- [ ] An ADR records the backend choice and the rejected alternatives
- [ ] There is a worked example of adding, using and revoking a record
- [ ] The design stores no secret in `.runs/`

## Hints

`keyring` silently falls back to a plaintext backend on some systems. The design must detect and reject that, not trust the library's default.

## #5 — Human-in-the-loop CAPTCHA policy and detection

**Milestone:** M1 — specification and safety  
**Labels:** `area/browser`, `type/design`, `priority/p0`, `milestone/m1`

## Context

ADR-0003 fixes the policy: the operator solves, the assistant waits. What is missing is the operational detail — how a challenge is detected without depending on one frame id, and what the operator is shown while waiting.

Four audited repos inject a token produced by a paid service. Two wait for a hardcoded button class for 300 seconds. One has no handling at all.

## Task

Extend ADR-0003 with an implementation contract:

- Detection signals, in order of reliability: a challenge iframe by role/name, a visible challenge container, a page-level indicator, and finally a timeout that the operator can confirm by eye.
- What the assistant does **not** do: click inside the challenge, scroll it aggressively, reload to dodge it, or retry on the same challenge more than once.
- The UI: a persistent "I've solved it — continue" control, a short explanation, and a link to what the challenge is.
- The state: `paused` with `step: captcha`, and a reason string that survives a restart.

## Acceptance criteria

- [ ] ADR-0003 gains a "Detection" and a "UI" section
- [ ] `docs/SAFETY.md` and the ADR agree word for word on what is forbidden
- [ ] A fixture test proves detection fails safe (treated as "challenge present") when the page is unrecognised
- [ ] No code path contains a solver client, key or endpoint

## Hints

False positives are cheap here: showing "solve this if you see it" when there is no challenge wastes a click. A false negative skips a consent gate.

## #6 — Step map UI with manual take-over and safe resume

**Milestone:** M2 — MVP  
**Labels:** `area/ui`, `type/feature`, `priority/p0`, `milestone/m2`

## Context

No audited repository lets the operator pause mid-flow and finish by hand. That absence is visible in their trackers: the most common issue title across all eleven is a variant of "how do I use this" or "is it working".

## Task

Build the step map: a small window (or terminal view) showing the six steps, their state, and one action per step.

States per step: `pending`, `active`, `waiting`, `done`, `skipped`, `failed`.

Behaviour:

- Only the active step has an enabled action.
- "Take over" switches the run to `takeover` and leaves the browser under the operator's control.
- "Hand back" returns to `running` at the same step, never at the next one.
- A step that times out becomes `waiting`, not `failed`.
- Closing the window pauses the run; it never kills it silently.

## Acceptance criteria

- [ ] The step map renders all six steps from `STEPS`, not a hardcoded list
- [ ] Take-over and hand-back are covered by tests at the state-machine level
- [ ] The active step is reachable by keyboard alone
- [ ] Closing the window produces `paused` plus a checkpoint, verified by test
- [ ] A screen recording or transcript is attached to the PR

## Hints

Keep the view dumb: it renders state and emits intents. All rules stay in `state.py` so they remain testable without a display.

## #7 — Failure taxonomy and user-facing messages

**Milestone:** M1 — specification and safety  
**Labels:** `area/docs`, `type/design`, `milestone/m1`, `good first issue`

## Context

The audited repos surface failure as a stack trace, a silent hang, or a screenshot in an issue. `toxtli` has `time.sleep(9999)` in a live path; `Rasukarusan` returns an undefined variable from `getEmail()`; `Skuxblan` waits 300 seconds on a hardcoded button id.

## Task

Write `docs/FAILURES.md`: a table of every failure the assistant can produce, each with a stable code, a cause, a user-facing sentence, and the recovery action.

Minimum set:

| Code | Meaning |
| --- | --- |
| `E-CONSENT-STALE` | operator action expired |
| `E-CHALLENGE-PRESENT` | a challenge is blocking the step |
| `E-SELECTOR-MOVED` | a required field could not be found |
| `E-MAILBOX-AUTH` | mailbox login rejected |
| `E-OTP-EXPIRED` | code arrived after its window |
| `E-OTP-INVALID` | code rejected by the site |
| `E-SESSION-LOST` | browser or page gone |
| `E-VAULT-LOCKED` | credential store unavailable |

For each: what the operator sees, what the log records (redacted), what the run state becomes, and whether retry is ever allowed.

## Acceptance criteria

- [ ] Every code has a message written for a non-technical reader
- [ ] No message contains a credential, an email address or a code
- [ ] Each code maps to exactly one run state
- [ ] The table is the single source for user-facing strings; code imports it, does not retype it

## Hints

Write the message first and the code second. If the sentence needs a stack trace to make sense, the failure has not been understood yet.

## #8 — Decide and record the automation surface (ADR-0004)

**Milestone:** M1 — specification and safety  
**Labels:** `area/browser`, `type/design`, `priority/p0`, `milestone/m1`

## Context

`docs/adr/0004-automation-surface.md` is **proposed**, not accepted. It recommends headed Playwright with a persistent context per run, and rejects Selenium, CDP attachment to the operator's own browser, and full API reimplementation.

This issue is the review that turns it into a decision.

## Task

1. Run a two-hour spike on each candidate that is still viable: Playwright headed, Selenium 4 headed.
2. Score them on: setup on Windows/macOS/Linux, auto-waiting, ability to keep a window visible, ability to hand control to a human mid-flow, dependency weight, and failure messages.
3. Update the ADR with the results and set the status to `accepted` or write a superseding ADR.

## Acceptance criteria

- [ ] Results table in the ADR, with the version of each tool tested
- [ ] Status line changed, with the date
- [ ] `pyproject.toml` extra matches the decision
- [ ] `docs/TESTING.md` is updated if the choice adds a test dependency

## Hints

"Hand control to a human" is the deciding requirement, not raw speed. A tool that cannot yield the page cleanly fails the consent gate by construction.

## #9 — Locale-independent field and state handling

**Milestone:** M3 — hardening and community  
**Labels:** `area/browser`, `type/bug`, `milestone/m3`, `help wanted`

## Context

`Rasukarusan/twitter-account-generator` matches Japanese visible text (`かわりにメールアドレスを登録する`, `次へ`). `MatrixTM/OutlookGen` hardcodes `Turkey` as the country. `Helios-Archives/Twitch-Account-Creator` clicks "Sign Up" by screen coordinates.

All three break on the first locale change or layout A/B test.

## Task

Define how the assistant identifies a field without reading its label:

1. Preferred: stable attributes (`autocomplete`, `name`, `type`, `data-testid`, ARIA role + accessible name).
2. Fallback: position relative to a landmark that is stable.
3. Last resort: visible text, matched against a small table keyed by locale, and only for a locale the project has tested.

Also specify how the assistant reports "I do not recognise this page" — it must stop, not guess.

## Acceptance criteria

- [ ] A selector registry exists with one entry per field, each with its confidence level
- [ ] Fixture tests cover at least two locales for the signup page
- [ ] An unknown page produces `E-SELECTOR-MOVED`, never a blind click
- [ ] The registry is the only place a selector string appears

## Hints

Depends on #14. If a selector appears twice in the tree, the registry is not doing its job.

## #10 — Redacting logger for every sink

**Milestone:** M2 — MVP  
**Labels:** `area/security`, `type/feature`, `milestone/m2`, `good first issue`

## Context

`consent_signup.redact` exists: patterns for OTPs, emails, bearer tokens, `auth_token`/`ct0` cookies, key-shaped strings, plus `RedactingFilter`, `redact_mapping()` and `install()`. `tests/test_redact.py` covers each class, idempotence and the filter.

What is missing is wiring: nothing in the prototype writes a log file, and there is no test that a checkpoint or an export goes through redaction automatically.

## Task

1. Add a JSONL event log at `.runs/<run_id>/events.jsonl`, every line redacted before write.
2. Make `--report` redact on read as well, not only the log on write (defence in depth).
3. Add a `SensitiveStr` helper that marks a value at construction so a future contributor cannot pass a secret to `print` by accident.
4. Prove it: a test that pipes a real credential shape through every sink and asserts the value is absent from disk.

## Acceptance criteria

- [ ] No handler writes without `RedactingFilter`, enforced by a test that inspects the logger
- [ ] `events.jsonl` is valid JSONL and contains no email, code or token
- [ ] Redaction remains idempotent (existing test must keep passing)
- [ ] A new pattern added for a leak class brings its own test first

## Hints

The current patterns are deliberately blunt. Resist tightening them to avoid false positives; a confusing log line costs minutes, a leaked OTP costs an account.

## #11 — Platform compliance checklist and scope statement

**Milestone:** M1 — specification and safety  
**Labels:** `area/docs`, `type/design`, `milestone/m1`

## Context

`docs/SAFETY.md` states the position: one consenting adult, their own account, visible browser, no bypass. What it does not do is give a contributor a way to check a proposed change against a platform's actual rules, or a reviewer a checklist to apply.

## Task

Write `docs/COMPLIANCE.md`:

- A per-platform row (X, Microsoft, Google, Twitch) with: what the automated signup policy says, what is explicitly not allowed, and what this project does about it.
- A "stop" list: rate limits, device checks, phone verification, identity verification. Each maps to "the assistant pauses and tells the operator", never "the assistant works around it".
- A reviewer checklist: four yes/no questions for any PR that touches the browser layer.

## Acceptance criteria

- [ ] Every claim links to the platform's own page, with the date it was read
- [ ] The checklist is short enough to paste into a PR review
- [ ] `CONTRIBUTING.md` links here from the ground rules
- [ ] No statement claims the project is "compliant" or "approved" by any platform

## Hints

Policies change. Date every quote, and note the review cadence — quarterly is honest.

## #12 — Fixture-based test harness with no live signups

**Milestone:** M3 — hardening and community  
**Labels:** `area/testing`, `type/feature`, `milestone/m3`, `help wanted`

## Context

`docs/TESTING.md` sets the policy: fixtures under `tests/fixtures/<page>/<case>.html`, no live signups in CI, a `FakePage` implementing the same interface as the browser layer, and a `FakeClock` for bounded-wait tests. None of it exists yet.

## Task

1. Create the fixture tree with one real, hand-trimmed page per step — no cookies, no tokens, no session storage.
2. Implement `FakePage` (read, type, click, wait_for, current_url) and make the step logic accept it.
3. Implement `FakeClock` so timeout tests run instantly.
4. Add a `live` pytest marker, excluded by default, gated on two environment variables on purpose.

## Acceptance criteria

- [ ] Steps can be exercised end to end against `FakePage` with no browser installed
- [ ] A bounded-wait test asserts the timeout without sleeping
- [ ] `pytest -m live` is the only way to reach a real page
- [ ] Every fixture is smaller than 200 KB and contains no personal data
- [ ] A fixture-review note in `tests/fixtures/README.md` explains how to sanitise one

## Hints

Trim with the browser devtools "copy outerHTML" on the container element, then delete attributes that identify a session. Check with `grep -i token tests/fixtures` before committing.

## #13 — CI pipeline: lint, types, tests, secret scan, dependency audit

**Milestone:** M3 — hardening and community  
**Labels:** `area/ci`, `type/chore`, `milestone/m3`, `good first issue`

## Context

`.github/workflows/ci.yml` runs `ruff check`, `ruff format --check`, `mypy`, `pytest` on 3.10–3.12, a dry-run smoke test and `gitleaks`. It has not been exercised on a real runner yet, and the dependency audit is missing.

## Task

1. Get the first green run on a pull request — fix whatever the workflow gets wrong.
2. Add `pip-audit` (or `uv audit`) as a separate job with a documented policy for what blocks a merge.
3. Cache properly and keep the whole pipeline under five minutes.
4. Add a status badge to `README.md` and a note in `docs/TESTING.md` describing each job.

## Acceptance criteria

- [ ] All jobs green on a clean clone
- [ ] A deliberately planted fake secret fails the build (then remove it)
- [ ] A failing test fails the build and is visible in the PR checks
- [ ] Total runtime documented in the PR description
- [ ] No third-party action pinned to a floating tag; pin to a commit SHA

## Hints

Pinning to a SHA is the one supply-chain control that costs nothing. `gitleaks-action@v2` is a tag; resolve the commit and pin it.

## #14 — Single tested source of truth for selectors

**Milestone:** M2 — MVP  
**Labels:** `area/browser`, `type/feature`, `milestone/m2`

## Context

Selector strings are scattered through all eleven audited repos, often duplicated, sometimes wrong (`name="verfication_code"` is X's own historic typo, still copied everywhere). When the page moves, nobody knows how many places to fix.

## Task

Create `consent_signup/selectors.py`:

- One dataclass per field: `name`, `strategies` (ordered, each with a kind and a value), `confidence`, `page`, `last_verified`.
- A resolver that tries each strategy in order and reports which one matched.
- A `strict` mode that raises when a field resolves only by its lowest-confidence strategy, so a PR can be blocked on it.
- No string literal selectors anywhere outside this module, enforced by a test that greps the tree.

## Acceptance criteria

- [ ] The registry covers every field in the six-step map
- [ ] Each entry records when it was last verified against a fixture
- [ ] A test fails if a selector string appears in another module
- [ ] `strict` mode is on in CI and off only with an explicit flag

## Hints

Record the fallback that matched in the event log. That single field turns "it broke" into "it fell back to the label, and the label changed".

## #15 — Replace every unbounded wait with a bounded one

**Milestone:** M2 — MVP  
**Labels:** `area/browser`, `type/bug`, `priority/p0`, `milestone/m2`

## Context

From `docs/FIELD-NOTES.md`:

- `toxtli`: `time.sleep(9999)` in a live path, `WebDriverWait(..., 99999)`
- `Skuxblan`: 300-second blind wait on `ms-Button-label label-117#id__0`
- `Hassan`: 300-second wait for a URL change that only ends if a captcha is solved by an extension
- `martynasjo`: `while True` around a signup that no longer exists

## Task

1. Ban bare `sleep()` in `src/` — a test greps for it and fails, with the approved alternative named in the message.
2. Provide `wait_until(predicate, timeout, poll, on_timeout)` that raises a typed error carrying the failure-taxonomy code.
3. Every wait declares a timeout and a reason string. No default of "forever".
4. Document the chosen timeouts and why, in `docs/FAILURES.md` under `E-SESSION-LOST`.

## Acceptance criteria

- [ ] No `sleep(` in `src/` outside the wait implementation
- [ ] A test proves each wait raises within its bound using `FakeClock`
- [ ] Timeout messages say what was being waited for and what to do next
- [ ] The grep test is part of CI, not a pre-commit-only hook

## Hints

A wait that cannot fail is a hang with extra steps. If you cannot name the condition that ends it, you do not yet know what the step is waiting for.

## #16 — Per-run session isolation and clean teardown

**Milestone:** M2 — MVP  
**Labels:** `area/browser`, `type/feature`, `milestone/m2`

## Context

`martynasjo/twitter_accounts_creator` runs `os.system("taskkill /F /im chrome.exe")` before starting, which terminates the operator's own browser. It then clears browsing data through the settings shadow DOM between accounts. Clever, and destructive.

## Task

1. Each run gets its own browser profile directory under `.runs/<run_id>/profile`, created fresh and removed on reset.
2. Never touch a process the assistant did not start. Record the PID at launch and stop only that.
3. Teardown runs on normal exit, on exception, and on Ctrl-C — one code path, tested.
4. A `--keep-profile` flag for debugging, documented with its privacy consequence.

## Acceptance criteria

- [ ] Two sequential runs cannot see each other's cookies (test)
- [ ] Killing the run leaves no orphan browser process (test, Windows and POSIX)
- [ ] No `taskkill`, `pkill` or `killall` anywhere in the tree
- [ ] Profile directory is removed on reset and its absence is asserted
- [ ] `PRIVACY.md` describes exactly what a profile directory contains

## Hints

"Only stop what you started" is the rule that the audited repo broke. Write it in the module docstring so the next contributor reads it before the code.

## #17 — Email adapter interface and IMAP adapter

**Milestone:** M2 — MVP  
**Labels:** `area/email`, `type/feature`, `milestone/m2`

## Context

`Rasukarusan` logs into Yahoo Japan with a stored password and scrapes a webmail list. `Hassan` opens `outlook.com` in a second tab and reads the code out of a listbox, assuming the domain is `hotmail.com`. Both couple mailbox reading to browser automation.

IMAP is smaller, testable and does not need a second tab.

## Task

1. Define `Mailbox` as a protocol: `connect()`, `wait_for_code(sender, since, timeout) -> Code | None`, `close()`.
2. Implement `ImapMailbox` using `imaplib` + `email`, with an app password from the vault (#4).
3. Extract a code from subject or body using the taxonomy in #7; return a typed result, never a bare string.
4. Bound the poll: interval, total timeout, and a maximum number of messages inspected.
5. Refuse to log the message body.

## Acceptance criteria

- [ ] The adapter works against a local `imaplib` fake in tests, no network
- [ ] A code older than the step's start time is ignored (test)
- [ ] A message body never reaches a log sink (test)
- [ ] Auth failure produces `E-MAILBOX-AUTH` with a message a non-technical reader understands
- [ ] Connecting and closing are covered by a teardown test

## Hints

Gmail needs an app password, not the account password. Say that in the error message; it is the single most common support question for tools like this.

## #18 — OTP retrieval with expiry and bounded polling

**Milestone:** M2 — MVP  
**Labels:** `area/email`, `type/feature`, `milestone/m2`

## Context

Every audited repo either hardcodes a sleep before reading the inbox or retries forever. None models the code's lifetime, so a stale code produces a confusing failure that looks like a wrong code.

## Task

1. `Code` carries `value`, `received_at`, `expires_at`, `source`, and a `fresh` property.
2. Polling is bounded in three ways: interval, total duration, and attempts. All three are explicit arguments.
3. If a code is found but already expired, the result is `E-OTP-EXPIRED`, not `E-OTP-INVALID`. The distinction is the whole point.
4. `wait_for_code` returns as soon as a fresh code appears; it does not sleep for the full interval first.
5. The value is masked in every log line and available to the form for exactly one fill.

## Acceptance criteria

- [ ] Expired vs invalid are separate codes with separate messages (test each)
- [ ] Polling respects all three bounds (test with `FakeClock`)
- [ ] A second read of the same value is refused, so a retry cannot replay a consumed code
- [ ] No test sleeps for real time

## Hints

Most sites allow a resend. Model `resend()` as an explicit operator action, not an automatic retry; automatic resends are how a run turns into a rate-limit block.

## #19 — Dry-run CLI and redacted checkpoint report

**Milestone:** M2 — MVP  
**Labels:** `area/cli`, `type/feature`, `milestone/m2`, `good first issue`

## Context

`consent_signup.cli` exists: `--dry-run` prints the step map and a synthetic walk, `--report` loads a checkpoint and prints a redacted summary, `--version` and `--help` are covered by `tests/test_cli.py`.

It is a prototype. It has no `--json` output, no exit-code contract documented for scripts, and no `--strict` mode to fail on an unknown checkpoint field.

## Task

1. Define exit codes: `0` success, `1` run failure, `2` usage or bad input, `3` refused by safety policy.
2. Add `--json` for machine-readable output, redacted like everything else.
3. Add `--strict` so an unknown checkpoint field is an error, not ignored.
4. Document the contract in `docs/CLI.md` with one example per code.

## Acceptance criteria

- [ ] Every exit code has a test
- [ ] `--json` output parses and contains no email, code or token
- [ ] `--dry-run` still launches no browser (asserted by a test that would fail if it tried)
- [ ] `docs/CLI.md` is linked from `README.md`
- [ ] `--help` output fits in 24 lines

## Hints

Exit code `3` is the interesting one: it lets a wrapper script tell "the tool refused" from "the tool broke". That distinction is missing from every audited repo.

## #20 — Redacted JSONL export for run review

**Milestone:** M3 — hardening and community  
**Labels:** `area/observability`, `type/feature`, `milestone/m3`

## Context

A contributor debugging a run currently has two options: read a stack trace, or share a screenshot. Both leak. The audited repos chose screenshots, which is how three of them ended up with credentials in their issue trackers.

## Task

1. `consent-signup export <run_id>` writes `export.jsonl`: one event per line, with `at`, `event`, `step`, `state`, `code`, `detail`.
2. Every string passes `redact_mapping` on the way out **and** the file is re-scanned before the command reports success.
3. A `--since` and `--step` filter, so an export can be small.
4. The command prints a reminder that the file is shareable only after the operator reads it.

## Acceptance criteria

- [ ] Export of a synthetic run containing a fake credential contains no trace of it
- [ ] Re-scan failure aborts with code `3` and names the offending line number
- [ ] Output validates as JSONL (one test parses every line)
- [ ] Documented in `docs/CLI.md` and `docs/PRIVACY.md`

## Hints

The re-scan is not paranoia. It is the only way to catch a new sink added in a future PR that forgot the filter.

## #21 — Troubleshooting matrix for setup and first run

**Milestone:** M3 — hardening and community  
**Labels:** `area/docs`, `type/docs`, `milestone/m3`, `good first issue`

## Context

The most common issue title across the eleven audited repositories is "how do I use this" or "not working". One repo answers it by selling the working version privately. `Krulled/Twitter-Account-Creator` is an empty repository whose description promises a full UI Automator app.

A first contributor should not need to open an issue to install the project.

## Task

Write `docs/TROUBLESHOOTING.md` as a matrix: symptom, likely cause, exact command, expected output.

Cover at minimum:

- `playwright install` missing or the wrong browser build
- keyring locked, missing, or falling back to plaintext
- mailbox auth rejected (app password vs account password)
- a step stuck in `waiting` with no challenge visible
- checkpoint schema mismatch after an upgrade
- proxy set by the environment breaking a local connection

## Acceptance criteria

- [ ] Every row was executed by the author and pasted output matches
- [ ] No row says "reinstall everything"
- [ ] Each row links to the failure code it produces
- [ ] `README.md` links here from setup

## Hints

Write this by breaking your own setup on purpose, one way at a time. A troubleshooting doc written from memory is a guess.

## #22 — Dev container and reproducible contributor environment

**Milestone:** M3 — hardening and community  
**Labels:** `area/ci`, `type/chore`, `milestone/m3`, `good first issue`

## Context

Contributors arrive on Windows, macOS and Linux. The audited repos assume one: a bundled `chromedriver.exe`, a Linux-only `instrumentation.so`, a Selenium standalone JAR at `localhost:4444`, a Tor process on `9150`.

## Task

1. Add `.devcontainer/devcontainer.json` on a Python image with `ruff`, `mypy`, `pytest`, `gh` and Playwright's system dependencies.
2. A `postCreateCommand` that installs the package in editable mode with the dev extra.
3. Document the Codespaces path in `README.md` (two clicks) and the local Docker path.
4. Make sure `pytest -q` and `python -m consent_signup --dry-run` pass inside the container with no host dependencies.

## Acceptance criteria

- [ ] A fresh container runs the test suite green with no manual steps
- [ ] The dry run works inside the container
- [ ] `README.md` has a "Try it without installing anything" section
- [ ] Container image is pinned by digest in the devcontainer file where possible
- [ ] `docs/TESTING.md` notes that CI and the container use the same base image

## Hints

Playwright's browser download is the slow part. Cache it in the image layer, not in `postCreateCommand`, or every rebuild costs four minutes.

