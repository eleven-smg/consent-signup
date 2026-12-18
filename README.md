# consent-signup

**A visible, user-authorized signup assistant for X (Twitter) — built as a testable open-source contribution project.**

[![CI](https://github.com/eleven-smg/consent-signup/actions/workflows/ci.yml/badge.svg)](https://github.com/eleven-smg/consent-signup/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Status: pre-alpha](https://img.shields.io/badge/status-pre--alpha-orange.svg)](docs/ROADMAP.md)

> **Status: pre-alpha.** The state machine, redacting logger, dry-run CLI, email queue, account
> record and password vault exist and are tested. The visible driver runs only the email step; the
> remaining steps wait for verified selectors. See [docs/ROADMAP.md](docs/ROADMAP.md) and the
> [issue backlog](issues/backlog.md) for what is planned and in what order.

---

## Why this exists

Automated account creation is a crowded, mostly hostile corner of GitHub. After auditing eleven
public "X account creator" repositories, the same failures repeat: credentials hardcoded or
committed, unbounded `sleep()` calls, selectors pinned to one UI language, captcha solved by
paying a solver API, and no way for the human to pause or take over. Three of the eleven no longer
run at all; two contain leaked Twilio and 2Captcha keys; one ships real generated accounts with
plaintext passwords.

This project takes the opposite position:

| Principle | What it means here |
| --- | --- |
| **Visible** | A headed browser only. No headless mode, no hidden automation. |
| **Authorized** | Every step is gated on an explicit user action. Unattended mode pauses for every decision. |
| **No hidden bypass** | CAPTCHA is solved by the operator, or through the `auto` path the operator switched on and left on — with a budget, a record, a pinned extension and the browser on screen. The provider client is not wired yet; the shipped extension observes only. |
| **No leaks** | Secrets live in a local vault; logs are redacted by default; CI runs secret scanning. |
| **Testable** | Selectors, states and redaction rules are covered by unit and fixture tests. |

It is deliberately a *contribution project*: small, documented decisions, labelled issues, and a
review path that a first-time contributor can follow. It is not affiliated with X Corp.

## Setup

```console
$ python -m pip install -e ".[dev]"
$ python -m consent_signup --dry-run
$ consent-warmup plan --days 14 --accounts 5
$ xray list
```

Optional extras: `.[secrets]` for the OS keyring, `.[profiles]` for avatar checks, `.[browser]` for
the browser layer. If a step fails, read [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) before
changing anything; each row names the check and the output it should produce.

### Try it without installing anything

The repository ships a dev container, so the suite runs on a machine with nothing but Docker or a
browser:

- **GitHub Codespaces.** Open the repository, click **Code**, then **Codespaces**, then **Create
  codespace on main**. The image builds once, installs the package with the dev and browser extras,
  and drops you in a terminal where `pytest -q` and `python -m consent_signup --dry-run` both work.
- **Local Docker.** From the repository root: `docker build -f .devcontainer/Dockerfile -t
  consent-signup:dev .` then `docker run --rm consent-signup:dev`. The default command is `pytest -q`.
- **VS Code.** Install the Dev Containers extension, then **Reopen in Container**.

The base image is pinned by digest in `.devcontainer/Dockerfile`, and a CI job builds the same image
and runs the suite inside it, so the container path is verified on every pull request rather than
described. Playwright's Chromium is baked into the image, not downloaded on first use.

## What works today

```console
$ python -m consent_signup --dry-run
consent-signup 0.1.0 - dry run, no browser will be launched
step map: email -> captcha -> verify -> birthday -> signup -> profile -> notifications -> review
transitions: idle -> running
  [ ] email          collect an address the user controls
  ...
  final state: done
  completed:   email, captcha, verify, birthday, signup, profile, notifications, review
```

- `consent_signup.state` — the run state machine (`idle`, `running`, `paused`, `takeover`,
  `failed`, `done`) with guarded transitions, atomic JSON checkpoints and `--strict` schema
  checking.
- `consent_signup.redact` — a redacting log filter for emails, OTPs, bearer tokens, `auth_token`
  cookies and API keys, applied on write and on read.
- `consent_signup.events` — an append-only, redacted `events.jsonl` log and a `Sensitive` wrapper
  that masks itself in `str()` and `repr()`.
- `consent_signup.cli` — `--dry-run`, `--map`, `--failures`, `--report <checkpoint.json>`, `--vault <emails.txt>`,
  `--usernames <usernames.txt>`, `--accounts [path]`, `--export`, `--reveal`,
  `--profile-preview <seed>`, `--egress`, `--egress-check`, `--mailbox-check`, `--session-check`,
`--worker-plan`,
  `--diagnose`, `--json`, `--strict`, and a documented exit-code contract
  ([docs/CLI.md](docs/CLI.md)).
- `consent_signup.stepmap` — `--map`, a terminal control surface for the eight steps: take over one
  row, hand it back or continue at the next step, skip, enter at any step, mark a row stuck, and
  pause into a checkpoint on `quit` ([docs/STEPMAP.md](docs/STEPMAP.md)).
- `consent_signup.consent` — the consent gate: one operator action authorises one move
  on one step, for 120 seconds, once ([docs/CONSENT.md](docs/CONSENT.md)).
- `consent_signup.failures` — one code, one plain sentence, one run state for every
  failure, with an explicit retry rule and a generated `docs/FAILURES.md` that a test
  keeps in step with the module ([docs/FAILURES.md](docs/FAILURES.md)).
- `consent_signup.vault` — a file-backed email queue with an atomic sidecar, expiring reservations, a
  lock file and bounded alias generation ([docs/VAULTS.md](docs/VAULTS.md)).
- `consent_signup.aliases` — Gmail validation, delivery identity, dot streaks and seeded plus tags.
- `consent_signup.accounts` — an append-only account record that stores a keyring reference, never a
  password, and folds to the latest state per account ([docs/ACCOUNTS.md](docs/ACCOUNTS.md)).
- `consent_signup.passwords` — generated passwords or a supplied pool assigned in shuffled rounds,
  reuse on by default, values in the OS keyring, and a plaintext fallback refused
  ([docs/VAULT.md](docs/VAULT.md)).
- `consent_signup.usernames` — a resumable name queue with a cursor by name, taken-name skipping and
  a seeded generator for when the list runs out ([docs/VAULTS.md](docs/VAULTS.md)).
- `consent_signup.profiles` — deterministic display name, birthdate, bio and avatar from local files,
  with skip and regenerate per field ([docs/PROFILES.md](docs/PROFILES.md)).
- `consent_signup.totp` — optional 2FA, off by default, with a locally generated secret,
  RFC 6238 codes and keyring-only storage ([docs/VAULTS.md](docs/VAULTS.md)).
- `consent_signup.diagnostics` — a local five-file failure bundle with a blanked DOM and a
  10 MB cap ([docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)).
- `consent_signup.notify` — opt-in Telegram or Discord messages for run events, with keyring-only
  credentials and a redacted payload, and no inbound path ([docs/NOTIFICATIONS.md](docs/NOTIFICATIONS.md)).
- `consent_signup.egress` — a direct/proxy switch and a sticky, saveable account-to-proxy plan
  with a health filter ([docs/EGRESS.md](docs/EGRESS.md)).
- `consent_signup.egress_health` — proves the chosen route before the first step (direct, one proxy
  or an existing VPN tunnel), refuses a silent fallback or a missing tunnel, and fixes the route for
  the run ([docs/EGRESS.md](docs/EGRESS.md)).
- `consent_signup.export` — a redacted `export.jsonl` per run whose lines are re-scanned before
  anything is written ([docs/CLI.md](docs/CLI.md)).
- `consent_signup.lab` — `xray`, a read-only research tool for one public account at a time:
  sample, growth report and a redacted brief for a model you choose. No media is ever downloaded
  ([docs/XRAY.md](docs/XRAY.md)).
- `consent_signup.warmup` — `consent-warmup`, a deterministic day-by-day follow/like budget with
  hard session ceilings, rest days and per-account jitter, plus a state file, resume rule and
  budget-enforcing runner core ([docs/WARMUP.md](docs/WARMUP.md)).
- `consent_signup.browser` — `consent-browser`, the visible browser layer: a headed Playwright
  driver that fills the email step and stops before submit without a consent action, a page-state
  classifier, fail-safe CAPTCHA detection (`consent-browser captcha`) with a restart-safe paused
  reason and terminal continue control, a saved `off`/`manual`/`auto` switch with budgets, a
  checksum-pinned detection-only extension, and secret-free solve accounting in `--report`
  (`captcha-mode`, `captcha-extension`), a locale-independent field resolver (stable attributes
  first, `en`/`fr` labels second, `E-SELECTOR-MOVED` instead of a guess), one selector checklist
  (2 of 24 verified on a live page), a structural recorder (`consent-browser record`) that saves
  what a page offers without ever saving a value, one isolated profile per account
  (`consent-browser profiles`, refused inside your own browser data), and a scripted step-map
  rehearsal with take-over and resume ([docs/BROWSER.md](docs/BROWSER.md)).
- `consent_signup.warmup.session` — one warm-up plan for the whole session, with
  `range`/`choices`/`fixed` counts, three pick modes, follow targets that can only come
  from an enabled operator source, like eligibility, hard daily caps, seeded targets and
  an approval record that a changed plan invalidates ([docs/WARMUP.md](docs/WARMUP.md)).
- `consent_signup.visibility` — a visibility check, not a "shadowban" verdict: four
  read-only checks return `clear`, `restricted` or `unknown`, a restriction is re-tested
  before it is published, the score excludes `unknown`, and one check per account per day
  is jittered ([docs/HEALTH.md](docs/HEALTH.md)).
- `consent_signup.mailbox` — an IMAP reader that logs in with an app password at connect time,
  selects the folder read-only and matches a code to the exact alias that received it
  ([docs/MAILBOX.md](docs/MAILBOX.md)).
- `consent_signup.session` — one run, one profile directory, one process, torn down on every path,
  with a test that fails on a system-wide kill ([docs/SESSION.md](docs/SESSION.md)).
- `consent_signup.signup_email` — a registered address costs one address, not one run: the
  email step marks it `failed` with reason `registered`, reserves the next one and pauses
  after three collisions ([docs/VAULTS.md](docs/VAULTS.md)).
- `consent_signup.concurrency` — parallel workers off by default, bounded by live proxies and
  by measured free memory instead of a fixed cap, with the arithmetic printed before
  anything starts ([docs/CONCURRENCY.md](docs/CONCURRENCY.md)).
- `consent_signup.workers` — the pool that runs that decision: one slot per worker with its own
  profile, checkpoint and proxy label, `stop_all()` that stops intake and lets the running step
  finish, one failing worker that leaves the others alone, one global CAPTCHA gate and one lock in
  front of vault reservations ([docs/CONCURRENCY.md](docs/CONCURRENCY.md)).
- `consent_signup.unattended` — `--headless` refused at the CLI and below it, and the pause matrix
  that names every reason an unattended run must stop instead of guessing
  ([docs/SAFETY.md](docs/SAFETY.md#why-there-is-no-headless-mode)).
- `consent_signup.stepview` + `consent_signup.stepwindow` — the step map in a real Tk window:
  per-row buttons, keyboard-only control, a close that pauses into a checkpoint, and a refusal with
  `E-UI-NO-TOOLKIT` where there is no display ([docs/STEPMAP.md](docs/STEPMAP.md)).
- `consent_signup.liveview` — one thumbnail a second with input values painted out **before**
  downscaling, on the shared clock, so a password never reaches the screen
  ([docs/SAFETY.md](docs/SAFETY.md#why-there-is-no-headless-mode)).

1143 tests collected (1137 passed, 4 skips, 2 live tests deselected), no network or browser in the default suite: `pytest -q`.

The full inventory, with commands and real output, is in
[docs/FEATURE-GUIDE.md](docs/FEATURE-GUIDE.md). A five-minute walkthrough is in
[docs/tour/onboarding.md](docs/tour/onboarding.md).

Everything else is an open issue, on purpose.

## Architecture

```
                 consent gate (human action per step)
                              │
   ┌──────────┐   ┌───────────▼───────────┐   ┌──────────────┐
   │  vault   │──▶│   run state machine   │──▶│ step map UI  │
   │ (local)  │   │ idle/running/paused…  │   │ (take-over)  │
   └──────────┘   └───────────┬───────────┘   └──────────────┘
                              │  checkpoints (JSON, redacted)
                     ┌────────▼────────┐
                     │  browser layer  │  headed only, one profile per run
                     └─────────────────┘
```

Details in [SPEC.md](SPEC.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Decisions are recorded in [docs/adr/](docs/adr/).

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md), then pick an issue labelled
[`good first issue`](https://github.com/eleven-smg/consent-signup/labels/good%20first%20issue).
Comment `/claim` to be assigned. The backlog is published from
[issues/backlog.md](issues/backlog.md), so the issue text is reviewable in a pull request before it
becomes a GitHub issue.

## Safety

This tool assists a consenting adult in operating their own account. It does not hide its work, does
not run headless, and does not store anyone else's credentials. Read
[docs/SAFETY.md](docs/SAFETY.md) and [docs/PRIVACY.md](docs/PRIVACY.md) before contributing.
Security reports: see [SECURITY.md](SECURITY.md).

## License

MIT — see [LICENSE](LICENSE).
