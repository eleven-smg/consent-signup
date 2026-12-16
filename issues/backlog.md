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
| #24 | Prelim scope: visible assistant, per-account egress, email and username vaults | M2 — MVP | `area/state` `type/design` `priority/p0` `milestone/m2` |
| #25 | Per-account egress: proxy or VPN with a health check | M2 — MVP | `area/network` `type/feature` `milestone/m2` |
| #26 | Email vault: consume pre-provisioned addresses in order, with durable state | M2 — MVP | `area/vault` `area/email` `type/feature` `milestone/m2` |
| #27 | Read OTP from one Gmail inbox for plus-alias and dot-streak addresses | M2 — MVP | `area/email` `type/feature` `milestone/m2` |
| #28 | Generate Gmail plus-aliases and dot-streaks when the email vault runs out | M2 — MVP | `area/email` `type/feature` `milestone/m2` |
| #29 | Username vault with taken-name skipping and a resumable cursor | M2 — MVP | `area/vault` `area/identity` `type/feature` `milestone/m2` |
| #30 | Generate a username from a base name when the vault is empty | M2 — MVP | `area/identity` `type/feature` `milestone/m2` |
| #32 | Proxy pool allocation: distribute N proxies across M queued accounts | M2 — MVP | `area/network` `type/feature` `milestone/m2` |
| #33 | CAPTCHA solving extension with a persistent toggle | M2 — MVP | `area/browser` `type/feature` `milestone/m2` `priority/p0` |
| #34 | One browser identity per account, beyond Chrome's profile limit | M2 — MVP | `area/browser` `type/feature` `milestone/m2` |
| #37 | Account record: one durable row per account, with credentials referenced not embedded | M2 — MVP | `area/accounts` `area/vault` `type/feature` `priority/p0` `milestone/m2` |
| #38 | Password vault: generate strong passwords, or rotate a supplied pool across accounts | M2 — MVP | `area/accounts` `area/vault` `area/security` `type/feature` `priority/p0` `milestone/m2` |
| #39 | Profile fields: display name, birthdate, bio and avatar from local sources | M2 — MVP | `area/identity` `type/feature` `milestone/m2` |
| #40 | Onboarding step: avatar, bio, topics, follow suggestions, notifications and app prompt | M2 — MVP | `area/ui` `area/browser` `type/feature` `milestone/m2` |
| #41 | Optional TOTP enrolment, off by default and skippable at the prompt | M3 — hardening and community | `area/security` `area/accounts` `type/feature` `milestone/m3` |
| #42 | Already-registered address: detect it and move to the next vault entry | M2 — MVP | `area/email` `area/vault` `type/feature` `milestone/m2` |
| #43 | Unattended headed mode: minimised window, live view, pause on anything that needs a human | M3 — hardening and community | `area/browser` `area/ui` `type/feature` `milestone/m3` |
| #44 | Bounded parallel workers: on/off switch and an operator-set worker count | M3 — hardening and community | `area/state` `area/network` `type/feature` `milestone/m3` |
| #45 | Failure diagnostics: screenshot, DOM snapshot and a redacted log bundle | M3 — hardening and community | `area/observability` `area/testing` `type/feature` `milestone/m3` |
| #46 | Optional Telegram or Discord notifications for run events | M3 — hardening and community | `area/observability` `type/feature` `milestone/m3` |
| #47 | Account visibility check: search ban, suggestion ban, ghost ban, reply deboosting, with a score | M3 — hardening and community | `area/accounts` `area/observability` `type/feature` `milestone/m3` |
| #48 | Warm-up plan after creation: optional, session-wide, operator-sourced follows and likes, range/choices/fixed counts and daily caps | M3 — hardening and community | `area/accounts` `area/identity` `type/feature` `milestone/m3` |
| #61 | xray: read-only account sampler and local store | M2 — MVP | `area/browser` `area/cli` `type/feature` `milestone/m2` |
| #62 | xray: growth report from a saved sample | M2 — MVP | `area/observability` `area/cli` `type/feature` `milestone/m2` |
| #63 | xray: redacted AI brief for virality analysis | M2 — MVP | `area/observability` `area/cli` `type/feature` `milestone/m2` |
| #64 | warm-up planner: a readable day-by-day budget | M2 — MVP | `area/state` `area/cli` `type/feature` `milestone/m2` |
| #65 | warm-up runner: spend the plan, one account at a time | M3 — hardening and community | `area/browser` `area/state` `type/feature` `milestone/m3` |
| #66 | Multi-inbox session picker: choose Gmail inboxes and alias trick per session | M2 — MVP | `area/state` `type/feature` `milestone/m2` |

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

- [x] `docs/CONSENT.md` exists and is linked from `SPEC.md` §4
- [x] Each rule has a one-line rationale
- [x] The document names at least three behaviours the assistant must refuse to do
- [x] `tests/test_state.py` gains cases for the refusal paths the document adds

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

- [x] Every asset has a control and a named gap
- [x] Every gap links to an issue in this repository
- [x] The document states which threats are explicitly accepted
- [x] `docs/PRIVACY.md` is updated if the model changes what is stored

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

- [x] `docs/VAULT.md` exists and is referenced from `PRIVACY.md`
- [x] An ADR records the backend choice and the rejected alternatives
- [x] There is a worked example of adding, using and revoking a record
- [x] The design stores no secret in `.runs/`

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

- [x] ADR-0005 gains "Detection" and "UI" sections; superseded ADR-0003 links to them
- [x] `docs/SAFETY.md` and the ADR agree word for word on what is forbidden
- [x] A fixture test proves detection fails safe (treated as `challenge-present`) when the page is unrecognised
- [x] No code path contains a solver client, key or endpoint

## Hints

False positives are cheap here: showing "solve this if you see it" when there is no challenge wastes a click. A false negative skips a consent gate.

## Policy change (2026-12-03)

ADR-0003 has been superseded by [ADR-0005](../blob/main/docs/adr/0005-captcha-solving-extension.md).
The assistant may now solve a challenge itself, but only while `captcha.solve = auto` is switched
on — a saved setting that stays until turned off — with a version-pinned extension, a key from the
vault, a solve budget and a consecutive-failure limit.

What still holds, and is what this issue is mostly about:

- detection must fail **safe** — an unrecognised page is treated as "challenge present", never
  skipped;
- the operator must always see which step is blocked and why;
- `off` and `manual` remain first-class modes with no key and no network call.

The implementation of the `auto` path is #33. This issue remains the policy, detection and UI
contract that all three modes share.


## Implementation landed (2026-12-06)

`consent_signup.browser.captcha` implements the shared detector in reliability order: visible
frame, visible container, page indicator, then a bounded timeout requiring visual confirmation.
`consent-browser captcha OBSERVATION.json` returns `challenge-present` or `clear` offline; an
unknown page is always `challenge-present`. The visible email driver uses the same observation
before typing, and the rehearsal treats an unknown page as a fail-safe challenge pause.

The terminal map gains `captcha [frame|container|page|timeout]` and `solved`, the terminal form of
**I've solved it — continue**. Detection pauses at `captcha`; the source and fixed reason are saved
atomically as `<checkpoint>.captcha.json`, survive restart, appear in `--report`, and are removed
only after the operator continues. Neither plain `resume` nor `enter` can bypass the control. The checkpoint schema
is unchanged.

ADR-0005 now carries the Detection and UI contract, ADR-0003 links to it as the historical
document, and `docs/SAFETY.md` repeats the four forbidden behaviours word for word. Tests prove the
unknown-page fixture, signal precedence, hidden-element handling, timeout confirmation, restart
recovery, CLI exits, report output, and the absence of a provider client, key or network import.

Honest live limit: no real provider challenge was available during an operator-authorized run.
The semantic DOM adapter is implemented and fixture-tested, but a real challenge detection check
remains unverified. No CAPTCHA selector is marked verified, and automatic solving stays in #33.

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

- [x] The step map renders all six steps from `STEPS`, not a hardcoded list
- [x] Take-over and hand-back are covered by tests at the state-machine level
- [x] The active step is reachable by keyboard alone
- [x] Closing the window produces `paused` plus a checkpoint, verified by test
- [x] A screen recording or transcript is attached to the PR

## Hints

Keep the view dumb: it renders state and emits intents. All rules stay in `state.py` so they remain testable without a display.

## Refined requirements (2026-12-03)

The operator asked for the map to be the primary control surface, not a status display. Concretely:

1. **A visible map at all times.** Every step the tool is taking is listed, with its current state,
   so the operator can see where it is without reading a log.
2. **A take-over button on every row.** Automation continues on its own until one is pressed. The
   button is available on the step that is running, and on the next step before it starts.
3. **Take-over is per step, not per run.** The operator does the stuck part (identity or face
   verification, a challenge, a confirmation email) and marks that row done. The rest of the run is
   unaffected.
4. **`Continue automation` resumes at the next step.** It must never repeat a step the operator just
   completed, and it must not skip a step that has not run.
5. **Start at any step.** After a crash, or when the operator wants to begin mid-flow, a step can be
   marked as the entry point. The checkpoint records which step was entered and which was skipped.
6. **A stuck step never hangs.** It becomes `stuck` with a reason and a code from `docs/FAILURES.md`
   (#7), and the take-over button becomes the primary action.
7. **The map and the engine share one state object.** A button cannot move the run to a step the
   state machine would refuse; the map renders `Run.state`, it does not keep its own copy.

Acceptance for these is in addition to the list above:

- [ ] Every row has a take-over control, including rows that have not started
- [ ] `Continue automation` after a take-over starts at the next step (test)
- [ ] Entering at an arbitrary step is recorded in the checkpoint history (test)
- [ ] A `stuck` step offers take-over and never retries in a loop
- [ ] Keyboard-only operation covers take-over and continue

## Offline half landed (2026-12-05)

`consent_signup.browser` now names a page state from a URL, a title and visible text
(`challenge`, `checkpoint`, `rate-limited`, `verify-code`, `signup-form`, `profile-form`,
`login-form`, `logged-in`, `logged-out`, `unknown`), and `consent-browser rehearse` walks the six
steps against a scripted page sequence: a take-over pauses at the step, the next observation must
show it cleared, and a second challenge at the same step stops the walk instead of retrying.
`consent-browser steps` prints the map. `drive` now runs the email step (see below).

The terminal control surface also works: `consent-signup --map` renders the six rows, and
`takeover`, `handback` (same step), `continue` (next step), `skip`, `enter <step>` and
`stuck [reason]` all move `Run` and land in the checkpoint history. `quit` and end-of-input pause
and save. See `docs/STEPMAP.md`.

Still open here: the visible window, per-row buttons, keyboard-only focus, and the live driver that
produces the page signals. See `docs/BROWSER.md`.

## Visible driver landed (2026-12-06)

`consent-browser drive` now opens one headed Playwright window and runs the email step for real: it
waits for `input[name="username_or_email"]`, fills it, and stops before submit unless `--submit`
carries a fresh consent action. The enabled check requires the visible "Continue" text to sit inside
a `<button>`; X renders the disabled control as a styled `div` and swaps in a real button once the
field has a value. Two visible matches raise `E-SELECTOR-MOVED`. A challenge, a missing field or a
control that never enables is a `waiting` result that exits `3`, not an exception.

Live smoke on 2026-12-06 (system Chrome 158.0.8127.108): `page signup-form`, `control: enabled`,
`submitted: no`. The page classifier also learned the 2026 onboarding markers so the entry page is
named `signup-form` instead of `unknown`.

Still open here: the in-window step map, per-row take-over buttons, keyboard-only focus, the other
five steps (their selectors are #14), and the screen recording. The terminal map remains the control
surface until the window lands.

## The window landed (2026-12-07)

`consent-signup --map-window` opens a real Tk window over the same `StepMap` the terminal uses. Two
thin shells: `stepwindow` draws, `stepview` decides, `StepMap` rules. No take-over rule is written
twice.

- **Six rows from `STEPS`**, with the buttons the selected row offers and a transcript. Only the
  selected row is actionable, and the selection follows the run, so `continue` brings the next row's
  buttons on screen without the operator hunting for them.
- **Buttons match the state**: active offers Take over and Skip; after a take-over, Hand back and
  Continue (not `skip`, which the map would refuse); paused, Resume; a CAPTCHA pause, **I've solved
  it - continue**; pending, Go to step. Global: Start, Save checkpoint, Close and pause.
- **Keyboard alone**: arrows, Tab, Shift-Tab, Home/End, Enter for the row's first button,
  `t`/`h`/`c`/`s` for the terminal words, Escape to close.
- **Close pauses and saves** through the same `finish()` as `quit`.
- **No display is a typed refusal**: exit 3 with `E-UI-NO-TOOLKIT`, pointing at `--map`. Tkinter is
  imported only inside `open_window`, proven by importing the module in a subprocess and asserting
  `tkinter` is not in `sys.modules`.

## Evidence

- `tests/test_stepview.py`: 26 tests with no display - buttons per state, only the selected row
  actionable, selection following the run, keyboard navigation, close pausing exactly once, close
  being the same decision as `quit`, and a resumed paused row offering Resume.
- `tests/test_stepwindow.py`: 13 tests against **real Tk widgets**, built withdrawn so nothing
  flashes on screen: every step from `STEPS` drawn, a real `invoke()` on Take over, buttons
  following the run, keyboard events moving the selection and acting, the transcript, and the close
  handler saving a `paused` checkpoint before destroying the widgets. They skip where there is no Tk
  or no display.
- Transcript of a real driven window: `docs/tour/window-transcript.txt`.
- Full suite: 1064 passed, 4 skipped, 2 deselected. `ruff`, `ruff format --check`, `mypy --strict`
  clean on 59 modules.

## Still open

- **Screen recording.** The window keeps a transcript; capturing video is not built.
- **Wiring to the live browser driver.** The window moves the run state, not a page. That belongs
  with #14 and the remaining five steps.
- The window was verified as widgets, not watched by a human. A short human look at the real window
  is still worth doing when an operator is present.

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

- [x] Every code has a message written for a non-technical reader
- [x] No message contains a credential, an email address or a code
- [x] Each code maps to exactly one run state
- [x] The table is the single source for user-facing strings; code imports it, does not retype it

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

- [x] Results table in the ADR, with the version of each tool tested
- [x] Status line changed, with the date
- [x] `pyproject.toml` extra matches the decision
- [x] `docs/TESTING.md` is updated if the choice adds a test dependency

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

- [x] A selector registry exists with one entry per field, each with its confidence level
- [x] Fixture tests cover at least two locales for the signup page
- [x] An unknown page produces `E-SELECTOR-MOVED`, never a blind click
- [x] The registry is the only place a selector string appears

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

- [x] Every claim links to the platform's own page, with the date it was read
- [x] The checklist is short enough to paste into a PR review
- [x] `CONTRIBUTING.md` links here from the ground rules
- [x] No statement claims the project is "compliant" or "approved" by any platform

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

- [x] Steps can be exercised end to end against `FakePage` with no browser installed
- [x] A bounded-wait test asserts the timeout without sleeping
- [x] `pytest -m live` is the only way to reach a real page
- [x] Every fixture is smaller than 200 KB and contains no personal data
- [x] A fixture-review note in `tests/fixtures/README.md` explains how to sanitise one

## Hints

Trim with the browser devtools "copy outerHTML" on the container element, then delete attributes that identify a session. Check with `grep -i token tests/fixtures` before committing.

## All five acceptance rows met (2026-12-07)

| Row | Where it is proven |
| --- | --- |
| Steps end to end against `FakePage`, no browser | `tests/test_fixtures.py::test_the_email_step_runs_end_to_end_with_no_browser` and the submit/consent variant |
| A bounded wait without sleeping | `tests/test_driver.py::test_the_timeout_is_asserted_without_sleeping`: the 15 s wait is answered at once by the fake and the test fails if the call really took 5 s |
| `pytest -m live` is the only way to a real page | `addopts = -m "not live"` deselects the live tests; `tests/test_live_gate.py` collects the suite in a subprocess and asserts 2 deselected by default, exactly those 2 with `-m live`, and no offline test swept in |
| Fixtures under 200 KB, no personal data | `tests/test_fixtures.py::test_every_fixture_is_small_and_carries_no_session_data` |
| A sanitising recipe | `tests/fixtures/README.md`, now also naming `-m live` |

The two live tests (`test_the_live_page_is_reachable_only_behind_the_gate`,
`test_two_persistent_contexts_do_not_share_cookies`) still need `CONSENT_LIVE_URL` and
`CONSENT_LIVE_ACK=i-am-watching`; selecting them is not enough to run one.

Suite line is now `1025 passed, 4 skipped, 2 deselected` (1031 tests in the tree). `ruff`,
`ruff format --check` and `mypy --strict` are clean on 57 modules.

## Still open

Task item 1 asks for **one real, hand-trimmed page per step**. Only the entry page has been captured
(`signup-x-entry.json`, attributes only); the CAPTCHA fixtures are hand-written detector inputs, not
claims about live provider markup. The other steps need the operator-authorized live signup, so this
issue stays open for that and is tracked with #14. The acceptance criteria above are met; the
fixture *inventory* is not complete, and `tests/fixtures/README.md` says so in its "Still missing"
section.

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

- [x] All jobs green on a clean clone
- [x] A deliberately planted fake secret fails the build (then remove it)
- [x] A failing test fails the build and is visible in the PR checks
- [x] Total runtime documented in the PR description
- [x] No third-party action pinned to a floating tag; pin to a commit SHA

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

- [x] The registry covers every field in the six-step map
- [x] Each entry records when it was last verified against a fixture
- [x] A test fails if a selector string appears in another module
- [x] `strict` mode is on in CI and off only with an explicit flag

## Hints

Record the fallback that matched in the event log. That single field turns "it broke" into "it fell back to the label, and the label changed".

## First registry landed (2026-12-05)

`src/consent_signup/browser/selectors.py` is now the single checklist: 15 entries covering all six
steps, each with a step, a name, a kind, a description and an explicit `verified` flag. Every entry
starts unset and unverified; a selector cannot claim verification without a value, and
`require_ready(step)` refuses a live driver until the whole step is recorded. `consent-browser steps`
prints the list and the ready count.

Still open here: recording the values on a live page, the ordered fallback strategies, the resolver
that reports which strategy matched, the strict mode, and the grep test that keeps selector strings
out of every other module.

## Live evidence for the entry step (2026-12-07)

A recorder now exists so a live pass produces facts instead of guesses: `consent-browser record`
opens one headed window, types and clicks nothing, and writes one JSON file per settled page with
every input and control plus the CSS candidates in the resolver's order (`data-testid`, `name`,
`autocomplete`, then a visible label). It never reads an input's `value`, never stores page text
and cuts the query string off the URL, so a capture is safe to commit. A page must agree with
itself for two reads before it is saved, so a half-drawn form is never recorded, and a generated
`id` is recorded but never proposed.

What the live run showed:

- the flow now lands on `https://x.com/i/jf/onboarding/web`, not `/i/flow/signup`;
- the only visible field is `input[name="username_or_email"]` (autocomplete `username webauthn`,
  label `Email or username`) - the value the registry already carries, now confirmed twice;
- `input[name="password"]` exists in the DOM but is hidden until the address is submitted, so a
  driver that waits for it on the first screen would hang;
- the social buttons render in the operator's locale (for example `Weiter mit Google`) while the
  field label stays English, which is why a label is never the first strategy.

Still open here: the remaining 13 selectors, the ordered fallback strategies, the resolver's
`strict` mode and the grep test that keeps selector strings out of every other module.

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

- [x] No `sleep(` in `src/` outside the wait implementation
- [x] A test proves each wait raises within its bound using `FakeClock`
- [x] Timeout messages say what was being waited for and what to do next
- [x] The grep test is part of CI, not a pre-commit-only hook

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

- [x] Two sequential runs cannot see each other's cookies (test)
- [x] Killing the run leaves no orphan browser process (test, Windows and Linux; macOS gap documented)
- [x] No `taskkill`, `pkill` or `killall` anywhere in the tree
- [x] Profile directory is removed on reset and its absence is asserted
- [x] `PRIVACY.md` describes exactly what a profile directory contains

## Hints

"Only stop what you started" is the rule that the audited repo broke. Write it in the module docstring so the next contributor reads it before the code.

## Containment landed (2026-12-07)

`session.spawn` now contains the child so it cannot outlive this process:

- **Windows**: a job object with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`. The handle is deliberately
  never closed; Windows closes it when the tool ends, including a hard kill, and the job kills every
  process the browser spawned.
- **Linux**: `PR_SET_PDEATHSIG` before `exec`, so the kernel kills the child when its parent dies.
- **macOS**: no parent-death primitive exists, so a hard kill can leave the window running; that gap
  is stated in `SAFETY.md`, not hidden.

## Evidence

- `tests/test_session.py` has 30 passed, 1 skipped (POSIX permission bits). Two new tests use real
  processes:
  - `stop` ends the recorded child.
  - A helper launches a child through the same `spawn`, is killed outright, and the child must
    disappear within 20 seconds.
- The negative control was run by hand: a plain `Popen` under the same kill leaves the grandchild
  **alive**, proving the test measures containment and not luck.
- Full suite: 1021 passed, 6 skipped. `ruff`, `ruff format --check`, `mypy --strict` clean on 57
  modules.
- Docs: `docs/SESSION.md`, `docs/FEATURE-GUIDE.md`, `docs/SAFETY.md`, `CHANGELOG.md`, tour section
  27 counts.

Issue closes: every acceptance row is now ticked.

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

- [x] The adapter works against a local `imaplib` fake in tests, no network
- [x] A code older than the step's start time is ignored (test)
- [x] A message body never reaches a log sink (test)
- [x] Auth failure produces `E-MAILBOX-AUTH` with a message a non-technical reader understands
- [x] Connecting and closing are covered by a teardown test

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

- [x] Expired vs invalid are separate codes with separate messages (test each)
- [x] Polling respects all three bounds (test with `FakeClock`)
- [x] A second read of the same value is refused, so a retry cannot replay a consumed code
- [x] No test sleeps for real time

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

- [x] Every row was executed by the author and pasted output matches
- [x] No row says "reinstall everything"
- [x] Each row links to the failure code it produces
- [x] `README.md` links here from setup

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

- [x] A fresh container runs the test suite green with no manual steps
- [x] The dry run works inside the container
- [x] `README.md` has a "Try it without installing anything" section
- [x] Container image is pinned by digest in the devcontainer file where possible
- [x] `docs/TESTING.md` notes that CI and the container use the same base image

## Hints

Playwright's browser download is the slow part. Cache it in the image layer, not in `postCreateCommand`, or every rebuild costs four minutes.

## Landed (2026-12-07)

`.devcontainer/Dockerfile` builds on `python:3.12-slim` pinned by digest
(`sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`), installs the package
editable with `.[dev,browser]`, and bakes Playwright's Chromium, its headless shell and the system
libraries into the image layer, so a rebuild does not re-download them. `.dockerignore` keeps `.git`,
`.runs`, `data` and the caches out of the build context.

`.devcontainer/devcontainer.json` uses context `..`, re-links the editable install in
`postCreateCommand`, runs `--dry-run` on attach, and preconfigures ruff, mypy and pytest.

A new `devcontainer` CI job is the proof rather than the description: it runs `docker build`, then
`docker run --rm consent-signup:dev pytest -q --maxfail=1`, then
`docker run --rm consent-signup:dev python -m consent_signup --dry-run`, with no host step in
between. First green run: workflow 47730946470, job 1m42s, exit 0.

Docker is not installed on this workstation, so the Codespaces allowance was not needed: the job
verifies the same image on every pull request, for every contributor, instead of on one machine.

## #24 — Prelim scope: visible assistant, per-account egress, email and username vaults

**Milestone:** M2 — MVP  
**Labels:** `area/state`, `type/design`, `priority/p0`, `milestone/m2`

## Context

The preliminary submission needs one demonstrable flow, end to end:

> a visible run that pauses for the operator, creates one account at a time using an address from
> a vault (or a Gmail alias), picks a username from a vault (or generates one from a base name),
> and exits through the egress the operator chose.

This issue is the map. Each row below is a separate issue; this one closes when all of them do.

| Feature | Issue |
| --- | --- |
| Operator watches, can take over at any step | #6 (and the consent gate, #1) |
| Proxy or VPN chosen per account, with a health check | #25 |
| Email vault: pre-provisioned addresses consumed in order | #26 |
| One Gmail inbox, alias-aware OTP reader, no re-login | #27 |
| Plus-alias / dot-streak generation when the vault is empty | #28 |
| Username vault: taken names are skipped, cursor resumes | #29 |
| Username generation from a base name when the vault is empty | #30 |

## Definition of done

- [ ] All seven issues above closed
- [ ] A recorded run: vault file -> address chosen -> code read from one Gmail inbox -> username
      chosen -> account row written
- [ ] No step runs without a fresh operator action (#1)
- [ ] One account at a time; the queue is explicit and inspectable (#26)
- [ ] The egress used is recorded per run and never changed mid-run (#25)
- [ ] Exhausting either vault degrades to generation, never to a crash (#28, #30)

## Scope note

Every feature here assumes the operator owns the mailbox, the addresses and the accounts, and is
watching the run. The vaults are an explicit queue, not a bulk farm: `docs/SAFETY.md` still rules
out headless operation, CAPTCHA solvers, and rotating proxy pools for ban evasion.

## Hints

`SPEC.md` §2 gains a sentence per vault when #26 and #29 land. Keep the step map unchanged: a vault
only changes *where a value comes from*, never *whether the operator consented*.

### Added 2026-12-03

| Feature | Issue |
| --- | --- |
| Proxy allocation across a queue (toggle, N proxies for M accounts) | #32 |
| CAPTCHA solving extension, saved toggle until switched off, budgeted | #33 |
| One browser identity per account, beyond Chrome's profile limit | #34 |
| Per-step take-over, continue automation, start at any step | #6 (refined) |

Definition of done gains: a queue of three accounts runs end to end on one proxy, one alias, one
Gmail inbox, and the operator takes over exactly one step in the middle without breaking the run.

### Added 2026-12-04

| Feature | Issue |
| --- | --- |
| Account record with a credential reference | #37 |
| Password generation and optional pool rotation | #38 |
| Profile fields from local sources | #39 |
| Onboarding sub-steps, each skippable | #40 |
| Optional TOTP enrolment, skippable | #41 |
| Already-registered address rotation | #42 |
| Unattended headed mode with a live view | #43 |
| Bounded parallel workers | #44 |
| Failure diagnostics bundle | #45 |
| Telegram or Discord notifications | #46 |
| Account visibility check and score | #47 |
| Warm-up plan with operator-sourced targets and caps | #48 |

Definition of done gains: one account created end to end, recorded with a credential reference,
profile complete, health checked, and a warm-up stage queued — with every optional step either
completed or explicitly skipped.

## #25 — Per-account egress: proxy or VPN with a health check

**Milestone:** M2 — MVP  
**Labels:** `area/network`, `type/feature`, `milestone/m2`

## Context

The audited repositories handle proxies badly in four different ways: a committed 100-entry proxy
list (`Hassan-Ahmed-K/X-Account-Creator`), a SOCKS5 URL with the password inline
(`ai-to-ai/Auto-Gmail-Creator`), a pool that deletes entries on failure with no report
(`MatrixTM/OutlookGen`), and a `--proxy-server` flag with no verification at all.

The requirement is simpler: the operator chooses the egress for a run, the tool proves it works
before typing anything, and the run records which egress it used.

## Task

1. Config shape:

   ```json
   { "egress": { "mode": "direct" } }
   { "egress": { "mode": "proxy", "proxy": "http://user:pass@host:port" } }
   { "egress": { "mode": "vpn" } }
   ```

   Proxy credentials come from the vault (#4) and are never written to `config.json`, a checkpoint
   or a log.

2. Health check before the first step: request a neutral endpoint through the chosen egress,
   record the observed exit IP and country, and refuse with `E-EGRESS-DOWN` if the request fails or
   the IP is the same as the direct route while a proxy was requested.

3. Playwright gets the proxy at context level. The tool never changes system proxy settings, never
   edits `netsh`/`iptables`, and never starts, stops or reconfigures a VPN service.

4. `vpn` mode only *detects* an active tunnel (a route check, not a service call). If none is up,
   refuse with `E-NETWORK-NO-TUNNEL` and say which interface it expected. It does not offer to
   start one.

5. Checkpoint records `egress.mode` and a redacted endpoint label; it never records credentials.

## Acceptance criteria

- [ ] A dead proxy fails before any page is opened (test with a closed port)
- [ ] A proxy that silently falls back to the direct route is detected and refused
- [ ] No proxy credential appears in a log, checkpoint or event (test)
- [ ] VPN mode never shells out to start or stop anything (test greps the module)
- [ ] Switching egress mid-run is impossible; the value is fixed at run start (test)
- [ ] `docs/SAFETY.md` and `docs/PRIVACY.md` describe what the health check observes

## Hints

Proxy auth in a URL is the single most common way a credential reaches a log line. Store host,
port and username in config; keep the password reference in the vault.

A rotating pool is explicitly out of scope (`docs/SAFETY.md`). This issue is one egress per run,
chosen by a human.

## #26 — Email vault: consume pre-provisioned addresses in order, with durable state

**Milestone:** M2 — MVP  
**Labels:** `area/vault`, `area/email`, `type/feature`, `milestone/m2`

## Context

The operator already has a set of addresses ready: plus-aliases and dot-streaks that all deliver
to one Gmail inbox. Today there is no queue — every audited tool either hardcodes one address or
logs into a fresh mailbox per account.

## Task

1. Source file `data/emails.txt`, read-only, one address per line, `#` comments and blank lines
   ignored. The operator edits this file; the tool never rewrites it.

2. State sidecar `data/emails.state.json`:

   ```json
   { "devine+x01@gmail.com": { "status": "used", "account": "x02", "at": "2026-12-03T10:00:00Z" } }
   ```

   `status` is one of `available`, `reserved`, `used`, `failed`. `reserved` carries an expiry
   (10 minutes) so a crashed run does not burn an address forever.

3. Selection: first `available` (or expired `reserved`) entry in file order. Reserve it before the
   signup step, mark `used` only after the account exists.

4. Normalisation: lowercase, trim, validate syntax. Dedupe **by spelling**, not by mailbox —
   `devine+x01@` and `devine+x02@` are the same inbox and different addresses, and collapsing
   them would permit one account per Gmail. The delivery identity (`a.b+c@` == `ab+c@`) is used
   only to match an incoming message to the address that was used, as specified in #27.

5. Exhaustion is not an error: emit `E-VAULT-EMAIL-EMPTY` as an event and hand off to #28.

## Acceptance criteria

- [ ] The source file is byte-identical after a run (test)
- [ ] Two concurrent runs cannot reserve the same address (test with a lock file)
- [ ] A crash during `reserved` returns the address to the pool after the expiry (test with a fake clock)
- [ ] Spelling is the queue key, the delivery identity is the matching key, and the rule is
      documented in `docs/VAULTS.md`
- [ ] No password or credential is stored in either file
- [ ] `--vault` shows which address a run used, masked (first character and domain only)

## Hints

Keep the queue dumb and the state explicit. A JSON sidecar that a human can read and edit beats a
SQLite file nobody opens, at this size.

Gmail's own rules are the reference for #28: dots are ignored entirely; everything after `+` is a
tag. Write that down once, in `docs/VAULTS.md`, and link both issues to it.

## Refinement (2026-12-03)

The first draft deduped by mailbox, which is wrong for an alias queue: two spellings of one Gmail
are exactly what we want to produce, and collapsing them would allow one account per inbox. The
queue key is the spelling; the delivery identity is kept for message matching in #27. Implemented in
#36 with `docs/VAULTS.md` explaining the rule.

## #27 — Read OTP from one Gmail inbox for plus-alias and dot-streak addresses

**Milestone:** M2 — MVP  
**Labels:** `area/email`, `type/feature`, `milestone/m2`

## Context

The requirement: **one** Gmail account, connected once, and every alias on it delivers to that one
inbox. No logout, no per-account login, no browser tab reading webmail.

`Rasukarusan/twitter-account-generator` logs into Yahoo Japan in a second tab and scrapes
`.list-view-item` rows. `Hassan-Ahmed-K/X-Account-Creator` opens `outlook.com` and reads a
`div[role="listbox"]`. Both break when the mailbox UI changes. IMAP does not.

## Task

Implement the Gmail implementation of the `Mailbox` protocol from #17:

1. Connect to `imap.gmail.com:993` with TLS and a Gmail **app password** from the vault (#4).
   One connection per run, reused across accounts. Never the account password.

2. Search `[Gmail]/All Mail` — not just INBOX — so a message filed by a filter or moved to Spam is
   still found.

3. Match by the address that was used, exactly: check `Delivered-To` and `To` for the full address
   (`devine+x01@gmail.com`), not a substring and not the bare local part. A code sent to a
   different alias must never be accepted.

4. Fetch with `BODY.PEEK[]` so the operator's inbox is not marked read.

5. Extract a 6–8 digit code from subject or body, preferring the newest message received after the
   step started. Return the typed `Code` from #18 with `expires_at`.

6. After a successful fill, mark the address `used` in the email vault (#26).

## Acceptance criteria

- [x] Fake-IMAP tests cover: alias mismatch, code too old, no code yet, two messages for two aliases
      in the same poll
- [x] A message for `devine+x02@` is never returned while verifying `devine+x01@` (test)
- [x] Messages are not marked read (assert `PEEK` is used)
- [x] Auth failure yields `E-MAILBOX-AUTH` with a message mentioning app passwords
- [x] Poll is bounded per #18; no test sleeps for real time
- [x] The message body never reaches a log sink (test)

## Hints

Gmail keeps the alias in `Delivered-To` even when a filter rewrites `To`. Check both headers; accept
if either matches.

One connection, many aliases, is the whole point. Do not open a second connection per account.

## #28 — Generate Gmail plus-aliases and dot-streaks when the email vault runs out

**Milestone:** M2 — MVP  
**Labels:** `area/email`, `type/feature`, `milestone/m2`

## Context

When `data/emails.txt` is empty or exhausted (#26), the tool must keep working without a second
mailbox. Gmail gives two levers on one address:

- **plus tag** — `devine+x01@gmail.com` (everything after `+` is ignored for delivery)
- **dot streak** — `de.vine@gmail.com`, `d.e.v.i.n.e@gmail.com` (dots are ignored entirely)

Both deliver to the same inbox, which is why #27 can read every code from one connection.

## Task

1. Config: `email_base` — the connected Gmail address. Refuse to generate if it is not the address
   connected in #27; a generated alias for a mailbox we cannot read is a dead end.

2. Strategy order, deterministic before random:
   - `base + "+" + tag`, where `tag` is a short, collision-free token (run counter plus base36
     time slice)
   - dot insertions in the local part, generated by walking positions, never leading, trailing or
     doubled
   - both together, only after the first two are exhausted

3. Validate every candidate against Gmail's rules: local part ≤ 64 chars, no leading/trailing dot,
   no `..`, tag characters limited to `[a-z0-9]`.

4. Reject a candidate whose normalised form already appears in the vault state (#26). Bounded
   attempts (default 50), then stop with `E-VAULT-EMAIL-EXHAUSTED` and a message that says how many
   were tried.

5. Record generated addresses in the same state file, with `"source": "generated"`, so a later run
   does not repeat them.

## Acceptance criteria

- [x] Deterministic tag generation is reproducible in a test (same inputs, same tag)
- [x] Dot variants never produce an invalid address (property test over 1,000 candidates)
- [x] No candidate duplicates an existing or used address after normalisation (test)
- [x] Generation stops at the attempt bound with a clear code and count
- [x] Generated addresses are readable by the reader in #27 (integration test with fake IMAP)
- [x] `docs/VAULTS.md` explains both levers with examples

## Hints

Do not use random hex for the tag: a collision across runs is invisible until an account exists and
its code cannot be told apart from the previous one's. Counter plus time is boring and safe.

## #29 — Username vault with taken-name skipping and a resumable cursor

**Milestone:** M2 — MVP  
**Labels:** `area/vault`, `area/identity`, `type/feature`, `milestone/m2`

## Context

The requirement: a text file of usernames, used in order. If a name is taken, skip it and move to
the next — without restarting the run, and without losing the position if the tool is closed.

## Task

1. Source file `data/usernames.txt`, read-only, one candidate per line, `#` comments allowed.

2. State sidecar `data/usernames.state.json`:

   ```json
   { "devine": { "status": "taken", "at": "..." },
     "devine_x": { "status": "used", "account": "x02", "at": "..." } }
   ```

   Statuses: `available`, `taken`, `used`, `failed`, `invalid`.

3. A cursor, so a restart continues after the last attempted candidate. The cursor is a name, not
   an index — editing the file must not silently shift every status onto the wrong entry.

4. When availability says taken, record `taken`, emit an event, and try the next candidate in the
   same step. No run restart, no page reload loop.

5. Validate before checking availability: length limit, allowed characters, no leading/trailing
   underscore, not purely numeric. Invalid entries are marked `invalid`, not retried.

6. Exhaustion emits `E-VAULT-USERNAME-EMPTY` and hands off to #30.

## Acceptance criteria

- [ ] A taken name is skipped and the next is tried, in one step (test with a fake availability check)
- [ ] The cursor survives a restart (test: save, reload, next candidate is correct)
- [ ] Editing the source file does not reassign a status to the wrong name (test)
- [ ] Source file is never rewritten (test)
- [ ] Duplicate lines are collapsed on load, with a warning event
- [ ] `docs/VAULTS.md` documents the format and the statuses

## Hints

Index-based cursors look simpler and are wrong the first time someone deletes a line. Store the last
attempted name and search forward from it.

## #30 — Generate a username from a base name when the vault is empty

**Milestone:** M2 — MVP  
**Labels:** `area/identity`, `type/feature`, `milestone/m2`

## Context

If the username vault (#29) is empty or exhausted, the tool still needs a name. The operator
provides a **base name** and the tool builds candidates from it, checking availability before use.

## Task

1. Config: `username_base` (for example `devine`). Validate once at startup.

2. Candidate shape: `base + suffix`, where the suffix comes from a small alphabet
   (`[a-z0-9_]`) and fits the platform limit (X: 15 characters total). Try, in order: base alone,
   base plus a 2–4 character token, then base plus a longer token. No leading digit, no trailing
   underscore.

3. Check availability before typing. If taken, generate the next candidate; bound the attempts
   (default 25) and then stop with `E-VAULT-USERNAME-EXHAUSTED`.

4. Never propose a candidate already marked `taken` or `used` in #29's state file, even across runs.

5. Record the chosen name with `"source": "generated"` so a future run does not repeat it.

## Acceptance criteria

- [ ] Generated candidates respect the length and character rules (property test)
- [ ] A seeded RNG makes the sequence reproducible in tests
- [ ] No generated candidate repeats a known `taken`/`used` name (test)
- [ ] Attempt bound produces a clear failure code and the number of tries
- [ ] The chosen name is written to the same state file as the vault, with `source`
- [ ] `docs/VAULTS.md` shows three example candidates for one base

## Hints

A visible pattern (`devine`, `devine7`, `devine_x`) is easier for the operator to recognise later
than random noise, and it makes a support question ("which one is mine?") answerable.

## #32 — Proxy pool allocation: distribute N proxies across M queued accounts

**Milestone:** M2 — MVP  
**Labels:** `area/network`, `type/feature`, `milestone/m2`

## Context

#25 gives a run one egress and proves it works. This issue is about a **queue**: the operator has a
pool of proxies and a list of accounts, and wants each account to leave through one proxy, with the
pool shared fairly.

The operator's rule, in their words: with 10 proxies and 10 accounts, one each; with 10 proxies and
20 accounts, two accounts per proxy; with a single proxy, everything goes through it.

| Proxies | Accounts | Accounts per proxy | Proxies used |
| --- | --- | --- | --- |
| 10 | 10 | 1 | 10 |
| 10 | 20 | 2 | 10 |
| 1 | 20 | 20 | 1 |
| 3 | 2 | 1 | 2 (one idle) |
| 2 | 10 | 5 | 2 |

## Task

1. **Toggle.** `egress.mode: "direct" | "proxy"`. In `direct`, the proxy file is never read.

2. **Sources.** `egress.proxies_file` (default `data/proxies.txt`), one `scheme://user:pass@host:port`
   per line, `#` comments. Credentials are moved into the vault (#4) at import time; the file keeps
   only a reference, or the operator accepts a file that is `chmod 600` and git-ignored.

3. **Validation and health check** per #25. Dead proxies are removed from the *allocation*, not
   silently retried, and the removal is reported once with a count.

4. **Deterministic assignment.** With `M` accounts and `N` live proxies:

   ```
   share = ceil(M / N)
   base, extra = divmod(M, N)
   proxy(i) gets base + 1 accounts when i < extra, otherwise base
   ```

   The remainder goes to the first proxies, so 11 accounts over 10 proxies gives the first proxy
   two accounts and the other nine one each. The mapping is written to the run state
   (`data/egress.state.json`) so a restart continues the same mapping instead of reshuffling,
   which is the part that matters.

5. **Sticky for the whole account.** An account never changes proxy mid-run, even if the proxy dies.
   A dead proxy mid-account pauses the run with `E-EGRESS-LOST` and asks; it does not hop.

6. **Report.** `--report` shows `account -> proxy label`, never the credential.

## Acceptance criteria

- [x] The five table rows above are unit tests
- [x] Allocation is identical after a save/reload (test)
- [x] More proxies than accounts leaves the extras unused, not shared (test)
- [x] A dead proxy is dropped before allocation, with one summary event (test)
- [x] Mid-account proxy loss pauses and never rotates (test)
- [x] `direct` mode never opens the proxies file (test)
- [x] `docs/EGRESS.md` documents the formula, the file format and the toggle

## Hints

`ceil` matters: 11 accounts over 10 proxies must not put 1.1 accounts anywhere — it gives two
accounts to one proxy and one to the rest.

Pinning is the safety property. The audited repositories that rotate per request are the ones whose
accounts die together.

## #33 — CAPTCHA solving extension with a persistent toggle

**Milestone:** M2 — MVP  
**Labels:** `area/browser`, `type/feature`, `milestone/m2`, `priority/p0`

## Context

The requirement: when a challenge appears, the tool should be able to clear it, without the operator
having to be at the keyboard for that exact step — while still being watchable and stoppable.

ADR-0003 forbade this. [ADR-0005](../blob/main/docs/adr/0005-captcha-solving-extension.md) supersedes
it: solving is allowed, visibly, under a saved toggle, with a budget. The toggle stays where the
operator put it — switching `auto` on once is enough, and it stays on across runs until switched off. `docs/SAFETY.md`, `README.md`,
`CONTRIBUTING.md`, the PR template, `SPEC.md` §5 and `docs/PRIVACY.md` are updated in the same change,
so the repository no longer promises the opposite.

## Task

1. **Modes.** `captcha.solve: "off" | "manual" | "auto"`, default `manual`. The value is persisted
   in the settings file and survives restarts: it is not re-asked before each run. A change takes
   effect at the next step boundary, never mid-challenge, and the current mode is always visible.
   Each run's checkpoint records the mode it actually ran under.

2. **Extension.** An MV3 extension in `extension/captcha/` that:
   - detects the challenge frame and reports its presence to the tool,
   - requests a token only when the run is in `auto`,
   - injects the token into the page itself (the tool never touches `#arkoseFrame` directly),
   - reports success or failure back over the same channel.

3. **Pinned, not downloaded.** Version and SHA-256 in `extension/captcha/PINNED.json`; loaded unpacked
   from disk. A checksum mismatch refuses to start. This is the direct lesson from
   `Skuxblan/Outlook-account-creator`, which fetches a CRX from a third-party domain on every run.

4. **Provider interface.** `SolverProvider` with `create_task`, `poll`, `balance`. First
   implementation: a Capsolver-style JSON API; second: 2Captcha-style form API. The key comes from
   the vault (#4) and is never logged.

5. **Budget.** `max_solves` (default 3) and `max_consecutive_failures` (default 2). On exceeding
   either: `E-CAPTCHA-BUDGET` / `E-CAPTCHA-FAILED`, step returns to `waiting`, take-over becomes the
   primary action. No retry storm.

6. **Record.** One event per attempt: provider, attempt number, duration, outcome, estimated cost.
   Never the token.

7. **Shared contract.** Detection, the blocked-step UI and the `off`/`manual` behaviour stay as
   specified in #5.

## Acceptance criteria

- [ ] `auto` without a key refuses the run, with a message naming the vault key, and leaves the
      setting untouched (test)
- [ ] The mode survives a restart: save, reload, still `auto` (test)
- [ ] Switching to `off` mid-run takes effect at the next step, not inside a solver call (test)
- [ ] Budget and consecutive-failure limits stop the run and hand back to the operator (test)
- [ ] Token never appears in a log, checkpoint or event (test)
- [ ] Extension checksum mismatch refuses to start (test)
- [ ] No network call happens in `off` or `manual` (test with a blocked socket)
- [ ] Solving runs only in a headed browser; asserting headless raises `E-CAPTCHA-HEADLESS`
- [ ] `docs/SAFETY.md`, `ADR-0003` status, `ADR-0005`, `SPEC.md` §5 and `PRIVACY.md` agree
- [ ] `--report` shows which steps were solved automatically, and at what cost

## Hints

Do not build the solver into the tool process. The extension is the only component that may touch
the challenge frame, which keeps the token out of the tool's memory and out of its logs.

Two failures in a row almost always mean the challenge changed shape. Stopping there is cheaper than
burning the budget on a page the solver cannot read.

## Persistence (2026-12-03)

The first draft required a fresh opt-in for every run. The requirement is the opposite: the
operator turns solving on **once**, and it stays on until they turn it off. The safety properties do
not depend on re-asking — they depend on the key being in the vault, the extension being pinned, the
budget being finite, and the toggle being visible. Re-asking every run only trains people to click
through it.

What replaces the per-run prompt:

- the mode is stored in settings and shown in the status area at all times;
- `auto` with no key refuses to start (the setting is not silently reset);
- a mode change applies at the next step boundary;
- the checkpoint records the mode used for that run, so a report never has to guess.

## Offline half landed (2026-12-07)

`consent_signup.captcha_policy` now owns the saved switch: `off` / `manual` / `auto` (default
`manual`) plus `max_solves` (3) and `max_consecutive_failures` (2), written atomically to
`data/captcha-settings.json`. The file contains no key and rejects an unknown field, so a
hand-edited `token` cannot ride along. `consent-browser captcha-mode` shows, saves and checks it;
`auto` with no key at `consent-signup/captcha` exits `3` with `E-CAPTCHA-KEY` and leaves the saved
value untouched.

`CaptchaRunPolicy` snapshots the saved mode at a step boundary and refuses every unsafe start:
`E-CAPTCHA-MODE` (off/manual or the wrong step), `E-CAPTCHA-HEADLESS`, `E-CAPTCHA-BUDGET`,
`E-CAPTCHA-FAILED` (two consecutive failures or the same challenge twice) and `E-CAPTCHA-BUSY`.
Every refusal pauses at `captcha`; a mode change waits for the next boundary.

`extension/captcha/` is an MV3 detection-only observer with no permissions and no host permissions.
`PINNED.json` covers every file except itself; `consent-browser captcha-extension` refuses a
missing, extra, changed or linked file, a non-MV3 manifest, a version mismatch or any permission
with `E-CAPTCHA-PIN`. `off` and `manual` read no key, no extension and open no socket (blocked-socket
test).
`consent-browser drive` reads the saved switch before opening a window: `manual` and `off` read no
key and no extension, while `auto` proves the vault key and the pinned directory first. A missing
key exits `3` with `E-CAPTCHA-KEY` before a browser, profile or run directory exists, and a
`--submit` run records the mode it started under (2 tests).

The checkpoint records `captcha_mode` and typed `SolveAttempt` records: provider, step, challenge
reference (SHA-256 of public frame facts), attempt number, duration, outcome and estimated cost.
There is no token or key field, and an attempt object with an unknown field is rejected. `--report`
prints the mode, attempts, solved count and summed cost as a decimal.

Honest remaining work, which keeps this issue open:

- no `SolverProvider` implementation (`create_task`, `poll`, `balance`) and no provider endpoint;
- the extension does not request or inject a token and has no channel to the tool;
- no live provider challenge or live solve has been verified.

Detection-only observation is not a solver. Do not describe this build as able to solve a CAPTCHA
until the provider and token channel land.

## #34 — One browser identity per account, beyond Chrome's profile limit

**Milestone:** M2 — MVP  
**Labels:** `area/browser`, `type/feature`, `milestone/m2`

## Context

Chrome's signed-in profile picker is not a queue manager: it is built for a handful of people sharing
a laptop, and it does not scale to dozens of accounts. The operator's question was direct — how do we
run many accounts without hitting that limit, and without touching their real browser?

The answer is not more Chrome profiles. It is one isolated browser context per account, owned by the
run, disposed of afterwards.

## Task

1. **Persistent context per account.** `playwright.chromium.launch_persistent_context()` with
   `user_data_dir = .runs/<run_id>/profiles/<account_id>`. Each context has its own cookies,
   localStorage, cache and service workers.

2. **Egress bound at creation.** The proxy from #32 is set on the context, not the process, so two
   contexts in one browser cannot leak into each other's route.

3. **Identity registry.** `data/identities.state.json`: account id -> profile dir, proxy label,
   created_at, last_used. A restart reuses the same profile for the same account; a reset deletes it.

4. **Never the operator's Chrome.** The tool must not read, write or delete anything under the
   system Chrome or Edge profile directories, and must not terminate a browser process it did not
   start. This is the defect in `martynasjo/twitter_accounts_creator`
   (`os.system("taskkill /F /im chrome.exe")`).

5. **Disposal policy.** Profiles are disposable by default: deleted on `reset`, and a hard cap
   (`max_profiles`, default 50) refuses to start a 51st rather than filling the disk silently.

6. **Debug open.** An explicit `--open-profile <account_id>` that launches that context visibly, for
   inspection, without starting a run.

## Acceptance criteria

- [x] 25 sequential accounts each get a distinct profile directory (test)
- [ ] Cookies set in account A are invisible to account B (test)
- [x] No path under the real Chrome/Edge user-data directory is written (test asserts on the resolved paths)
- [x] No `taskkill`/`pkill`/`killall` anywhere in the tree (grep test)
- [x] `max_profiles` refuses cleanly with a clear code
- [x] Reset removes the profile directories and the registry entries (test)
- [x] `docs/PRIVACY.md` lists what a profile directory contains and that it is disposable
- [x] `docs/ARCHITECTURE.md` (or `SPEC.md`) explains why contexts, not Chrome profiles

## Hints

One context per account is heavier than one browser with many tabs, and correct. The memory cost is
the price of isolation; cap concurrency at one account at a time (SAFETY) and it stays small.

`launch_persistent_context` writes a `SingletonLock` on some platforms. Removing a profile while a
context still holds it will fail on Windows — close first, then delete.

## Landed (2026-12-07)

`consent_signup.identities` owns the bookkeeping: a registry at `data/identities.state.json`
(account id -> profile directory, proxy label, created_at, last_used) and one directory per account
under `.runs/profiles/<account_id>`. The isolation is a Playwright persistent context, not a Chrome
profile, so there is no picker, no shared singleton lock and nothing to close by name.

`consent-browser profiles` is the control surface:

```console
$ consent-browser profiles reserve alice --proxy proxy-3
$ consent-browser profiles list
$ consent-browser profiles reset alice
$ consent-browser profiles open alice      # visible inspection, no run starts
```

Refusals, each with its own code:

- `E-PROFILE-DIR` - the profile sits inside, or would contain, the real Chrome / Edge / Chromium /
  Brave / Firefox data, in either direction, so a reset can never delete real browsing data;
- `E-PROFILE-ROUTE` - a profile created under one proxy label is reused under another, because the
  route is bound when the context is created;
- `E-PROFILE-LIMIT` - `max_profiles` (default 50) is reached, so the 51st is refused rather than
  filling the disk;
- `E-PROFILE-UNKNOWN` - no profile is registered for that account;
- `E-PROFILE-STATE` - the registry is not JSON, has another schema, or carries an unknown field.

Reset removes the directory first and the registry entry second, so a failed removal leaves the
registry honest and the next reset retries.

## Evidence

- 28 tests in `tests/test_identities.py`. 25 sequential accounts each receive a distinct directory; a
  `Cookies` file written into one profile is absent from the next; reset removes the directory and
  the entry; the cap refuses the next account and creates nothing; both directions of the browser-data
  check are refused. The kill-by-name grep test in `tests/test_session.py` still scans every source
  file, and the new module passes it.
- `python -m pytest` 972 passed, 6 skipped; `ruff check`, `ruff format --check` and `mypy --strict`
  clean on 55 modules.
- Docs: `docs/PRIVACY.md` (what a profile holds and that it is disposable), `docs/ARCHITECTURE.md`
  ("Why browser contexts, not Chrome profiles"), `docs/BROWSER.md`, the feature guide and the tour.

## Still open

- The real cookie proof (`tests/test_identities.py::test_two_persistent_contexts_do_not_share_cookies`)
  is written but marked `live`, so it needs a browser plus `CONSENT_LIVE_URL` and
  `CONSENT_LIVE_ACK=i-am-watching`. It is a skip in CI. The directory-level proof runs today.
- The run layer does not call `reserve` yet; wiring one context per worker belongs with the parallel
  worker switch (#44).

## #37 — Account record: one durable row per account, with credentials referenced not embedded

**Milestone:** M2 — MVP  
**Labels:** `area/accounts`, `area/vault`, `type/feature`, `priority/p0`, `milestone/m2`

## Context

The audited repositories write an account line the moment the form submits, and several put the
password and the 2FA token in the same CSV (`X-Account-Creator`, `Auto-Gmail-Creator`). The result is
a file that is both wrong (the account may never have been confirmed) and dangerous (it is a
credential dump).

The requirement is the opposite: after a run, there is one inspectable place that says exactly which
account exists, what it is called, which address and alias it used, and where its password lives.

## Task

1. **`data/accounts.jsonl`**, append-only, owner-only (`0600`), one JSON object per line. Two record
   kinds:

   ```json
   {"kind": "create", "schema": 1, "account_id": "uuid4", "platform": "x",
    "username": "devine_x", "display_name": "Devine", "birthdate": "1994-06-12",
    "email": "devine@gmail.com", "alias_used": "devine+x07@gmail.com",
    "email_identity": "devine@gmail.com", "password_ref": "consent-signup/accounts/<id>/password",
    "password_source": "generated", "proxy_label": "proxy-3", "profile_dir": ".runs/.../profiles/<id>",
    "created_at": "2026-12-04T10:00:00+00:00", "status": "confirmed",
    "health": {"score": null, "checked_at": null}, "warmup_stage": 0}
   {"kind": "update", "account_id": "uuid4", "at": "...", "status": "suspended"}
   ```

2. **Append with `O_APPEND`, flush, `fsync`.** A crash mid-write may leave one partial line; the
   reader skips an unparseable last line and warns rather than losing the file.

3. **Fold on read.** `--accounts` reads every record and keeps the latest per `account_id`. History is
   never rewritten, so a status change is auditable.

4. **Write only after confirmation.** The create record is written when the account is confirmed
   (profile loads, address verified), not when the form submits. A failed attempt writes nothing; the
   event log already has the failure.

5. **Uniqueness.** No second `create` for the same `platform` + `username`, or the same `alias_used`.
   A duplicate is refused with `E-ACCOUNT-DUPLICATE` and a pointer to the existing id.

6. **CLI.** `--accounts` prints a masked table (username, platform, address masked, status, health,
   stage). `--accounts --json` emits the same rows. No password, no TOTP secret.

7. **Export.** `--export PATH` writes CSV with every field except secrets. `--with-secrets` is an
   additional explicit flag and refuses to write inside the repository; it prints a warning naming
   the file. Default export is safe.

## Acceptance criteria

- [ ] A kill between submit and confirm leaves no account row (test)
- [ ] A partial last line is skipped with a warning, earlier rows survive (test)
- [ ] Duplicate username and duplicate alias are refused (test)
- [ ] No password or TOTP secret appears in the file, the default export or `--accounts` (test)
- [ ] The file is created `0600` on POSIX and owner-only on Windows (test where possible)
- [ ] `--accounts` masks the address and never prints a full alias (test)
- [ ] `docs/ACCOUNTS.md` documents the schema and the export flags
- [ ] `docs/PRIVACY.md` lists the record as personal data and says how to delete it

## Hints

JSONL plus folding beats a mutable CSV: the append is cheap, a crash cannot corrupt earlier rows, and
"when did this account get suspended" is answerable. The record stores a keyring reference; #38 owns
the password itself.

## #38 — Password vault: generate strong passwords, or rotate a supplied pool across accounts

**Milestone:** M2 — MVP  
**Labels:** `area/accounts`, `area/vault`, `area/security`, `type/feature`, `priority/p0`, `milestone/m2`

## Context

The requirement: the operator may supply a list of passwords; with 10 passwords and 50 accounts,
the tool assigns them across the whole queue and reuses them when the list runs out. The password
actually used for each account must be saved, because the operator needs it later.

Either mode is acceptable and both stay optional: a supplied pool, generated passwords, or a pool
followed by generated ones. Reuse is on by default, because that is what "rotate a supplied pool
across accounts" means in practice.

Every audited tool handles this badly: some hardcode one password, some generate one, and
`X-Account-Creator` writes it in a CSV column next to the 2FA token.

## Task

1. **Mode.** `passwords.mode: "generated" | "pool" | "pool-then-generate"`. Default is
   `"pool-then-generate"` when `data/passwords.txt` exists, otherwise `"generated"`. All three are
   selectable; generated-only never reads the file, pool-only never generates.

2. **Generated.** `secrets.token_urlsafe(18)`, then adjusted to a documented policy: at least 16
   characters, at least one letter and one digit, no platform-illegal characters, no ambiguous
   look-alikes. Generation is local; no network call.

3. **Pool.** `data/passwords.txt`, read-only, one password per line, `#` comments and blank lines
   ignored, trailing whitespace trimmed because trailing spaces are invisible bugs. Duplicate lines
   are collapsed with one warning. Assignment is a shuffled **round**: every entry is used once
   before any entry is used a second time. Ten entries and fifty accounts means five complete
   rounds, each entry used exactly five times, never twice in the same round.

4. **Reuse is on by default.** `passwords.allow_reuse` default `true`. After a round the pool is
   reshuffled and reused, and `reuse_count` is recorded per entry. One warning per run says that
   reused passwords link those accounts to each other. `allow_reuse: false` restores single use and
   hands exhaustion to `on_empty`.

5. **Exhaustion.** `passwords.on_empty: "generate" | "stop"`, default `generate`. `stop` raises
   `E-PASSWORD-POOL-EMPTY`; `generate` switches to generated passwords for the remaining accounts and
   records `password_source: "generated"` per account.

6. **Storage.** OS keyring, key `consent-signup/accounts/<account_id>/password`. The account record
   (#37) stores only `password_ref` and `password_source` (`generated`, `pool:<line>`,
   `pool-reused:<line>`), never the value.

7. **Fallback.** If no keyring backend exists, refuse to start with `E-VAULT-NO-KEYRING` and a link to
   `docs/VAULTS.md`. An unencrypted fallback file is not offered.

8. **Reveal.** `--reveal <account_id>` prints one password, after a typed confirmation, and never
   writes it to a file. `--export --with-secrets` from #37 is the only bulk path.

## Acceptance criteria

- [ ] `data/passwords.txt` is byte-identical after a run (test)
- [ ] Ten entries and fifty accounts use each entry exactly five times (test)
- [ ] An entry never appears twice inside one round (test)
- [ ] Duplicate lines are collapsed with one warning (test)
- [ ] `allow_reuse = false` makes exhaustion follow `on_empty` (test)
- [ ] `on_empty = generate` records the switch per account (test)
- [ ] Reuse records `reuse_count` and emits exactly one warning per run (test)
- [ ] No password appears in a log, event, checkpoint or account record (test)
- [ ] Generated passwords satisfy the documented policy over 10,000 samples (test)
- [ ] Missing keyring refuses to start (test)
- [ ] `--reveal` requires confirmation and prints exactly one value (test)
- [ ] `docs/VAULTS.md` explains the three modes, the round shuffle and the reuse trade-off

## Hints

A round shuffle gives an even spread, which is what "rotate across all accounts" means here. It is
not rotation on a timer; nothing changes a password after it is written.

Reuse is the default because a supplied pool exists to be used. The cost is linkage: two accounts
with the same password fall together if one leaks. The tool says that once, and
`passwords.allow_reuse: false` is the switch for accounts that must not be correlatable.

## #39 — Profile fields: display name, birthdate, bio and avatar from local sources

**Milestone:** M2 — MVP  
**Labels:** `area/identity`, `type/feature`, `milestone/m2`

## Context

An account with an empty profile looks unfinished and is more likely to be treated as disposable.
`Outlook-account-creator` uses Faker for a name, password and birthdate; `TwitterAccountGenerator`
picks a random profile picture and a birthdate; `twitter-account-generator` sets an icon and a profile
before skipping the rest.

What should not happen: copying a real person's identity, pulling avatars from a search engine, or
calling an image API. Everything comes from files the operator provides.

## Task

1. **Sources.** All optional, all local:
   - `data/names.txt` — display names, one per line; if absent, combine a first name and a last
     name from built-in generic lists.
   - `data/bios.txt` — templates with `{name}` and `{hobby}` placeholders.
   - `data/hobbies.txt` — a generic list for the template variable.
   - `data/avatars/` — image files the operator has the right to use.

2. **Determinism.** Choices are seeded from `account_id`, and the seed is recorded, so the same
   account always regenerates the same profile in a test.

3. **Birthdate.** Within `identity.age_min` and `identity.age_max` (default 21–35), date only, never
   in the future, never 29 February unless handled.

4. **Bio.** Length-capped per platform, no links by default, `identity.bio_links: false`.

5. **Avatar.** Validate extension, decodability, dimensions (minimum 200×200) and size (≤ 5 MB).
   Optional square crop. Refuse an SVG. Reject anything that is not a local file.

6. **Review.** Every field is shown before submission, editable, with per-field `regenerate` and
   `skip`. Skipping leaves the platform default, not a blank overwrite.

7. **Record.** The chosen values go into the account record (#37).

## Acceptance criteria

- [x] Same seed produces the same profile (test)
- [x] No network call in this module (test with a blocked socket)
- [x] Birthdate always within range and not in the future (property test)
- [x] Bio respects the platform cap (test)
- [x] Invalid, oversized and SVG avatars are refused with a typed error (test)
- [x] Every field can be skipped (test)
- [x] The module never reads outside `data/` and the run directory (test)
- [x] `docs/PROFILES.md` shows one complete example profile

## Hints

Generic name lists, not a list of real users. The difference between a plausible persona and
impersonation is whether the source is a generated name or a person.

Keep image handling dependency-free if possible: Pillow is acceptable, an image API is not.

## #40 — Onboarding step: avatar, bio, topics, follow suggestions, notifications and app prompt

**Milestone:** M2 — MVP  
**Labels:** `area/ui`, `area/browser`, `type/feature`, `milestone/m2`

## Context

After the code is verified, every platform walks the new account through a different set of optional
screens. `twitter-account-generator` handles them one by one: icon, profile, contact, topic, initial
follow, notifications, app download. `TwitterAccountGenerator` hits a similar sequence.
`Rasukarusan` shows how much the order varies.

Skipping blindly can leave a broken profile; clicking `Next` blindly can follow strangers or accept
notifications the operator did not want. Both are wrong.

## Task

1. Model `onboarding` as named sub-steps after `verify`:

   | Sub-step | Default | Notes |
   | --- | --- | --- |
   | `avatar` | auto from #39 | skip if no avatar |
   | `bio` | auto from #39 | skip if no bio |
   | `topics` | skip | operator may choose interests |
   | `follow` | skip | operator selects, never the tool |
   | `notifications` | decline | explicit "not now" |
   | `app-download` | decline | always |
   | `contact-sync` | decline | always |

2. Each sub-step has a state: `pending`, `auto`, `skip`, `manual`, `done`. The step map shows them
   individually, each with its own take-over.

3. Unknown prompt: pause with `E-ONBOARD-UNKNOWN`, show the page, let the operator decide, and record
   the decision as a reusable rule for that platform and locale.

4. Checkpoint records every decision. A resumed run does not re-ask a decision already made.

5. No follow, like, repost or notification opt-in without an explicit operator selection.

## Acceptance criteria

- [ ] Every sub-step can be skipped independently (test with fake pages)
- [ ] `follow` with no selection performs no action (test)
- [ ] `app-download` and `contact-sync` are always declined (test)
- [ ] An unknown prompt pauses instead of clicking the first button (test)
- [ ] Decisions survive a restart (test)
- [ ] `--report` lists what was completed and what was skipped (test)
- [ ] `docs/ONBOARDING.md` documents the order and the defaults

## Hints

The sequence is not stable across platforms or locales. Detect by role and accessible name, never by
position, and treat "unknown" as a pause.

A skipped step is a successful outcome, not a failure. Record it as such.

## #41 — Optional TOTP enrolment, off by default and skippable at the prompt

**Milestone:** M3 — hardening and community  
**Labels:** `area/security`, `area/accounts`, `type/feature`, `milestone/m3`

## Context

`X-Account-Creator` stores a `2FA Token` column in its CSV. That is a shared secret sitting in a text
file next to the password.

The requirement is narrower: 2FA support exists, it is off by default, and the operator can skip it
when it would slow a run down.

## Task

1. **Mode.** `twofa.mode: "off" | "ask" | "on"`, default `off`.
   - `off`: never offered, never called.
   - `ask`: the run pauses at the 2FA prompt with a take-over; the operator may skip.
   - `on`: enrol automatically, still with a confirmation before the secret is saved.

2. **Enrolment.** Generate a base32 secret locally, show the `otpauth://` URI and a QR in the local UI
   only (never written to disk by default), ask for one code, verify it, then save.

3. **Storage.** Secret and any recovery codes go to the OS keyring under
   `consent-signup/accounts/<id>/totp` and `.../recovery`. The account record stores only
   `totp_ref`. Never CSV, never a log, never an event, never the clipboard.

4. **Skip.** `ask` + skip leaves the account created and the record with `twofa: "skipped"`. Skipping
   is not a failure.

5. **Forced 2FA.** If the platform requires it, `off` becomes `ask` for that step only, with a
   message. It does not silently enrol.

6. **Rate.** Three wrong codes pause the step; no retry loop.

## Acceptance criteria

- [x] `off` performs no 2FA network or UI action (test)
- [x] Skip leaves a valid account record with `twofa: "skipped"` (test)
- [x] Secret never appears in a log, event, checkpoint or record (test)
- [x] Wrong code is refused, three wrong codes pause (test)
- [x] `otpauth` URI is correct for a known secret (test vector)
- [x] QR is not persisted unless the operator exports it explicitly (test)
- [x] `docs/VAULTS.md` says where the secret lives and how to revoke it

## Hints

TOTP is a password that changes every 30 seconds. Treat it with the same care, and never put it in
the same export as the account list.

`ask` is the honest default for a feature that is time-consuming: it makes the cost visible instead
of hiding it in a config file.

## #42 — Already-registered address: detect it and move to the next vault entry

**Milestone:** M2 — MVP  
**Labels:** `area/email`, `area/vault`, `type/feature`, `milestone/m2`

## Context

`Outlook-account-creator` checks whether an email is already taken before creating the account. The
audited X tools mostly do not: they submit, hit "email already in use", and either abort the run or
retry the same address forever.

With an alias queue (#26), a collision should cost one address, not one run.

## Task

1. Detect the platform's "already registered" outcome after the email step: visible error text, an
   error role, a redirect back to the email form with a message, or a known error code. Detection is
   by page state first, strings second.

2. On detection: mark the address `failed` with reason `registered` in the vault (#26), emit one
   event, and select the next available address **inside the same step**.

3. Bound it: `email.max_address_attempts` default 3. After the bound, pause with
   `E-EMAIL-IN-USE` and list the addresses tried (masked).

4. Do **not** probe password-reset or account-existence endpoints to pre-check. That is enumeration,
   it is noisy, and it is indistinguishable from an attack. The signup form is the only oracle.

5. Check the account record (#37) before using an address: an address already attached to a
   confirmed account is `used`, never retried.

## Acceptance criteria

- [x] A fake form that answers "already in use" causes the next address to be used without a restart
      (test)
- [x] Three collisions pause with `E-EMAIL-IN-USE` and a masked list (test)
- [x] The address is marked `failed` with reason `registered` (test)
- [x] No request is made to a password-reset endpoint (test asserts the URL set)
- [x] An address in the account record is never selected again (test)
- [x] `docs/VAULTS.md` documents the `failed` reason and the bound

## Hints

Some platforms accept the form and send "this email is already registered" by mail. If the next page
looks successful but the code never arrives, the OTP timeout (#18) is the backstop; do not poll
forever.

## #43 — Unattended headed mode: minimised window, live view, pause on anything that needs a human

**Milestone:** M3 — hardening and community  
**Labels:** `area/browser`, `area/ui`, `type/feature`, `milestone/m3`

## Context

Headless is the one thing this project will not do: if the browser is invisible, the operator cannot
consent to what is happening. But "I want to start it and walk away" is a real requirement, and the
audited tools satisfy it by going headless.

The alternative is a **real visible window** that the operator is allowed to minimise, with a live
view in the tool and a hard pause whenever a human is needed.

## Task

1. `--unattended`:
   - opens a normal headed window, visibly, at the start;
   - shows the consent screen and waits for the operator;
   - after consent, the window may be minimised (never hidden, never off-screen, never a virtual
     display);
   - the map shows a live view: one screenshot per second, downscaled, with input values blanked.

2. A **Restore window** button brings the window back. On Windows this is a normal restore, not a new
   browser.

3. Hard pause, always, in unattended mode:
   - CAPTCHA unless `auto` is on (#33),
   - identity or face verification,
   - an unknown page or prompt,
   - a consent gate (#1),
   - a failure that needs a decision.

4. `--headless` is refused with `E-HEADLESS` and a link to this issue. No environment variable may
   turn it on.

5. No `Xvfb`, no virtual desktop, no `--window-position=-10000,-10000`. A test greps the tree for
   these.

## Acceptance criteria

- [x] The browser is created headed; `--headless` is refused (test)
- [ ] Minimise is allowed and does not stop the run (manual check, documented)
- [x] The live view updates and blanks input values (test on a fixture page)
- [x] Every hard-pause condition above pauses, not proceeds (tests)
- [x] No virtual-display or off-screen flag exists in the tree (grep test)
- [x] `docs/SAFETY.md` explains why this is not headless
- [ ] `docs/CLI.md` documents `--unattended` and its pauses

## Hints

Minimised is not hidden: the window exists, the taskbar entry exists, and one click restores it.
That is the whole difference, and it is enough.

A screenshot feed is also the debugging tool from #45; share the capture code.

## Display-free half landed (2026-12-07)

`consent_signup.unattended` holds the two rules that need no window.

**The refusal.** `consent-browser drive --headless` and `consent-browser record --headless` exit `2`
with `E-HEADLESS`; `PlaywrightDriver.launch(headless=True)` raises the same code before Playwright is
imported, so a caller cannot go around the CLI. The flag is accepted by the parser on purpose: the
operator gets the reason and a way forward, not `unrecognized arguments`. No environment variable is
read at all, which is the only version of "cannot be turned on" that is true.

**The pause matrix.** `pause_decision` returns every reason a run must stop, not a boolean:

| Condition | Reason |
| --- | --- |
| A challenge is present and the saved CAPTCHA mode is not `auto` | `captcha` |
| A checkpoint or rate-limit page | `checkpoint`, `rate-limited` |
| A page no rule can name | `unknown-page` |
| A pending consent action | `consent` |
| A failure that needs a choice | `decision` |

An ordinary step (`logged-out`, `login-form`, `signup-form`, `verify-code`) continues. A raw
observation is detected first, so "I did not look" can never be reported as "no challenge", and a
challenge is never listed twice when the page state already says so.

## Evidence

- `pytest tests/test_unattended.py` -> 28 passed. Includes the CLI refusal for `drive` and `record`,
  the driver refusal before Playwright is imported, every hard-pause state, every ordinary step, both
  CAPTCHA modes, a raw frame and container observation, the consent and decision reasons, the
  multi-reason ordering, and the renderer.
- A grep test over `src/` refuses `Xvfb`, `xvfb-run`, `--window-position` and
  `window-position=-10000`.
- `E-HEADLESS` is in `docs/FAILURES.md`; `docs/SAFETY.md` has a "Why there is no headless mode"
  section; `docs/CLI.md` documents the flag and the exit code.
- Full suite: 1018 passed, 6 skipped. `ruff`, `ruff format --check`, `mypy --strict` clean on 57
  modules.

## Still open, on purpose

- **The live view.** One downscaled screenshot per second with input values blanked needs the visible
  map window, which is #6. No screenshot feed is claimed here.
- **The Restore window button.** Same place: the window object lives in #6.
- **`--unattended` and its documented pauses.** The rule exists; the flag that applies it to a live
  run does not. Left unticked rather than documented as if it worked.
- **Minimise does not stop the run.** That is a property of the window and needs the same live check;
  the docs explain it but no automated test can prove a taskbar entry.

Issue stays open for those four.

## Live view and minimise/restore landed (2026-12-09)

`liveview` owns the picture; `stepwindow` shows it.

- **Redaction before resizing.** `redact_frame` paints the input rectangles solid **before**
  downscaling. A blurred secret is still readable, and resampling first would smear one into the
  pixels around it. Only then does the window receive an image, so it never holds an unredacted
  picture of a password or a code.
- **One frame a second on the shared clock.** `LiveView.tick()` fetches at most once per interval,
  keeps the previous picture when the provider returns `None`, and reports "live view unavailable"
  when the provider raises. The cadence is proven with `FakeClock`, not with sleeps.
- **Minimise is not hidden.** `StepWindow.minimise()` iconifies, `restore()` deiconifies and lifts
  the same window. No new browser, no new run, no pause. Closing the window stops the feed.
- **Typed refusals.** `E-LIVEVIEW-NO-IMAGING` when Pillow is missing, `E-LIVEVIEW-FRAME` when a
  screenshot cannot be decoded. Neither falls back to an unredacted picture.

## Evidence

- `tests/test_liveview.py`: 14 tests - a rectangle painted out, redaction before downscaling, no
  upscaling, a broken frame, a missing imaging library, the one-second cadence on a fake clock, an
  empty frame, a broken provider, stop, and the stored picture already being redacted.
- `tests/test_stepwindow.py`: 3 more - minimise and restore leave the run `running`, the thumbnail
  the window holds really has the input rectangle painted out (**the test reads the image's
  pixels**), and closing stops the feed.
- Full suite: 1081 passed, 4 skipped, 2 deselected. `ruff`, `ruff format --check`, `mypy --strict`
  clean on 60 modules.
- Docs: `docs/SAFETY.md`, `docs/STEPMAP.md`, `docs/FEATURE-GUIDE.md`, tour section 24.

## Still open

- **The `--unattended` flag and its `docs/CLI.md` entry.** The pause matrix, the live view and
  minimise/restore are ready for it, but the flag does not exist, so the last acceptance row stays
  unticked rather than documented as if it worked.
- **The browser frame feed.** `attach_live_view` takes a provider; nothing supplies real frames yet.
  That belongs with the driver in #6/#14.
- **The manual minimise check.** The automated test proves the run state is untouched by
  `iconify()`/`deiconify()`. A human glance at the taskbar entry is still worth doing, which is why
  that row is left as a manual check.

## #44 — Bounded parallel workers: on/off switch and an operator-set worker count

**Milestone:** M3 — hardening and community  
**Labels:** `area/state`, `area/network`, `type/feature`, `milestone/m3`

## Context

The requirement: parallelism should be available, with a switch and a number, not always on and not
unbounded. The audited tools spawn threads freely (`TwitterAccountGenerator`, several forks), which
is how a laptop ends up with twelve Chromes and one shared cookie jar.

There is no fixed worker cap. The real limits are the number of pinned egresses and the memory on the
machine, and both are measured rather than guessed.

## Task

1. **Config.**

   ```json
   { "concurrency": { "enabled": false, "workers": 1 } }
   ```

   `enabled` default `false`. `workers` default `1`, minimum `1`, no fixed numeric ceiling.

2. **Egress bound.** One worker per pinned egress (#32). Asking for more workers than live proxies
   is refused with `E-CONCURRENCY-PROXIES`, naming the worker count and the proxy count. Ten proxies
   therefore allow ten workers; four is not a policy limit.

3. **Memory guard, not a policy cap.** Before start, estimate browser + profile + checkpoint memory
   per worker. If `workers x estimate` exceeds available RAM minus a 25% reserve, refuse with
   `E-CONCURRENCY-MEMORY` and print the estimate, the available RAM and the largest count that fits.
   `--allow-memory-risk` overrides after printing the same numbers and requiring a typed
   confirmation. The estimate is a guard against swapping, not a hidden maximum.

4. **Isolation per worker:** its own persistent profile (#34), its own pinned proxy (#32), its own
   checkpoint, its own log file. No shared browser context.

5. **Queue safety:** address and username reservation already take a lock (#26, #29). Two workers
   must never receive the same address or name; tests prove it with two workers and one address.

6. **Map:** grouped by worker, each with its own step list and take-over. `Stop all` stops intake,
   finishes the current step, and leaves resumable checkpoints.

7. **CAPTCHA:** solving is serialised globally — one challenge at a time across all workers — so a
   solver budget cannot be spent many times at once.

8. **Failure:** one worker failing does not stop the others; the run summary reports per worker.

## Acceptance criteria

- [x] Default is one worker and no extra process or context (test)
- [x] Ten workers with ten proxies are accepted; there is no four-worker ceiling (test with a fake
      browser)
- [x] More workers than proxies is refused with both numbers in the message (test)
- [x] A memory estimate below the requirement refuses and names the largest safe count (test)
- [x] `--allow-memory-risk` requires confirmation and still refuses above available RAM (test)
- [ ] Two workers with two proxies create two accounts concurrently (test with a fake browser)
- [x] Two workers never reserve the same address or username (test with a shared vault)
- [x] Stop all leaves every checkpoint resumable (test)
- [x] Only one solver call is in flight at a time (test)
- [x] Memory and profile caps (#34) apply per worker, not per run
- [x] `docs/SAFETY.md` and `docs/ARCHITECTURE.md` say the bound is egress and RAM, not a fixed
      number

## Hints

Ten proxies means up to ten workers. What stops a laptop is RAM and swap, so the tool measures and
shows its arithmetic instead of enforcing an arbitrary four.

Parallelism still multiplies a bug: a mistake in a sequential run costs one account, and the same
mistake across ten costs ten. The switch stays off by default for that reason, not because the
number is small.

## Run-layer half landed (2026-12-07)

`consent_signup.workers` is the pool that executes a `WorkerPlan`. It is deliberately small, because
parallelism multiplies a bug.

```python
from consent_signup.concurrency import Concurrency, plan
from consent_signup.workers import Pool, render_reports

chosen = plan(Concurrency(enabled=True, workers=3), proxies=3, available_mb=32768)
pool = Pool(chosen, root=Path(".runs/pool"), proxies=("proxy-1", "proxy-2", "proxy-3"))
print(render_reports(pool.run(run_one_account)))
```

- **Slots.** One `Slot` per worker: its own profile (reserved through `IdentityRegistry`, so the
  `max_profiles` cap applies per worker), its own checkpoint path and its own proxy label.
- **Switch honoured.** Concurrency off is one job on the calling thread: no extra thread, no extra
  context, nothing to stop.
- **`stop_all()`.** Sets an event. Queued jobs are reported `skipped`; a job already running finishes
  the step it is on, which is exactly what leaves its checkpoint loadable. Nothing is killed by name.
- **One failure, one report.** A worker that raises carries its own code (or `E-WORKER-FAILED`) and
  does not stop the others.
- **One solve at a time.** `with pool.solve():` wraps a global lock; `pool.gate.peak` is 1.
- **One reservation at a time.** `pool.reserve_address(vault)` and `pool.next_username(vault)` hold a
  pool-wide lock across each read-check-write, because the vault's own lock refuses rather than waits
  (right for a UI, wrong for a busy pool). Two workers in one run cannot take the same entry; another
  process still gets the honest `VaultBusy`.
- **Codes.** `E-WORKER-FAILED` and `E-WORKER-EXHAUSTED`, both in `docs/FAILURES.md`.

## Evidence

- 18 tests in `tests/test_workers.py`: switch off on the calling thread, ten distinct slots, one
  failure among three, a stop before the run skipping every worker, a running job allowed to finish,
  every checkpoint loadable after a stop, two workers never taking the same address or username, an
  exhausted vault naming its code, the gate's peak of 1 across four workers and two raw threads, the
  profile cap per worker, and the summary renderer.
- Full suite: 990 passed, 6 skipped. `ruff`, `ruff format --check` and `mypy --strict` clean on 56
  modules.
- Docs: `docs/CONCURRENCY.md` (the pool and what is not built), `docs/ARCHITECTURE.md`,
  `docs/FEATURE-GUIDE.md`, tour section 20 and `CHANGELOG.md`.

## Still open

- **Two workers with two proxies creating two accounts at once** against a fake browser. The pool runs
  two jobs concurrently on two slots with two proxy labels, but the job that drives the six steps does
  not exist yet; that is #6/#14. The row stays unticked rather than being ticked by a stand-in.
- The step map grouped per worker, each with its own take-over, which belongs with the visible window
  in #6.

## #45 — Failure diagnostics: screenshot, DOM snapshot and a redacted log bundle

**Milestone:** M3 — hardening and community  
**Labels:** `area/observability`, `area/testing`, `type/feature`, `milestone/m3`

## Context

"It didn't work" is not a bug report. The audited tools either print a stack trace with a credential
in it or say nothing at all. A screenshot at the moment of failure plus the page structure is the
difference between a fixable report and a guessing game.

## Task

On `failed` or `stuck`, capture into `.runs/<run_id>/diagnostics/<step>-<timestamp>/`:

1. `screen.png` — viewport, downscaled to ≤ 1600 px wide.
2. `dom.html` — the page HTML with every `input`/`textarea` value blanked and `value` attributes
   removed. Structure stays; content goes.
3. `console.txt` — the last 200 console messages, redacted.
4. `meta.json` — URL (query string stripped), step, state, selector version, browser version,
   viewport, timestamp, and the last 20 events (redacted).
5. `README.txt` — what each file is and a reminder to review before sharing.

Then zip to `diagnostics-<step>-<timestamp>.zip`, cap the archive at 10 MB, and print its path.

`--diagnose <run_id>` re-opens the folder and prints the path.

## Acceptance criteria

- [ ] A forced failure produces a bundle with all five files (test on a fixture page)
- [ ] No password, OTP, cookie, token or full email appears anywhere in the bundle (test)
- [ ] Input values are blank, not removed from the DOM (test)
- [ ] Query strings are stripped from the recorded URL (test)
- [ ] The archive is refused above 10 MB, with a clear message (test)
- [ ] A screenshot failure does not turn a run failure into a crash (test)
- [ ] `docs/TROUBLESHOOTING.md` explains what to attach to a report

## Hints

Blank the values, keep the fields: selector debugging needs the structure, not the secret.

A diagnostics bundle is still personal data. It is written locally, never uploaded automatically.

## #46 — Optional Telegram or Discord notifications for run events

**Milestone:** M3 — hardening and community  
**Labels:** `area/observability`, `type/feature`, `milestone/m3`

## Context

Several audited projects scaffold Telegram or Discord notifications; the requirement is to have them,
opt-in, so a long queue can be left alone without checking the screen.

Notifications are a convenience, not a control channel. Nothing in a chat message may be able to
start, stop or approve a step.

## Task

1. **Mode.** `notify.mode: "off" | "telegram" | "discord"`, default `off`. A per-run toggle overrides
   the saved setting for that run.

2. **Credentials.** Telegram bot token and chat id, or Discord webhook URL, live in the OS keyring
   (#4). Never in `config.json`, a log or an event.

3. **Events.** Send at most one message per: run started, step failed, challenge waiting, run
   finished. No message per step; that is noise.

4. **Payload.** Redacted: no email, alias, OTP, password, cookie or token. Username masked
   (`d***e`). Include run id, step, status, and a count. A test asserts the redaction.

5. **Delivery.** Three attempts with backoff; a failed notification is logged and never fails the
   run. A 429 respects `retry_after`.

6. **Inbound is ignored.** The tool never polls the chat for commands.

## Acceptance criteria

- [ ] `off` makes no network call (test with a blocked socket)
- [ ] Token or webhook is read from the keyring only (test)
- [ ] Payload contains no address, OTP or credential (test)
- [ ] Failed delivery does not change the run result (test)
- [ ] 429 waits the advertised time (test with a fake clock)
- [ ] Inbound messages are never read (code review + no polling loop)
- [ ] `docs/NOTIFICATIONS.md` shows one example message per event

## Hints

One message per event, not per action. A notification stream that mirrors the log is a stream nobody
reads.

## #47 — Account visibility check: search ban, suggestion ban, ghost ban, reply deboosting, with a score

**Milestone:** M3 — hardening and community  
**Labels:** `area/accounts`, `area/observability`, `type/feature`, `milestone/m3`

## Context

"Shadowban" is the popular word, not a status X exposes. The established checkers — shadowban.eu,
Shadowban Radar, TwittrAPI, SocialCal — all do the same thing: compare what the account published with
what a logged-out stranger can find, across four independent checks, and return **clear**,
**restricted** or **unknown** per check instead of one verdict.

This issue adopts that vocabulary. The feature is called a **visibility check**; "shadowban" survives
only as the colloquial label, never as a stored status.

## The checks

1. **Account status** — the profile loads; the account is not suspended, deleted or protected.
   Protected accounts skip the visibility checks and are reported as `protected`, not as restricted.
2. **Search ban** — take up to 10 recent original posts (not reposts) older than 15 minutes, run a
   Latest search for `from:<username>`, and see whether any come back. None returned means
   `restricted`. Anything younger than 15 minutes is excluded because the search index lags, and a
   new post proves nothing.
3. **Search suggestion ban** — search the exact handle in People. Absent from the top 10 is
   `restricted`, with `medium` confidence, because People search only approximates the typeahead.
4. **Ghost ban** — take up to 2 recent replies to other accounts from the last 7 days. Open the parent
   conversation logged out and page it to the end. The reply missing from a conversation that was
   read to the end is `restricted`. A thread too large to finish, or a parent that restricts replies,
   is `unknown`, never `restricted`.
5. **Reply deboosting (QFD)** — the same replies: present when the thread is read in chronological
   order but absent from the default view, or visible only behind "Show more replies", is
   `restricted`.
6. **Sensitive media** — a media-sensitive setting hides posts from some searches and looks exactly
   like a search ban. Detect the setting and report it as its own flag; it must not be counted as a
   search ban.

## Rules

- Three results per check: `clear`, `restricted`, `unknown`. Never `banned`. "No answer", a
  rate-limit or a partial page is `unknown`, never a failure.
- **Confirm before publishing.** A `restricted` result is re-tested before it is written to the
  record or shown as a restriction. A single bad response must not flip an account. The same applies
  to a restriction that seems to have cleared.
- **Score** is the share of **measured** checks that passed, each weighted equally. `unknown` is
  excluded, not averaged in as a pass or a fail. If nothing could be measured, the score is blank and
  the visibility state is `not-measurable`.
- **Account status** is one of `active`, `suspended`, `protected`, `logged-out`, `unknown`.
- **Health bands** for warm-up (#48): `good` 80+, `ok` 50-79, `poor` <50. `suspended`, `protected`
  and `logged-out` override the band.
- Read-only. No post, reply, follow, like or message is created to test anything.
- One check per account per 24 hours, jittered; `--health <id>` ignores the cache once.
- The record stores which checks ran, what each returned, the confidence and the timestamp. It does
  not store a single boolean called "shadowbanned".

CLI: `--health` (masked table: status, score, band, per-check results), `--health <id>` (detail),
`--json`.

## Acceptance criteria

- [x] Suspended, deleted and protected pages each map to their own status (fixture tests)
- [x] A post that exists but never appears in `from:` search yields `search-ban: restricted` (fixture)
- [x] A post younger than 15 minutes is not used as evidence (test with a fake clock)
- [x] An absent People result yields `suggestion-ban: restricted` with `medium` confidence (fixture)
- [x] A reply missing from a fully paged thread yields `ghost-ban: restricted` (fixture)
- [x] A thread that cannot be read to the end yields `unknown`, never `restricted` (fixture)
- [x] A reply in chronological order but absent from the default view yields
      `deboosting: restricted` (fixture)
- [x] A sensitive-media account is flagged, not reported as search-banned (fixture)
- [x] One restricted response is not enough to publish; a re-test is required (test)
- [x] The score excludes `unknown` and is blank when nothing was measured (test)
- [x] No write action exists in the module (grep test for POST/PUT/DELETE)
- [x] The 24-hour cache prevents a second check (test with a fake clock)
- [x] `docs/HEALTH.md` documents every check, its confidence and what cannot be detected

## Hints

The four checks follow the public methodology of shadowban.eu and Shadowban Radar. They are
observations from one logged-out vantage point, not X's internal state. Say "restricted" or "signal",
never "banned", and keep `unknown` distinct from both.

Search-visible is not the same as reachable: a post can pass search and still be ranked down. That is
out of scope here, because measuring ranking needs data this tool does not have.

## #48 — Warm-up plan after creation: optional, session-wide, operator-sourced follows and likes, range/choices/fixed counts and daily caps

**Milestone:** M3 — hardening and community  
**Labels:** `area/accounts`, `area/identity`, `type/feature`, `milestone/m3`

## Context

Warm-up is **optional** and is configured **once for the whole session**, not per account. The
sources, counts, pick modes, caps and approval mode are chosen once; every account in that session
uses the same plan, and an individual account cannot override it. The operator may still skip the
phase for the session, and doing so never marks an account incomplete.

When it does run, the operator defines both the **source** and the **count**. The tool never discovers
targets on its own: every follow comes from a pool the operator saved, a list X showed during signup,
the public following list of a reference account the operator names, or the operator's own earlier
accounts. Every like comes from a feed surface the operator enabled. Randomness only chooses *within*
that operator-defined set.

This is the difference between a fenced warm-up and an engagement bot: the fence is the operator's,
and the tool cannot widen it.

## Task

1. **Mode, set once for the session.** `warmup.mode: "off" | "ask" | "auto"`, default `"ask"`.
   - `off`: never follows, never likes for any account in the session; accounts still complete.
   - `ask`: shows the resolved session plan — sources, counts and the exact targets per account — and
     waits for approval.
   - `auto`: uses the saved session plan and one approval, not one per action and not one per
     account. A changed source, count, pick mode or target pool invalidates that approval.

   The session plan is one object. There is no per-account warm-up override: changing the plan for
   one account means changing it for the whole session, and the change is recorded once.

2. **Shared count object** for follows and likes:

   ```json
   { "count": { "mode": "range", "min": 1, "max": 5 } }
   { "count": { "mode": "choices", "choices": [1, 3, 5, 7] } }
   { "count": { "mode": "fixed", "value": 5 } }
   ```

   `range` picks a uniform integer between `min` and `max` inclusive. `choices` picks one value from
   the list. `fixed` uses exactly that number. `0` means the stage is skipped, not failed.

3. **Follow sources.** All optional, all operator-defined:

   ```json
   {
     "follows": {
       "enabled": true,
       "count": {"mode": "range", "min": 1, "max": 5},
       "total_max": 30,
       "sources": {
         "saved_pool": {"enabled": true, "path": "data/warmup-follows.txt"},
         "signup_suggestions": {"enabled": true},
         "reference_accounts": {"enabled": false, "handles": ["@model"], "max_per_reference": 50},
         "previous_accounts": {"enabled": false, "max_accounts": 3},
         "manual": {"enabled": true}
       },
       "mix": "any"
     }
   }
   ```

   - `saved_pool`: one handle per line, `#` comments, trimmed, deduped.
   - `signup_suggestions`: handles captured from the recommendation screen during onboarding. If the
     operator skipped that screen, the source is empty and is skipped with a notice.
   - `reference_accounts`: read the **public** following list of the named model accounts, sample up
     to `max_per_reference` from the first few pages, and never follow the reference account itself.
     A private following list is `E-WARMUP-REFERENCE-PRIVATE`, not a silent empty result.
   - `previous_accounts`: the following list of accounts already in the account record, only those
     with a valid saved session, sampled across at most `max_accounts`.
   - `manual`: the operator pastes or selects handles at approval time.
   - `mix`: `"any"` unions the enabled sources and shuffles; an object of weights
     (`{"saved_pool": 2, "reference_accounts": 1}`) biases the draw.

4. **Like sources.** Same rule: only surfaces the operator enabled.

   ```json
   {
     "likes": {
       "enabled": true,
       "count": {"mode": "choices", "choices": [1, 3, 5, 7]},
       "total_max": 100,
       "pick": {"mode": "first_n"},
       "sources": {
         "home_first": true,
         "home_refresh": true,
         "home_after_follow": true,
         "search_keywords": {"enabled": false, "keywords": []},
         "approved_profiles": true,
         "mix": "any"
       }
     }
   }
   ```

   - `home_first`: the home timeline as first loaded.
   - `home_refresh`: after one explicit refresh.
   - `home_after_follow`: home refreshed after the follow stage; only available when follows ran.
   - `search_keywords`: one or more operator keywords; only posts returned for those keywords, at most
     two pages each.
   - `approved_profiles`: profiles of accounts followed in this plan, or handles listed in
     `data/warmup-like-profiles.txt`.
   - `mix`: sample across the enabled sources.

   **Pick modes:** `first_n` takes the first N eligible items in load order; `random_n` takes N
   distinct items uniformly; `positions` takes only the 1-based positions listed, for example
   `{"mode": "positions", "positions": [1, 3, 5, 7]}`.

   **Eligibility:** original posts by default; no replies, reposts, quotes, ads, promoted posts, the
   account's own posts, or anything already liked. Sensitive media is excluded unless
   `likes.allow_sensitive` is true.

5. **No invented targets.** A follow must appear in at least one enabled source. A like must come from
   an enabled surface. There is no keyword-to-follow path and no "find similar accounts" path.

6. **Randomness.** Every choice is seeded from `account_id`, day, stage and a recorded nonce. The
   resolved list, the seed and the source of each target are written to the account record (#37) and
   the run log. Uniform selection; no weighting by follower count or engagement.

7. **Approval.** `warmup.approval: "batch" | "per_action"`, default `"batch"`, chosen once for the
   session. A batch shows the resolved handles/posts, their source and the count for the account
   being warmed, and waits. `per_action` pauses before each follow or like. `auto` still needs the
   session-plan approval. There is no `"none"` value: no action without an approval record.

8. **Caps are hard, and part of the session plan.** Per account per day: follows ≤ 20, likes ≤ 50,
   total actions ≤ 75, for every account in the session. A configured min/max above the ceiling is
   refused with `E-WARMUP-CAP` before anything runs. Daily counters reset at local midnight,
   jittered. No background scheduler; `--warmup --due` lists what is ready now.

9. **Skipping is success.** `--no-warmup` skips warm-up for the session. `enabled: false`, a zero
   count, or every source empty marks the stage `skipped` with a reason. It never marks the account
   failed.

10. **Health gate.** Start only if the visibility result (#47) is `good` or `ok`; `poor` requires an
    operator override; `suspended` or `logged-out` refuses.

11. **Stage tracking.** `warmup_stage`, `warmup_history` and daily counters live in the account record
    (#37). A restart continues at the next uncompleted action and never replays one.

12. **CLI.** `--warmup` shows due stages and the resolved session plan and asks for approval;
    `--warmup --dry-run` shows counts, sources and targets without acting; `--warmup --show-config`
    prints the one session plan; `--no-warmup` skips warm-up for the session. There is no
    `--warmup --account` option, because the plan is not per account.

## Acceptance criteria

- [ ] `off` and `--no-warmup` perform no follow or like action (test)
- [x] A zero count and an empty source set mark the stage `skipped`, not failed (test)
- [x] `range` is uniform inside `min`/`max`; `choices` only returns listed values; `fixed` is exact
      (property tests)
- [x] `first_n`, `random_n` and `positions` select the documented items (fixture tests)
- [x] A follow cannot come from outside the enabled sources (test with a decoy handle)
- [x] A like cannot come from an unenabled surface (test with a fixture page set)
- [x] A private reference following list raises `E-WARMUP-REFERENCE-PRIVATE` (test)
- [x] The reference account itself is never followed (test)
- [x] Replies, reposts, ads, own posts and already-liked posts are excluded (fixture tests)
- [x] Sensitive media is excluded by default (fixture test)
- [x] No follow or like happens without an approval record (test)
- [x] A changed source or count invalidates the saved `auto` approval (test)
- [x] The daily ceiling refuses an oversized plan before acting (test)
- [x] One session plan drives every account and no per-account override exists (test)
- [x] The same seed produces the same resolved list (test)
- [x] The stage survives a restart and never repeats an action (test)
- [x] No post, DM, repost or quote path exists (grep test)
- [x] `docs/WARMUP.md` documents every source, pick mode, cap and the approval model

## Hints

"Follow a random number between 1 and 5" is a count, not a licence to find strangers. The pool is
still the operator's: saved handles, signup suggestions, a named model account's public following
list, or the operator's own earlier accounts.

`home_first`, `home_refresh` and `home_after_follow` are three different snapshots of the same feed.
Record which one was used, because "why did it like that post" should have an answer.

A missing source is not an error. Skip it, say so, and continue with the sources that remain.

Warm-up is a session policy, not an account setting. Store it once in the session config, show it
once, and apply it to every account; do not grow a per-account override that makes two accounts in
the same session behave differently.

## #61 — xray: read-only account sampler and local store

**Milestone:** M2 — MVP  
**Labels:** `area/browser`, `area/cli`, `type/feature`, `milestone/m2`

## Context

The prelim needs a second, read-only tool: given a public account that is growing, explain what it
is doing. The operator points at one account, the tool records the public facts, and everything
after that is local analysis. It is the mirror image of the signup assistant: it never posts,
follows, likes or messages.

The audited repositories in this project scrape aggressively, download media and republish it. This
issue draws the line: public facts, one account per operator action, no media files.

## Task

1. **Package and command.** `consent_signup.lab` with a separate console script `xray`. Same
   distribution and CI, but its own command, data directory (`data/research/`) and docs. It imports
   `consent_signup.redact` and nothing from the browser or signup code.

2. **Sample model.** Dataclasses: `Profile`, `Post`, `Media`, `Sample`.
   - `Profile`: handle, display name, bio, location text, website, joined date, followers,
     following, post count, verified, avatar/banner present, `based_in`
     (continent/country/region) and `based_in_source` (`about-panel`, `profile-field`, `unknown`).
   - `Post`: id, url, kind (`post` | `reply` | `repost` | `quote`), caption, `posted_at` (UTC),
     counts (reply/repost/like/quote/view, each `int | None`), media, hashtags, mentions, links,
     `is_pinned`.
   - `Media`: position (1-based), type (`image` | `video` | `gif`), width, height, aspect ratio
     (`4:5`), `aspect_source` (`natural` | `rendered` | `unknown`), duration, alt text.
   - Every field that can be absent is `None`, never a guessed zero.

3. **Store.** `data/research/<handle>/profile.json`, `posts.jsonl`, `samples/<timestamp>.json`.
   Captions and public counts only. **No media bytes, no avatars, no cookies, no HTML.** A sample
   is additive: re-sampling appends a snapshot so growth can be measured later.

4. **Offline parse.** `parse_profile(payload)` and `parse_posts(payloads)` accept the JSON-ish
   structure the browser layer will hand over, so the whole pipeline is testable from a fixture
   with no network. An unknown handle shape is `E-LAB-INVALID`.

5. **CLI.** `xray sample --from fixture.json [--out data/research]`, `xray show HANDLE [--json]`,
   `xray list`. A live `xray sample HANDLE` is wired when the browser layer lands (#6/#14) and
   stays one account per invocation.

6. **About panel honesty.** X shows "About this account" only for some accounts. `based_in_source`
   records whether the value came from the panel, a profile location field, or nowhere. Never infer
   a country from a language or a name.

## Acceptance criteria

- [ ] A fixture sample round-trips through the store unchanged
- [ ] Re-sampling appends a snapshot and does not overwrite the first
- [ ] No media file is written, ever (test)
- [ ] A missing count stays `None`, not `0` (test)
- [ ] `based_in_source` is `unknown` when the panel is absent (test)
- [ ] `xray show` redacts emails and tokens but does not alter public captions
- [ ] `docs/XRAY.md` explains the read-only boundary

## Hints

The interesting data is the timestamp, the format and the hook, not the media file. Refusing to
download media is what keeps this tool defensible.

## #62 — xray: growth report from a saved sample

**Milestone:** M2 — MVP  
**Labels:** `area/observability`, `area/cli`, `type/feature`, `milestone/m2`

## Context

A sample is a pile of posts. The value is in the pattern: when the account posts in its own
timezone, which formats travel, how long the hook is, and what the outliers share.

This issue is the analysis half: deterministic arithmetic over a saved sample, no network and no
model.

## Task

1. **Time zones.** Every post stores UTC. The report also shows the account's local time, derived
   from `based_in` through a small fixed country -> IANA zone table (fallback `unknown`, never a
   guess), and West Africa Time (UTC+1). A 23:40 UTC post is 00:40 WAT the next day and, for an
   account based in Australia/Sydney, 10:40 the next day; the report says which day.

2. **Engagement.** Per post: `(likes + replies + reposts + quotes) / followers`, and
   `views / followers` when views exist. Report median, p10/p90 and the number of posts with
   missing metrics. Never treat a missing metric as zero.

3. **Cadence.** Posts per week, median gap, longest gap, weekday x hour histogram in both zones,
   and a "top slot" list: the three local hours with the highest median engagement, with `n` behind
   each.

4. **Format mix.** text only / single image / carousel / video / quote / repost. For each: share of
   posts, median engagement and median caption length. Carousel length distribution.

5. **Hooks.** The first line of the caption, bucketed by a small transparent taxonomy: question,
   number, bold claim, story, list, how-to, CTA, other. Record the rule that fired. No model.

6. **Outliers.** The top decile by engagement against the account median; list shared properties
   (format, hook, hour, caption length) as counts, not adjectives.

7. **Growth.** With two or more samples, followers/day and posts/day between first and last; with
   one sample, print `single sample: no growth signal` instead of inventing one.

8. **CLI.** `xray report HANDLE [--json] [--zone Africa/Lagos]`, and `xray compare A B` reusing the
   same rows.

## Acceptance criteria

- [ ] A fixture with known counts produces hand-checked medians and percentiles
- [ ] A 23:40 UTC post shows the correct next-day local and WAT time
- [ ] An unknown country leaves local time as `unknown`, not UTC
- [ ] Missing metrics are excluded and counted, not zeroed
- [ ] A single sample prints the no-growth line
- [ ] `docs/XRAY.md` shows one real report

## Hints

Percentiles on ten posts are noise. Print `n` next to every number so the reader can see when a
claim is thin.

## #63 — xray: redacted AI brief for virality analysis

**Milestone:** M2 — MVP  
**Labels:** `area/observability`, `area/cli`, `type/feature`, `milestone/m2`

## Context

The last button in the operator's flow: send the account to a model and ask what is working. The
tool should not call a model by itself — provider choice, cost and key handling belong to the
operator — but it should produce the exact, compact, redacted brief that makes the answer useful.

## Task

1. **Brief builder.** `build_brief(sample, report)` returns a `Brief` with `system`, `prompt`,
   `schema` and `facts`. `facts` is the computed numbers, not the raw sample. At most 30
   representative captions, truncated to 200 characters, with handles and links removed.

2. **Questions.** The prompt asks for content pillars, hook patterns, posting cadence in the
   account's local time, format mix to keep or drop, three things not to copy, and a seven-day plan
   for a new account in the same niche. It must say "do not copy the posts; describe the pattern".

3. **Redaction.** The brief passes through `redact()`; emails, tokens and OTP-shaped strings never
   reach the model. A test asserts it.

4. **Provider injection.** `analyse(brief, provider)` takes `Callable[[str], str]`. No provider is
   bundled. `xray brief HANDLE --out brief.md` writes the prompt and stops.

5. **Output.** `xray brief HANDLE [--out PATH] [--json]` prints or writes plain Markdown/JSON; the
   file is never uploaded.

## Acceptance criteria

- [ ] The brief contains the computed facts, not the raw sample
- [ ] No email, token or OTP appears in the brief
- [ ] At most 30 captions, each at most 200 characters (test)
- [ ] `xray brief` never calls a provider (test with one that fails if called)
- [ ] `docs/XRAY.md` shows one complete brief

## Hints

A model given 500 posts will summarise; a model given the medians, the top decile and 30 hooks will
explain. Send the second thing.

## #64 — warm-up planner: a readable day-by-day budget

**Milestone:** M2 — MVP  
**Labels:** `area/state`, `area/cli`, `type/feature`, `milestone/m2`

## Context

#48 defines warm-up as a session policy: one plan, no per-account override. What is missing is the
thing that turns "14 days, gentle" into a concrete schedule the operator can read before anything
runs.

This issue is the planner only. It is deterministic, offline and safe to run today; the runner is
#65.

## Task

1. **Inputs.** `WarmupRequest(days, accounts, timezone, active_hours=(9, 22), curve, seed,
   follows_per_day=20, likes_per_day=50, actions_per_day=75, rest_days=())`.
   - Defaults come from #48 and are hard ceilings: no plan may exceed them, whatever the curve says.
   - `days=0` means skip warm-up entirely and returns an empty plan, not an error.

2. **Ramp.** Day 1 starts at 20% of the ceiling and rises linearly to 100% by day
   `min(7, days)`, then holds. `gentle` halves the first three days; `assertive` reaches 100% on day
   3. Rest days carry zero actions and are marked, not removed.

3. **Schedule.** For each day: follow count, like count, browse minutes and local time slots inside
   `active_hours`, jittered from `seed`. Follow and like budgets are separate; total actions never
   exceed `actions_per_day`.

4. **Per account.** The plan is identical for every account except the time jitter, derived from
   `seed + account_index`, so two accounts do not act in lockstep. There is no per-account override,
   by design (#48).

5. **Output.** `consent-signup warmup plan --days 14 --accounts 5 [--json]` prints a table;
   `--out plan.json` saves it; `warmup show plan.json` reprints it. No browser, no state, no
   progress.

6. **Validation.** `days < 0`, `active_hours` outside 0-24, `follows_per_day > 20`,
   `likes_per_day > 50`, `actions_per_day > 75` are `E-WARMUP-LIMIT` with the ceiling named. A plan
   that would exceed the daily total is refused, not silently clipped.

## Acceptance criteria

- [ ] `days=0` returns an empty plan and exit `0`
- [ ] No day exceeds 20 follows, 50 likes or 75 actions (property test over seeds and curves)
- [ ] Day 1 is at most 20% of the ceiling on `steady`
- [ ] Two accounts get different jitter but identical counts
- [ ] Rest days have zero actions
- [ ] A ceiling above #48's limit is refused with the limit in the message
- [ ] `docs/WARMUP.md` shows one 14-day table

## Hints

A warm-up plan is a budget, not a script. If the operator cannot read the whole plan on one screen,
it is too complicated.

## #65 — warm-up runner: spend the plan, one account at a time

**Milestone:** M3 — hardening and community  
**Labels:** `area/browser`, `area/state`, `type/feature`, `milestone/m3`

## Context

#64 produces the plan. This issue spends it: one account at a time, through the same step engine
and browser layer as signup, with the same take-over rules. It is deliberately last, because a
runner without the browser layer is a fiction.

## Task

1. **Execution.** `consent-signup warmup run --plan plan.json --account <id>` walks the day's slots
   in order, follows from the operator-approved target sources (#48), likes from the chosen
   surfaces, and stops at the day's budget.

2. **State.** `data/warmup/<account_id>.json` records the plan hash, day index, actions done today
   and the last completed slot. A restart resumes. A changed plan hash is
   `E-WARMUP-PLAN-CHANGED` instead of mixing two schedules.

3. **Take-over.** A challenge, checkpoint, CAPTCHA or rate-limit notice pauses the run and hands the
   page to the operator. The runner never retries through a challenge and never solves one.

4. **Caps are enforced twice.** The planner refuses an over-limit plan; the runner also refuses to
   spend past the ceiling if the state file says the budget is gone. A corrupt state file is
   `E-WARMUP-STATE`, not a fresh start.

5. **No content.** Warm-up follows and likes only. Posting, replying and messaging are out of scope;
   first posts would be a separate, explicit feature.

6. **Dry run.** `--dry-run` prints the next slot and the remaining budget without opening a browser.

## Acceptance criteria

- [x] A plan with three slots runs three slots and stops (fake browser)
- [x] A restart resumes at the next slot and does not repeat one
- [x] A changed plan hash is refused
- [x] A challenge pauses and does not retry
- [x] The runner refuses to exceed the daily budget even with a tampered state file
- [x] `--dry-run` opens no browser
- [x] `docs/WARMUP.md` explains the resume and pause rules

## Hints

The runner is where warm-up becomes automation. Keep the operator's hands on the wheel: one account,
visible browser, stop on anything unexpected.

## #66 — Multi-inbox session picker: choose Gmail inboxes and alias trick per session

**Milestone:** M2 — MVP  
**Labels:** `area/state`, `type/feature`, `milestone/m2`

## Context

Issues #27 and #28 implement one Gmail inbox with alias generation. The operator may own several
inboxes and wants to choose at the start of a session which to use, and whether to use dot aliases
(default), plus tags, or both.

## Task

1. A file `data/mailboxes.txt` lists the operator's inboxes (`label=address` or just `address`).
2. `consent-signup --mail-pick` reads the list and lets the operator choose:
   - which inboxes (`all`, `1,3`, labels, addresses, or interactive)
   - which alias trick: `dot` (default), `plus`, or `both`
3. The plan is saved to `data/mailplan.json` and reused for the session.
4. Several selected inboxes share the work round-robin.
5. Each alias knows its inbox, so the code reader connects to the mailbox that actually received
   the message.
6. Each inbox has its own app password in the keyring (`consent-signup/mailbox:<identity>`).
   The old shared `consent-signup/mailbox` entry is the single-inbox fallback.

## Acceptance criteria

- [ ] The operator lists every Gmail inbox they own in a file
- [ ] At session start, they pick which inboxes to use (one or several)
- [ ] Each inbox can use dot aliases, plus tags, or both, chosen once per session
- [ ] The plan is saved and reused; no per-account override
- [ ] Several selected inboxes share the work round-robin
- [ ] Each alias knows its inbox; the code reader connects to the right mailbox
- [ ] Each inbox has its own app password in the keyring
- [ ] The old shared keyring entry is the single-inbox fallback

## Hints

Reuse `consent_signup.aliases.AliasGenerator` for the dot/plus generation. The trick choice
belongs in `AliasGenerator` so the generator never mixes tricks mid-session. `consent_signup.cli`
already has `--mailbox-check`; extend it to prefer the per-inbox keyring ref.

