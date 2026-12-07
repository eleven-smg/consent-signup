# ADR-0005 — CAPTCHA solving is allowed, but only visibly and on request

- **Status:** accepted
- **Date:** 2026-12-03
- **Supersedes:** [ADR-0003](0003-human-is-the-captcha-solver.md)
- **Deciders:** project owner

## Context

ADR-0003 said the human solves every challenge and the assistant only waits. That kept the project
small and free of solver keys, but it made the tool stop dead at the one step that most often
blocks a legitimate signup: an Arkose/FunCaptcha challenge in the middle of onboarding.

The requirement changed: the tool must be able to get past the challenge without a human present at
exactly that second, while still never doing anything the operator cannot see.

Every audited repository solved this badly:

| Repo | Approach | What went wrong |
| --- | --- | --- |
| `Hassan-Ahmed-K/X-Account-Creator` | 2Captcha MV3 extension | loaded alongside `headless = True`, so nobody could see or supervise it |
| `ozguryilmaz07/TwitterAccountGenerator` | Capsolver / YesCaptcha API | no UI, no budget, no record of what was solved |
| `Skuxblan/Outlook-account-creator` | downloads a CRX from nopecha.com at runtime | executes code fetched at every start, unpinned |
| `MatrixTM/OutlookGen` | token injected via `postMessage` into `#enforcementFrame` | works, but the key sits in `config.json` |
| `Rasukarusan`, `toxtli`, Twitch | none | stalls forever, or asks the human with no UI |

The common failure is not "solved a challenge". It is **solving invisibly, without a budget, and
without a record**.

## Decision

CAPTCHA handling gets three explicit modes. The mode is a **saved setting**, not a question asked
before every run: it stays in force until the operator changes it. Turning `auto` on once is a
deliberate act; turning it off is one click, and the current mode is always on screen.

| Mode | Behaviour |
| --- | --- |
| `off` | The run refuses to continue when a challenge appears; the step stays `waiting` until the operator intervenes. |
| `manual` (default) | Detect, bring into view, explain, wait. The operator solves. No key, no network call. |
| `auto` | Solving stays enabled until the operator switches it off. The extension requests a token and injects it. Every attempt is recorded. |

Conditions for `auto`, all enforced in code:

1. **Visible browser.** Headless remains forbidden, so a solving run is still watchable.
2. **A setting, and a visible switch.** `captcha.solve` is persisted and shown at all times in the
   status area. A mode change takes effect at the next step boundary, never in the middle of a
   challenge. The run records the mode it actually ran under, so a report can say "solved
   automatically" without guessing.
3. **Key in the vault.** Never in `config.json`, never in a log, never in an event. `auto` without a
   key refuses to start and says which vault entry is missing; the setting itself is left alone.
4. **Budget.** `max_solves` (default 3) and `max_consecutive_failures` (default 2). Exceeding either
   produces `E-CAPTCHA-BUDGET` or `E-CAPTCHA-FAILED` and hands the step back to the human.
5. **Pinned extension.** The solving extension ships in this repository at a fixed version, with a
   checksum, and is loaded from disk. Downloading and executing a CRX at runtime is forbidden.
6. **Record, don't hide.** The event log records provider, duration, attempt number and outcome.
   The token itself is never written anywhere.
7. **One challenge at a time.** No parallel solving, no retry storm on the same challenge; after the
   failure budget the assistant stops and says so.

## Detection

Detection is shared by all three modes and never contacts a solver. It tries these signals in order
of reliability and records which one fired:

1. **A visible challenge frame**, identified by its semantic role or accessible name. The detector
   does not depend on one provider's frame id, never reads the frame's source URL, and never enters
   the frame. A hidden frame is not a visible challenge.
2. **A visible challenge container**, identified by its role, accessible name or visible text.
3. **A page-level indicator** in the URL, title or visible text, using the existing page classifier.
4. **A bounded wait that ended without a known clear page.** This is only a possible challenge: the
   operator must confirm what the visible page shows by eye. A timeout is never treated as proof
   that the page is clear.

An unrecognised page is treated as `challenge-present`, with code `E-CHALLENGE-PRESENT`. This is a
deliberate false-positive bias: an unnecessary pause costs one operator action, while a false
negative could skip a consent gate. A recognised normal page with no stronger signal and no timeout
is `clear`. A checkpoint or rate-limit page keeps its own state; the detector does not rename it a
CAPTCHA.

The detector returns `present`, `blocked`, `source`, `reason`, `confirmation_required` and
`other_block`. Its reasons are fixed, short strings, so no page contents, credentials or challenge
data need to be logged. A checkpoint or rate limit sets `other_block` and remains blocked without
being renamed a CAPTCHA. The offline command is `consent-browser captcha OBSERVATION.json`; it
exits `3` for `challenge-present` or another blocking page, `0` for `clear`, and `2` for an invalid
observation.

In every mode, the following behaviours are forbidden:

- Click inside the challenge.
- Scroll the challenge aggressively.
- Reload the page to dodge the challenge.
- Retry the same challenge more than once.

## UI

The blocked step shows a short explanation, a link explaining what a CAPTCHA is, and a persistent
**I've solved it — continue** control. It always names `captcha` as the blocked step and keeps the
browser visible. Nothing inside the challenge is clicked by the shared detection/control layer.

The run becomes `paused` with `step: captcha`. The detection source, reason and whether visual
confirmation is required are saved beside the checkpoint as `<checkpoint>.captcha.json`. The
sidecar is written before the pausing checkpoint and removed after the resuming checkpoint, so a
hard stop between writes restores the pause instead of losing it. `--report` prints the same reason.
The checkpoint schema itself is unchanged.

In the terminal map, `captcha [frame|container|page|timeout]` records the detected signal and
`solved` is the **I've solved it — continue** control. Neither plain `resume` nor `enter` can
bypass that control. The visible in-window button with the same label remains part of #6; this issue supplies the shared
state and terminal control surface.

`off` and `manual` use no key and make no solver network call. `auto` (#33) must use this detector,
this blocked-step display and this pause record rather than introducing a second contract.

## Implementation status (2026-12-07)

The offline half of `auto` is in place, and it is deliberately not a solver yet.

- **The switch is a file, not a prompt.** `consent_signup.captcha_policy.CaptchaSettings` reads and
  writes `data/captcha-settings.json` (schema 1, owner-readable, atomic replace). It holds only
  `solve` (`off` / `manual` / `auto`, default `manual`) and the two budgets. A key is never written
  there: `auto` reads `consent-signup/captcha` from the OS keyring at the call boundary and keeps it
  only long enough to prove it exists. An unknown field is rejected, so a hand-edited `token` field
  cannot ride along.
- **A mode change waits for a boundary.** `CaptchaRunPolicy.begin_step()` snapshots the saved setting
  into the run, and the checkpoint now records `captcha_mode`. `update_settings()` queues a change;
  the next step applies it. Starting or finishing inside a call while the switch changes is refused
  with `E-CAPTCHA-BUSY`.
- **All limits are checked before a provider could be reached.** `E-CAPTCHA-MODE` (off/manual or
  wrong step), `E-CAPTCHA-HEADLESS`, `E-CAPTCHA-BUDGET`, `E-CAPTCHA-FAILED` (consecutive failures or
  the same challenge twice) and `E-CAPTCHA-BUSY` all pause the run at `captcha` and record nothing
  the operator did not see.
- **The artifact is pinned.** `extension/captcha/` is MV3 with no permissions and no host
  permissions; `PINNED.json` covers every file except itself. `consent-browser captcha-extension`
  refuses a missing, extra, changed or linked file with `E-CAPTCHA-PIN`, and the manifest check
  refuses permissions, a non-MV3 manifest or a version mismatch.
- **Accounting is typed and secret-free.** `SolveAttempt` has no token or key attribute. One
  `captcha.attempt` event (or none when no event log is supplied) records provider, attempt number,
  duration, outcome and estimated cost in USD as a decimal string. `--report` prints the saved mode,
  the attempts, how many succeeded and the summed cost.
- **What is not wired, on purpose.** This chunk ships no `SolverProvider` implementation, no
  provider endpoint, no key transport to the extension and no token injection. The MV3 files are
  detection-only observers; they request no permission and make no network call. `off` and `manual`
  therefore remain genuinely offline, and a blocked-socket test proves it. `consent-browser drive`
  loads the saved switch and proves `auto` prerequisites before the window opens: a missing key is
  `E-CAPTCHA-KEY` and a headless request is `E-CAPTCHA-HEADLESS`, with no browser and no profile
  left behind. The provider interface, the extension-to-tool channel and a live solver call remain
  the rest of #33; until those land, do not describe this repository as able to solve a challenge.

## Consequences

- The project can no longer claim "no bypass". It claims **no hidden bypass** — which is a weaker
  promise, and the documents now say exactly that.
- A solver account and a small balance become a setup step; `docs/PRIVACY.md` records where that key
  lives.
- `auto` mode needs tests for the refusals (no key, budget spent, invisible browser), not just the
  happy path. A solver that works but cannot be stopped is worse than no solver.
- Cost per account becomes visible to the operator, which the audited repositories never showed.

## Alternatives rejected

- **Keep ADR-0003.** Simplest, and still the right default. Rejected only because the requirement
  explicitly needs unattended challenge handling.
- **Bundle a solver's own extension.** Unpinned, third-party, updated without review. Rejected.
- **Solve in headless to run faster.** Rejected: it removes the operator from the loop, which is the
  one property this project will not trade.
