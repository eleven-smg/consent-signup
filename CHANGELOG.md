# Changelog

All notable changes are recorded here. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versions follow [SemVer](https://semver.org/).

## [Unreleased]

### Changed

- **Address refusal, face-liveness challenge and existing-account prompts are classified.** The
  2026-12-18 live diagnostic runs added an `address-refused` stop state ("Sorry, something is not
  right. Please try using a different method to sign up."), a `challenge` rule for X's
  "Confirm you're a human" / `face_liveness` camera check (also a page-level CAPTCHA marker, never
  acted on), and the "Confirm your account" / "Use password" branch as `login-form`. Fixtures:
  `tests/fixtures/refusal-2026-12-18.json` and `tests/fixtures/liveness-2026-12-18.json`.
- **Step map follows the real signup order.** The 2026-12-17 manual signup recording showed the
  actual page sequence, so `STEPS` is now `email → captcha → verify → birthday → signup → profile →
  notifications → review` (8 steps). Privacy preferences are folded into `signup`; the selector
  checklist grows to 24 entries (still **2 verified**, all new ones unverified because only pixels
  were recorded). The six single-digit email code boxes resolve as one `code` field with `boxes=6`
  only when exactly six inputs have `maxlength="1"`; five or seven are refused. A new
  `suspended` page state beats the logged-in home rule, pauses unattended runs, makes
  `consent-browser classify` exit `3`, and stops rehearsal without reporting success.

### Fixed

- **The email step handles stop pages and waits for the single-page app to settle.** A refusal
  (`address-refused`) or suspension already on the page stops `run_email_step` before the field is
  filled or anything is clicked. After a consented click the driver waits, bounded, for the page to
  leave the state it was in before the click instead of naming the stale form as the result. A
  stop, take-over or unknown page is never `ready`, so `consent-browser drive --submit` exits `3`
  when X refuses the address or raises a face-liveness challenge.
- **`consent-browser drive --json` is now accepted.** The drive command already checked `--json`
  when printing its result, but the option was never added to its argument parser, so the
  documented flag failed as an unrecognised argument. One regression test covers the parser.

### Added

- **Multi-inbox session picker (#50).** `consent-signup --mail-pick` reads `data/mailboxes.txt`,
  lets the operator choose one or several inboxes and the alias trick (`dot` default, `plus`, or
  `both`), and saves the plan to `data/mailplan.json`. Several selected inboxes share the work
  round-robin. Each alias knows its inbox, so the code reader connects to the mailbox that actually
  received the message. Each inbox has its own app password in the keyring
  (`consent-signup/mailbox:<identity>`); the old shared `consent-signup/mailbox` entry is the
  single-inbox fallback. 22 new tests covering parsing, round-robin, trick choices, capacity, and
  the per-inbox keyring ref.

- **Live view and minimise/restore (#43).** `liveview.redact_frame` paints the input rectangles
  solid **before** downscaling, so the window never holds an unredacted picture of a password or a
  code (resampling first would smear one into neighbouring pixels). `LiveView` polls a provider on
  the shared `Clock` once a second, keeps the previous picture when there is no new frame, and shows
  "live view unavailable" instead of stopping the run when the provider raises. `StepWindow` gains
  **Minimise** (iconify; the run keeps going), **Restore** (the same window back, no new browser),
  and `attach_live_view(provider)` for the thumbnail; closing the window stops the feed. Missing
  Pillow is `E-LIVEVIEW-NO-IMAGING`, an undecodable frame is `E-LIVEVIEW-FRAME`, and neither falls
  back to an unredacted picture. 17 new tests, including one that reads the pixels of the image the
  window is actually holding. The `--unattended` flag and the browser frame feed are still not built.

- **The step map in a real window (#6).** `consent-signup --map-window` opens a Tk window with the
  same six rows from `STEPS`, per-row buttons and a transcript. Two thin shells keep the rules in one
  place: `stepwindow` draws, `stepview` decides, `StepMap` rules. Only the selected row is actionable
  and the selection follows the run, so `continue` brings the next row's buttons on screen. Buttons
  match the state (active: Take over/Skip; taken over: Hand back/Continue; paused: Resume; CAPTCHA:
  I've solved it — continue; pending: Go to step). Keyboard alone works: arrows, Tab, Shift-Tab,
  Home/End, Enter, `t`/`h`/`c`/`s`, Escape. Closing pauses and saves through the same `finish()` as
  `quit`. No Tk or no display exits `3` with `E-UI-NO-TOOLKIT` and points at `--map`; tkinter is
  imported only inside `open_window`. 39 tests, including real Tk widgets built withdrawn and clicked.
  A driven transcript is in `docs/tour/window-transcript.txt`. Screen recording and wiring the window
  to the live driver are not built.

- **The live-test gate is now a real gate (#12).** `addopts` carries `-m "not live"`, so a plain
  `pytest` no longer collects a test that can open a browser: the two live tests are **deselected**,
  not merely skipped. `pytest -m live` is the only way to select them, and both `CONSENT_LIVE_URL`
  and `CONSENT_LIVE_ACK=i-am-watching` are still required. `tests/test_live_gate.py` proves it by
  collecting the suite in a subprocess (2 deselected by default, exactly those 2 with `-m live`, no
  offline test swept in). Also added `test_the_timeout_is_asserted_without_sleeping`: the driver is
  asked for its 15-second bounded wait, the fake answers at once, and the test fails if the call
  really took five seconds.

- **Contained browser processes (#16, final row).** A browser no longer outlives the run that started
  it. On Windows `session.spawn` puts the child in a job object with
  `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` and never closes the handle, so Windows closes it when the tool
  ends — including a hard kill from Task Manager — and the job kills every process the browser
  spawned. On Linux the child gets `PR_SET_PDEATHSIG` before `exec`, so the kernel kills it when its
  parent dies. Two tests prove it with real processes: a helper launches a child through the same
  `spawn`, the helper is killed outright, and the child must disappear; a plain `Popen` in the same
  scenario survives, which is what makes the test meaningful. macOS has no parent-death primitive and
  is documented as a gap rather than papered over.

- **Unattended headed mode (#43, the half that needs no display).** `consent_signup.unattended`
  holds the refusal and the pause matrix. `--headless` is accepted by the CLI only so it can be
  refused: `drive --headless` and `record --headless` exit `2` with `E-HEADLESS`, and
  `PlaywrightDriver.launch(headless=True)` refuses the same code before Playwright is imported. No
  environment variable is read. `pause_decision` returns every reason a run must stop (a challenge
  when the mode is not `auto`, an identity/checkpoint/rate-limit page, an unknown page, a pending
  consent, a failure that needs a choice) and continues on an ordinary step; a raw observation is
  detected first so "I did not look" cannot be reported as "no challenge". A test greps `src/` for
  `Xvfb`, `xvfb-run` and off-screen window flags. 28 new tests, all offline. The live view, the
  **Restore window** button and `--unattended` itself wait on the visible map in #6 and are not
  documented as if they exist.

- **The bounded worker pool (#44, run-layer half).** `consent_signup.workers` turns a `WorkerPlan`
  into workers: one `Slot` per worker with its own profile (through the identity registry), its own
  checkpoint and its own proxy label, at most `plan.workers` jobs at a time, and a summary grouped by
  worker. `stop_all()` stops intake and lets a running step finish, so its checkpoint stays loadable;
  one worker failing does not stop the others; `with pool.solve():` is a global CAPTCHA gate whose
  peak is 1 by construction; and `reserve_address`/`next_username` hold one pool-wide lock, because
  the vault's own lock refuses rather than waits. Two new codes: `E-WORKER-FAILED` and
  `E-WORKER-EXHAUSTED`. 18 new tests, all offline: concurrency off runs on the calling thread, ten
  slots are distinct, a stop skips queued jobs and does not interrupt a running one, two workers
  never take the same address or name, and only one solve is ever in flight.

- **One isolated browser profile per account (#34).** `consent_signup.identities` keeps a registry
  at `data/identities.state.json` mapping an account id to `.runs/profiles/<account_id>`, the proxy
  label it was created under and two timestamps — no password, no address, no cookie. The isolation
  is a Playwright persistent context, not a Chrome profile: a separate directory means separate
  cookies, localStorage, cache and service workers, with no picker and no shared lock. A profile is
  refused with `E-PROFILE-DIR` when it sits inside — or would contain — the operator's real Chrome,
  Edge, Chromium, Brave or Firefox data, so a reset can never delete real browsing data and no
  browser is ever closed by name. Reusing a profile under a different proxy label is refused with
  `E-PROFILE-ROUTE`, the 51st profile is refused with `E-PROFILE-LIMIT` instead of filling the disk,
  and a reset removes the directory before the entry so a failed removal stays honest.
  `consent-browser profiles [list|reserve|reset|open]` is the control surface; `open` shows one
  context for inspection without starting a run. 28 new tests, including 25 sequential accounts and
  a live two-context cookie test that runs only with both live variables set. The live cookie proof
  is still pending.

- **A recorder that turns a live walk into evidence (#14).** `consent-browser record` keeps one
  headed window open for `--minutes` and writes one JSON file per settled page: the classified
  state, every input and control, and the CSS candidates in the resolver's order (`data-testid`,
  `name`, `autocomplete`, then a visible label). It types nothing, clicks nothing, never reads an
  input's `value`, never stores page text and cuts the query string off the URL, so a capture is
  safe to commit. A page must agree with itself for `--settle` reads before it is saved, so a
  half-drawn form is never recorded; a generated `id` is recorded but never proposed. 16 new tests,
  all against a fake page reader. The live pass on 2026-12-07 showed the flow now lands on
  `https://x.com/i/jf/onboarding/web` with one visible field, `input[name="username_or_email"]`,
  and a password input that stays hidden until the address is submitted.
- **A pinned dev container, tested in CI (#22).** `.devcontainer/` builds on `python:3.12-slim`
  pinned by digest, installs the package with the dev and browser extras, and bakes Playwright's
  Chromium and its system libraries into the image instead of downloading them per rebuild. A
  `devcontainer` CI job builds the image and runs `pytest -q` and `--dry-run` inside it, so the
  documented Codespaces/Docker path is verified on every pull request. `README.md` has a "Try it
  without installing anything" section and `docs/TESTING.md` records that CI and the container share
  a base image.
- **The CAPTCHA switch, budgets and pinning (#33, offline half).** `consent_signup.captcha_policy`
  persists `off` / `manual` / `auto` (default `manual`) plus `max_solves` and
  `max_consecutive_failures` in `data/captcha-settings.json`, atomically and with no key inside;
  unknown fields are rejected. `CaptchaRunPolicy` snapshots the saved mode at a step boundary and
  refuses a mid-call change, a non-auto or wrong-step start, a headless start, a spent budget, two
  consecutive failures, a repeated challenge and an out-of-order finish. `extension/captcha/` is a
  permission-free MV3 detection-only observer pinned by SHA-256 in `PINNED.json`; a missing, extra,
  changed or linked file, a non-MV3 manifest or any permission is `E-CAPTCHA-PIN`.
  `consent-browser captcha-mode` shows, saves and checks the switch without starting a solver;
  `captcha-extension` verifies the package without loading it. The checkpoint records
  `captcha_mode` and typed `SolveAttempt` records (provider, duration, outcome, estimated cost,
  never a token), and `--report` prints the mode, attempts and total cost. `off` and `manual` read
  no key, the extension or a socket. No provider client or token channel is implemented yet; a
  run switched to `auto` can prove it is allowed to start but cannot solve, and the docs say so.
  45 new tests.
- **`drive` obeys the saved CAPTCHA switch (#33).** `consent-browser drive` loads
  `--captcha-settings` before opening a window. `manual` and `off` read no key and no extension;
  `auto` proves the vault key and the pinned directory first, so a missing key exits `3` with
  `E-CAPTCHA-KEY` with no browser, profile or run directory created. A `--submit` run records the
  mode it started under. 2 new tests.
- **Fail-safe CAPTCHA detection and a restart-safe blocked-step control (#5).**
  `consent_signup.browser.captcha` checks visible challenge frames, visible containers and page
  indicators before treating a bounded timeout as a possible challenge. An unrecognised page is
  always `challenge-present`. `consent-browser captcha OBSERVATION.json` runs offline; the visible
  driver stops before typing on a challenge or unknown page. The terminal map's `captcha` command
  pauses at `captcha`, saves `<checkpoint>.captcha.json`, and shows **I've solved it — continue**;
  `solved` resumes at `signup`, while plain `resume` and `enter` cannot bypass it. `--report` includes the saved
  reason. ADR-0005 and `docs/SAFETY.md` now share the exact forbidden behaviours. No solver client,
  key or network path was added; automatic solving remains #33, and a real provider challenge is
  still an honest live-verification limit.
- **Onboarding as seven decided sub-steps (#40).** `consent_signup.onboarding` models avatar,
  bio, topics, follow, notifications, app-download and contact-sync, each with a state and a
  derived action. Only the two profile steps may be automatic; `follow` does nothing without an
  operator selection; the three opt-in screens are always declined. An unknown prompt pauses with
  `E-ONBOARD-UNKNOWN` and `remember` stores a reusable per-platform, per-locale rule. Decisions
  save next to the checkpoint, the step map shows them, and `--report` lists what was done and
  what was skipped. 30 new tests, all against fake pages.
- **A fixture harness with no browser (#12).** `tests/fakes.py` adds `FakePage` and `PageDriver`,
  so the email step runs end to end against a described page; `tests/conftest.py` skips `live`
  tests unless both `CONSENT_LIVE_URL` and `CONSENT_LIVE_ACK=i-am-watching` are set;
  `tests/fixtures/README.md` is the trimming recipe. 10 new tests, including a size and
  forbidden-shape check over every fixture. The remaining HTML fixtures still need a live pass.
- **The driver proves its route first (#25).** `consent-browser drive --egress-config` runs the
  egress check before the run directory exists and passes the proxy to Playwright at context
  level; a dead proxy exits `3` with no window, no profile and no run directory. 2 new tests.
- **`consent-signup --egress-check` (#25).** Prove the route from a config file before a run:
  exit `0` proven, `3` refused, `2` config error, `--json` for the same facts. The password named
  by `password_ref` is read from the keyring, a config with a byte-order mark is read correctly,
  and an HTTP status such as `429` is reported as itself. The default probe endpoint is
  `https://api.country.is/`, which needs no key. 5 new tests.
- **Warm-up session CLI (#48).** `consent-warmup session` inspects and sets the session-wide
  warm-up plan: `--off` skips warm-up entirely, `--show-config` prints the JSON plan,
  `--dry-run` resolves targets without acting. `SessionPlan` and `Count` now round-trip through
  `to_dict`/`from_dict`; the plan fingerprint invalidates approvals on any change. The runner
  still refuses a live run until the browser layer lands (#6/#14).
- **Egress health check (#25).** `consent_signup.egress_health` proves the chosen route before the
  first step: `direct` probes once, `proxy` compares the proxy exit IP with the direct one and
  refuses a silent fallback with `E-EGRESS-DOWN`, and `vpn` checks for a local tunnel interface
  without starting or stopping anything (`E-NETWORK-NO-TUNNEL`). `RunEgress` fixes the route for
  the run (`E-EGRESS-FIXED`), the checkpoint stores mode, credential-free endpoint label, exit IP
  and country, a proxy URL carrying a password is refused, and `playwright_proxy()` returns the
  context-level shape Playwright expects. 20 new tests, including a real probe to a closed local
  port and a source scan proving the module never shells out.
- **The driver runs inside a per-run session (#16).** `consent-browser drive` now generates a
  `drive-YYYYmmdd-HHMMSS` run id, opens the window in `.runs/<run_id>/profile`, refuses a
  directory that already holds a profile with `E-SESSION-EXISTS` before Playwright is imported,
  and removes the profile on exit. `--run-id`, `--root` and `--keep-profile` are the overrides.
  A live smoke left no profile directory and no `chrome.exe` carrying its path. 3 new tests.
- **Visible browser driver, email step (#6).** `consent_signup.browser.driver` and
  `consent-browser drive` open one headed Playwright window with a persistent profile, wait for
  `input[name="username_or_email"]`, fill it, and stop before submit unless `--submit` carries a
  fresh consent action. The enabled check reads whether the visible Continue sits inside a
  `<button>` (X renders the disabled one as a styled `div`); two visible matches raise
  `E-SELECTOR-MOVED`. A challenge, a missing field or a control that never enables is a waiting
  result, not an exception. Playwright is imported only inside `launch`; bundled Chromium is tried
  first and installed Chrome second. Live smoke on 2026-12-06: filled, `control: enabled`,
  `submitted: no`. `pages.py` learns the 2026 onboarding markers (`see what's happening`,
  `select an option below`, `continue with phone`). 20 new tests.
- CI: a `dependency audit` job runs `pip-audit --strict` over the resolved dependency set
  with a documented policy (a fix blocks, a no-fix advisory is recorded with its issue),
  and every third-party action is pinned to a commit SHA with the tag in a comment (#13).
- `.github/dependabot.yml`: one grouped weekly pull request for Python and one for the
  actions, so the pins do not rot (#13).
- `consent_signup.warmup.session`: the session-wide warm-up plan. Shared
  `range`/`choices`/`fixed` counts, `first_n`/`random_n`/`positions` pick modes, follow
  targets drawn only from enabled operator sources (with provenance), like eligibility,
  hard daily caps, seeded and recorded targets, an approval record a changed plan
  invalidates, the visibility health gate, and restart-safe progress. A private reference
  list is `E-WARMUP-REFERENCE-PRIVATE`; the reference account itself is never followed;
  no write path exists (#48).
- `consent_signup.visibility`: four read-only visibility checks (`search-ban`,
  `suggestion-ban`, `ghost-ban`, `deboosting`) returning `clear`/`restricted`/`unknown`,
  with account status mapping, the 15-minute post-age rule, the 7-day reply window,
  sensitive-media handling, double measurement before a restriction is published, a
  score that excludes `unknown`, health bands for the warm-up gate, and a jittered 24-hour
  cache. No write action exists (#47).
- `consent_signup.browser.selectors`: the first live selector pass. `email_input` and
  `email_continue` are recorded from X's real signup entry page (2026-12-06), each with
  `last_verified`; a verified selector cannot omit the date it was seen. `--strict` refuses a
  label-only resolution and CI gates the live entry fixture on it; a test keeps every CSS
  selector value inside the registry (#14).
- `consent_signup.browser.fields`: locale-independent field resolution. Stable attributes
  (`autocomplete`, `name`, `type`, `data-testid`, role) win over labels; a per-locale table
  covers `en` and `fr` only; an ambiguous, unknown or untested-locale page stops with
  `E-SELECTOR-MOVED` instead of guessing. The landmark tier is reserved until the driver can
  supply geometry. `consent-browser fields` exposes it, with `--require` and `--json` (#9).
- `consent_signup.browser.selectors.FieldRule`: one rule per field per confidence, and the
  only place a field attribute or label is written down (#9).
- `consent_signup.signup_email`: the email step rotates on a registered address. The
  classifier names `email-in-use`; the address is marked `failed` with reason
  `registered`, the next one is reserved and submitted inside the same step, and three
  collisions (configurable) pause with `E-EMAIL-IN-USE` and a masked list. An address on
  a confirmed account is marked `used` and never submitted. No reset or existence probe
  exists (#42).
- `consent_signup.vault.Entry.reason`: a failed email records why, and the reason
  survives a reload (#42).
- `consent_signup.redact.mask_address`: one mask helper, used by the CLI and the email
  step.
- `consent_signup.concurrency`: the worker switch (`enabled` false, `workers` 1, no
  numeric ceiling), an egress bound of one worker per live proxy
  (`E-CONCURRENCY-PROXIES`), and a memory guard against a conservative 1200 MB per
  worker and a 25% reserve (`E-CONCURRENCY-MEMORY`) that names the largest count that
  fits. `--allow-memory-risk` drops the reserve after a typed `risk` and still refuses
  above free RAM (#44).
- `consent-signup --worker-plan WORKERS --proxy-count N [--available-mb N]
  [--allow-memory-risk]` prints the arithmetic and starts nothing (#44).
- `consent_signup.session`: one run, one profile, one process. `Session` creates
  `.runs/<run_id>/profile` empty, refuses to reuse a directory that holds a profile
  (`E-SESSION-EXISTS`), records the process it launched and stops only that one
  (`E-SESSION-BUSY` for a second live launch), and tears down on exit, exception and
  Ctrl-C through one context manager. `reset()` checks the profile is gone (#16).
- `consent-signup --session-check RUN_ID [--keep-profile]` proves the directory half on
  the operator's machine and gives the debugging switch a home; a kept profile holds live
  session cookies, which `docs/PRIVACY.md` now states (#16).
- A test fails on `taskkill`, `pkill` or `killall` anywhere in `src/`, with a planted kill
  proving the scan works (#16).
- `consent-signup --mailbox-check HOST --mailbox-user ADDRESS` proves the app password, the
  host, TLS and the read-only selection in one step, prints counts only, and exits `3`
  with `E-MAILBOX-AUTH` or `E-MAILBOX-DOWN` instead of retrying (#21).
- `consent-browser steps --require-ready` prints the map and then refuses with
  `E-BROWSER-SELECTOR` and the step's selector names while any is unverified (#21).
- `consent_signup.passwords.MAILBOX_SECRET` names the one secret that is not an account
  password, and `KeyringStore.get_secret(ref)` reads it, so the CLI and the reader agree on
  `consent-signup/mailbox` (#21).
- `docs/TROUBLESHOOTING.md`: the Playwright, mailbox and selector rows now paste output the
  author actually produced; one row remains pending on the visible driver (#21).
- `consent_signup.mailbox` matches a code to the exact alias that received it: `recipient=`
  compares the lowercased address against `To`, `Cc`, `Delivered-To` and `X-Original-To`,
  and exact spelling is used on purpose so `+x01` and `+x02` in one inbox never share a
  code (#27).
- `consent_signup.wait`: `wait_until(predicate, timeout, reason, ...)` checks immediately,
  polls on the injected clock and raises `WaitTimeout` with the taxonomy code and the
  recovery sentence. A missing bound or reason is a `ValueError` (#15).
- The mailbox connection now has a 20 s TLS timeout, so a dead host fails instead of
  hanging the run (#15).
- `docs/FAILURES.md` gains a generated **Timeouts** table; a test fails on a bare
  `sleep(` anywhere in `src/` outside the clock (#15).
- `consent_signup.mailbox`: a `Mailbox` protocol and `ImapMailbox`, which logs in
  with an app password fetched at connect time, selects the folder read-only, searches
  by date and sender, bounds the scan to the newest 25 messages and logs counts only
  (#17). `E-MAILBOX-DOWN` joins `E-MAILBOX-AUTH` for an unreachable host.
- `docs/MAILBOX.md`: the interface, the Gmail app-password click path and the
  read-only rule.
- `consent_signup.otp`: a code carries its receipt time, lifetime and one use;
  `consume()` reads it once, `wait_for_code()` bounds the search by interval, total
  timeout and attempt count, and `extract_code()` prefers the number nearest a hint
  word. Two new codes, `E-OTP-TIMEOUT` and `E-OTP-CONSUMED`, join `E-OTP-EXPIRED`
  and `E-OTP-INVALID` (#18).
- `consent_signup.clock`: `Clock`, `SystemClock` and `FakeClock`, so every wait is
  tested without real time passing (#18).
- `docs/OTP.md`: the four failure codes, the three bounds and the one-read rule.
- `docs/COMPLIANCE.md`: a per-platform row for X, Microsoft, Google and Twitch with the quoted
  rule and the date it was read, a stop list that maps every platform check to a pause, and
  a four-question reviewer checklist. Twitch is recorded as out of scope: its terms prohibit
  automated access of any kind (#11).
- `docs/THREAT-MODEL.md`: six assets (mailbox secret, OTP in transit, account password,
  checkpoint directory, JSONL log, repository history), five adversaries, a control and a
  named gap for each, and the accepted threats with a reason (#3).
- `consent_signup.passwords`: the keyring backend is named and checked, so a plaintext
  `keyrings.alt` fallback is refused with `E-VAULT-PLAINTEXT` instead of writing a
  password to a file; `backend_name()` and `is_plaintext_backend()` are public and
  tested (#4).
- `docs/VAULT.md` and ADR-0006: the backend order, the record layout, the locked, missing
  and shared cases, and how to prove a record is gone.
- `consent_signup.consent`: the consent gate. A random token bound to one run, one step
  and one kind of move, issued when the prompt appears, valid for 120 seconds and spent
  on first use. A replay, a stale action, a foreign action and an action given before
  the window lost focus are each refused with their own code, and a decline is stored
  separately from an expiry (#1).
- `docs/CONSENT.md`: what produces an action, what never does, and the three behaviours
  the assistant refuses; `SPEC.md` section 4 now states the same rules.
- `consent_signup.state`: run state machine (`idle`, `running`, `paused`, `takeover`, `failed`,
  `done`) with guarded transitions, step tracking and JSON checkpoints (#2).
- Atomic checkpoint persistence: temp file, `fsync`, `os.replace`, owner-only permissions, and a
  failing-write test proving the previous checkpoint survives (#2).
- `consent_signup.redact`: redacting log filter for emails, OTPs, bearer tokens, `auth_token`
  cookies and API keys, applied on write and on read (#10).
- `consent_signup.events`: append-only redacted `events.jsonl` and a `Sensitive` wrapper that masks
  itself in `str()` and `repr()` (#10).
- `consent_signup.cli`: `--dry-run`, `--report`, `--json`, `--strict`, documented exit codes
  `0/1/2/3`, and `docs/CLI.md` (#19).
- Contributor scaffolding: issue templates, PR template, CODEOWNERS, CI, pre-commit, gitleaks.
- Documentation: `SPEC.md`, field notes from eleven audited repositories, four ADRs, safety,
  privacy, testing, CLI and roadmap documents.
- `consent_signup.aliases`: parse a Gmail address, derive its delivery identity, enumerate dot
  streaks and generate plus tags, seeded so the order is stable across restarts (#28).
- `consent_signup.vault`: file-backed email queue with a JSON sidecar, atomic writes, expiring
  reservations, a lock file so two runs cannot take the same address, and bounded generation when
  the list runs out (#26, #28).
- `consent_signup.accounts`: append-only `data/accounts.jsonl`, folded on read into the latest state
  per account, with create/update records, duplicate refusal, a masked `--accounts` view and a CSV
  export that excludes secrets by default (#37).
- `consent_signup.passwords`: generated passwords or a supplied pool assigned in shuffled rounds,
  reuse on by default with one warning per run, OS-keyring storage referenced by
  `password_ref`, and `--reveal` after a typed confirmation (#38).
- `consent_signup.usernames`: a username queue with a cursor by name, taken/invalid skipping and a
  seeded generator bounded by `max_attempts` (#29, #30).
- `consent_signup.profiles`: deterministic display name, birthdate, bio and avatar from local files,
  with age range, bio cap, link stripping, avatar format/size checks and skip/regenerate per field
  (#39).
- `--vault` CLI command: masked summary of an email vault (counts plus `d*********@gmail.com` rows).
- `--usernames` CLI command: cursor plus one row per candidate.
- `--accounts`, `--export` and `--reveal` CLI commands, documented in `docs/CLI.md`.
- `--profile-preview` CLI command: print a deterministic local profile without writing anything.
- `--egress` CLI command: masked `account -> proxy label` view of the saved plan.
- `--diagnose RUN_ID` CLI command: print the newest failure bundle and its folder.
- `consent_signup.diagnostics`: a five-file failure bundle (screenshot, blanked DOM, redacted
  console, metadata, README) with a query-stripped URL, a 10 MB cap and no upload (#45).
- `consent_signup.notify`: opt-in Telegram or Discord messages for started, failed, waiting and
  finished, with keyring-only credentials, a redacted and masked payload, three bounded attempts,
  `retry_after` on a 429, and no inbound path at all (#46).
- `consent_signup.totp`: optional TOTP enrolment, off by default, with a local base32 secret,
  RFC 6238 codes, a correct `otpauth` URI, one-code verification, three wrong codes pausing,
  keyring storage and an account record that holds only `totp_ref` (#41).
- `consent_signup.egress`: a direct/proxy switch, proxy-file parsing, health-filtered pool
  allocation with the ceil/remainder formula, a saved sticky mapping and a mid-account pause
  (#32).
- `consent_signup.export`: a redacted `export.jsonl` per run, with `--since`/`--step` filters
  and a mandatory re-scan that aborts instead of writing a line that still looks like a secret
  (#20).
- `consent_signup.lab`: a separate `xray` command for read-only research on one public account:
  typed samples, a local store with no media bytes, UTC plus account-local and WAT times, a
  deterministic growth report (engagement, cadence, formats, hooks, outliers) and a redacted,
  provider-agnostic brief (#61, #62, #63).
- `consent_signup.warmup`: a separate `consent-warmup` command that turns a curve and a day count
  into a readable follow/like budget, with hard 20/50/75 ceilings, rest days, `days=0` to skip, and
  per-account jitter over identical counts (#64).
- `consent_signup.warmup` runner core: a per-account state file with a plan fingerprint, resume at
  the next slot, `status` and `resume` commands, a side-effect-free `--dry-run`, and budget checks
  that refuse a tampered state or an over-spending adapter; a live run refuses until the browser
  layer lands (#65).
- `docs/XRAY.md`: the read-only boundary, the store layout, a real report and the brief rules.
- `consent_signup.browser`: `consent-browser`, the offline half of the visible browser layer. A pure
  page-state classifier (challenge, checkpoint, rate limit, verify, signup, profile, login, signed
  in, signed out, unknown), a 15-entry selector checklist where every entry starts unverified and a
  selector cannot claim verification without a value, and a scripted step-map rehearsal that pauses
  at a take-over, resumes when the page is cleared and refuses to retry through a repeated
  challenge. `drive` refuses until #6/#14 (#6, #14).
- `docs/BROWSER.md`: the state table, the take-over rule, the rehearsal format and a real walk.
- `consent_signup.stepmap`: `consent-signup --map`, a terminal control surface over `Run`. Rows are
  derived from `STEPS` and `Run.completed`, never a second copy. `takeover`, `handback` (same step)
  and `continue` (next step) are distinct; `skip`, `enter <step>` and `stuck [reason]` are recorded
  in the checkpoint history; `quit` and end-of-input pause and save. 18 tests (#6).
- `docs/STEPMAP.md`: the commands, the row states, the take-over rules and a real transcript.
- `consent_signup.failures`: the eight-code failure taxonomy. One stable code, one sentence
  for a non-technical reader, exactly one run state, an explicit retry rule and a redacted
  log line. `validate()` refuses a message that could carry an address or a code, and the
  step map accepts a code directly (`stuck E-CHALLENGE-PRESENT`) and `consent-signup --failures`
  prints the table (#7).
- `docs/FAILURES.md`: generated by `tools/failures.py` from the module, with a drift test.
- `docs/WARMUP.md`: the ceilings, curves, flags, a real seven-day table and the runner split (#65).
- `docs/ACCOUNTS.md`: the account-record schema, folding rule, export flags and deletion steps.
- `docs/VAULTS.md`: password pool, the three modes, round shuffle, reuse trade-off and keyring keys.
- `docs/PROFILES.md`: local profile sources, field rules, Seed, preview, recording and error codes.
- `docs/EGRESS.md`: the direct/proxy switch, formula, file format, stickiness and state file.
- `docs/NOTIFICATIONS.md`: modes, keyring keys, one example message per event, delivery and the
  "no inbound" rule (#46).
- `docs/TROUBLESHOOTING.md`: a symptom matrix with the exact command and pasted output for every
  row that runs today, and explicitly pending rows for the browser and mailbox work (#21).
- `docs/FEATURE-GUIDE.md`: everything that runs today, with real command output, and an explicit
  "not built yet" table that links every plan back to its issue.
- `docs/tour/onboarding.md`: a five-minute CLI walkthrough with expected output at each step.
- Backlog expanded to 49 issues: account record (#37), password pool (#38), profile fields (#39),
  onboarding (#40), optional TOTP (#41), email-in-use rotation (#42), unattended headed mode (#43),
  parallel workers (#44), diagnostics (#45), notifications (#46), visibility check (#47),
  warm-up policy (#48), xray sampler/report/brief (#61, #62, #63), warm-up planner/runner
  (#64, #65).

### Changed

- **ADR-0004 accepted: headed Playwright, one profile per run.** A headed spike of Playwright
  1.62.0 and Selenium 4.54.0 on the same live page is recorded in the ADR: Playwright launched
  in 0.58 s with system Chrome, Selenium took 21.65 s on its first run while Selenium Manager
  fetched a matching driver, and Selenium emitted a telemetry call Playwright does not. The
  decision rests on clean hand-over to the operator, auto-waiting, and no second automation
  dependency (#8).
- **CAPTCHA policy.** ADR-0005 supersedes ADR-0003: solving a challenge is allowed in an explicit,
  budgeted `auto` mode, with a version-pinned extension and a key in the vault. `manual` stays the
  default. `SAFETY.md`, `README.md`, `CONTRIBUTING.md`, `SPEC.md` §5 and the PR template now say
  "no hidden bypass" rather than "no bypass" (#33).
- **The CAPTCHA mode is a saved setting**, not a per-run question: `auto` stays on until the
  operator switches it off. It is always visible, changes apply at the next step boundary, and each
  run records the mode it used (#33).
- **Parallelism has no fixed worker cap.** Workers are off by default and default to one, but the
  only ceiling is one worker per live proxy plus a memory estimate before the run. Ten proxies allow
  ten workers; `--allow-memory-risk` overrides the estimate after printing the arithmetic (#44).
  `SAFETY.md` and `SPEC.md` §8 say what is allowed and what is still out of scope.
- **Password reuse is on by default.** `data/passwords.txt` is assigned in shuffled rounds, so ten
  passwords across fifty accounts are used exactly five times each, and the pool is reused after
  each round. Generated-only and pool-only remain selectable; `allow_reuse: false` restores single
  use (#38).
- **"Shadowban" is a colloquial label, not a status.** The check is called a **visibility check** and
  reports `clear`, `restricted` or `unknown` for search, suggestion, ghost and reply-deboosting
  signals, with confirmation before a restriction is published (#47).
- **Warm-up is in scope as a session policy**, not an engagement bot. The operator enables the
  sources and sets the counts and caps **once for the whole session**; every account uses that same
  plan and there is no per-account override. The tool chooses only inside that pool, within daily
  caps, and only after an approval record. It never discovers targets on its own. A zero count, an
  empty pool or `--no-warmup` skips the phase, and skipping is a success (#48). The permanent
  out-of-scope list in `docs/ROADMAP.md` was rewritten to match.

### Security

- Secret scanning (gitleaks) and `detect-private-key` run before every commit and in CI.
- The gitleaks allowlist pins the fixed fake values used by older revisions of `tests/test_redact.py`,
  so a full-history scan passes. The pins are exact strings; a real key still fails.

### Fixed

- A bounded browser wait that times out with `E-BROWSER-SELECTOR` no longer crashes the tool. The
  code was raised by the visible driver's Continue wait but had never been added to the failure
  taxonomy, so the lookup raised `KeyError` on the first live run instead of reporting a paused
  page. The code is now registered with its state, retry rule, recovery text and log allowlist, and
  a test walks the real wait to prove the message renders.
- The email vault accepts a UTF-8 byte-order mark on the first line. Notepad and PowerShell write one;
  before this, the first address silently became a different string and could not match an inbox.

## [0.1.0] — unreleased

Prototype only. Nothing writes to a live signup page; `--dry-run` never launches a browser.
