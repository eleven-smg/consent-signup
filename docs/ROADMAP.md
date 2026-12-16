# Roadmap

Three milestones. Nothing from a later milestone starts before the previous one is closed, except
documentation and tests, which move with the code.

## M1 — Specification and safety

Goal: no code that touches a browser until the rules are written down and reviewed.

- [x] ADR-0004: choose the automation surface (extension vs headed Playwright) — #8
- [x] Consent gate specification — #1
- [x] Threat model for credential handling — #3
- [x] Local encrypted vault specification — #4
- [x] CAPTCHA policy and detection, per ADR-0005 — #5 (fixture-proven fail-safe detection and the
  restart-safe terminal control landed; a real provider challenge is still a live verification)
- [x] Platform compliance checklist — #11
- [x] Failure taxonomy and user-facing messages — #7

**Exit criteria:** every open M1 issue closed; two maintainers have signed the ADRs.

## M2 — MVP

Goal: a run that a stranger can follow end to end on their own machine, with the assistant doing the
typing and the operator making every decision.

- [ ] Prelim feature set, tracked in #24
- [x] Run state machine with checkpoints — #2
- [ ] Step map with take-over and resume - #6 (terminal map, the Tk window with per-row buttons,
  keyboard control and pause-on-close, the offline classifier and the visible email step landed;
  the other five steps and wiring the window to the live driver wait on #14)
- [x] Redacting logger — #10
- [x] Email adapter interface + IMAP adapter — #17
- [x] OTP retrieval with expiry and bounded polling — #18
- [x] Dry-run CLI — #19
- [x] Per-account egress: proxy or VPN, with a health check — #25
- [x] Proxy allocation across the queue - #32
- [ ] CAPTCHA solving extension, saved toggle until switched off — #33
- [x] One browser identity per account — #34
- [x] Email vault: pre-provisioned addresses consumed in order — #26
- [x] Gmail alias-aware OTP reader on one inbox — #27
- [ ] Plus-alias / dot-streak generation wired into a run — #28 (generator and vault hand-off landed)
- [x] Multi-inbox session picker: choose inboxes and alias trick per session — #66 (file list, session pick, trick choice, round-robin, per-inbox keyring ref, CLI `--mail-pick`/`--mail-plan`, 22 tests)
- [x] Username vault with taken-name skipping — #29
- [x] Username generation from a base name — #30
- [ ] Single tested source of truth for selectors — #14 (one 15-entry checklist landed, two
  live values; thirteen wait for a real signup)
- [x] Bounded waits replace every sleep — #15
- [x] Per-run session isolation - #16 (the directory rule, the driver wiring, the live
  no-profile smoke and the no-orphan containment proof all landed; macOS gap documented)
- [x] Account record with a credential reference — #37
- [x] Password generation and optional pool rotation — #38
- [x] Profile fields from local sources — #39
- [x] Onboarding sub-steps, each skippable — #40 (the decisions, the rules and the report
  landed; clicking the real decline control waits on #6/#14)
- [x] Already-registered address detection and rotation — #42
- [x] xray: read-only account sampler and local store — #61
- [x] xray: growth report from a saved sample — #62
- [x] xray: redacted AI brief for virality analysis — #63
- [x] Warm-up planner: a readable day-by-day budget — #64

**Exit criteria:** a recorded, scripted demo run; no unbounded waits in the tree; redaction covered by
tests for every log sink.

## M3 — Hardening and community

Goal: the project is safe to accept pull requests into.

- [ ] Fixture-based test harness, no live signups in CI — #12 (the fake page, the two-variable
  live gate and the trimming recipe landed; the HTML fixtures need a live pass)
- [x] CI: ruff, mypy, pytest, gitleaks, dependency audit — #13
- [x] Locale-independent UI handling — #9
- [x] Redacted JSONL export — #20
- [x] Troubleshooting matrix — #21
- [x] Dev container — #22
- [x] Optional TOTP enrolment, skippable — #41
- [ ] Unattended headed mode with a live view - #43 (the `--headless` refusal, the pause matrix, the
  no-virtual-display check, the live view with blanked inputs and minimise/restore landed; the
  `--unattended` flag and the browser frame feed wait on #6/#14)
- [ ] Parallel workers, off by default, bounded by proxies and RAM — #44 (the switch, the bounds, the pool, per-worker profiles, `Stop all` and one solver at a time landed; the worker that drives the browser waits on #6/#14)
- [x] Failure diagnostics bundle — #45
- [x] Telegram or Discord notifications — #46
- [x] Account visibility check: search, suggestion, ghost and deboosting — #47
- [ ] Session-wide warm-up plan with operator-sourced targets and caps — #48 (the plan and its caps landed; the live runner waits on #6/#14)
- [ ] Warm-up runner: spend the plan, one account at a time — #65 (state, budget and dry-run
  landed; the browser adapter waits on #6/#14)

**Exit criteria:** green CI on a fresh clone; three outside contributors merged; no `p0` open.

## Out of scope, permanently

Headless operation, rented phone numbers or mailboxes, CAPTCHA solving that is hidden or unbudgeted,
per-request proxy rotation, signup through a private API or extracted app keys, and unbounded batch
creation. If a pull request adds one, it is closed with a link to
[docs/SAFETY.md](SAFETY.md).