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
