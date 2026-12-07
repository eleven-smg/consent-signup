# Safety

This document is the boundary of the project. A pull request that crosses one of these lines is
closed, with a link here. Nothing in the list is negotiable for convenience.

## What this tool is for

One consenting adult, operating their own account, with the assistant doing the tedious typing
while they watch. The assistant may be faster than a person. It is never faster than a person's
ability to stop it.

## Hard limits

| Limit | Reason |
| --- | --- |
| **Headed browser only.** No `--headless`, no off-screen window, no hidden tab. | If the operator cannot see it, they cannot consent to it. |
| **CAPTCHA solving is visible, budgeted and switchable.** `off`, `manual` (default) or `auto`, as a saved setting that stays until switched off. `auto` needs a key in the vault, a pinned in-repo extension, a solve budget and a failure limit, and the current mode is always on screen. No hidden solving, no runtime-downloaded extension, no parallel solving. | A challenge may be answered by a service, but never behind the operator's back and never without a stop. See [ADR-0005](adr/0005-captcha-solving-extension.md). |
| **Bounded work, operator present.** A queue of accounts the operator owns is allowed. Parallelism is allowed only when the operator turns it on and sets a worker count: default 1, never more workers than live proxies, and no fixed numeric cap — memory is the practical limit and the UI shows an estimate before the run ([ARCHITECTURE.md](ARCHITECTURE.md), [CONCURRENCY.md](CONCURRENCY.md)). Each worker has its own profile, its own pinned egress and its own line in the map. Unbounded spawning is not allowed. | The difference between an assistant and a farm is whether a human is watching and whether the machine can multiply itself. |
| **Warm-up is a session policy, not an engagement bot.** The operator sets the source pool, the count and the caps once for the session; every account uses that same plan, and there is no per-account override. The tool chooses only inside that pool, inside daily caps, and only after an approval record. It never discovers targets on its own, never mass-follows, and never posts. A zero count, an empty pool or `--no-warmup` skips the phase, and skipping is a success. | Warming an account is pacing and profile completeness. Automating engagement is farming. |
| **Secrets have one home.** Passwords, TOTP secrets and webhook tokens live in the OS keyring. Account records store a reference, never the value, and a plaintext password file is never written by the tool. | A CSV with passwords and 2FA tokens is the worst leak in the audited set. |
| **No proxy rotation.** Each account is pinned to one egress for its whole run. Allocating a pool across a queue is allowed; changing a proxy mid-account, or mid-run, is not. The chosen route is proven once before the first step and then fixed ([EGRESS.md](EGRESS.md)). | Rotation exists to defeat a block. Pinning is what a normal person with two connections does. |
| **No phone-number providers.** A number the operator owns may be typed in; it may not be rented. | Rented numbers exist to defeat verification. |
| **No credential exfiltration.** Logs, checkpoints, exports and error reports are redacted. | Committing a credential turns a bug into an incident. |
| **No operating someone else's account.** | Consent is per person, not per account. |
| **Research is read-only.** `xray` records public facts from one account per operator action: profile text, post text, public counts and media shape. It never downloads or republishes media, never posts, follows, likes or messages, and never runs on its own. | Analysing a public account is not the same as copying it or engaging with it. |

## CAPTCHA detection and forbidden behaviour

Detection fails safe: a visible challenge frame, then a visible challenge container, then a
page-level marker, then a bounded timeout that the operator must confirm by eye. An unrecognised
page is `challenge-present`, never a clear page. Detection itself has no provider client, key or
network call. The run pauses at `captcha`, shows **I've solved it — continue**, and saves the reason
next to the checkpoint so it survives a restart.

The saved switch lives in `data/captcha-settings.json` (`off` / `manual` / `auto`, default
`manual`) and each run's checkpoint records the mode it used. `consent-browser captcha-mode` shows,
saves or checks it without starting a solver; `consent-browser captcha-extension` verifies every
pinned file and refuses a changed copy. `auto` without a key at `consent-signup/captcha` refuses
before any provider could be reached and leaves the setting alone. The extension is pinned in this
repository and may not be downloaded at runtime, request permissions or be run headless. The
currently shipped extension is a detection-only observer: no provider client or token channel
exists in this build yet.

In every mode, the following behaviours are forbidden:

- Click inside the challenge.
- Scroll the challenge aggressively.
- Reload the page to dodge the challenge.
- Retry the same challenge more than once.

## What the assistant may do

- Read the page, find fields by semantic attributes, and report what it found.
- Type into a field **after** the operator activates that step.
- Poll an inbox the operator connected, for a bounded time, for a code.
- Solve a challenge through the pinned extension when `captcha.solve = auto` is switched on,
  within the budget, recording every attempt.
- Pause, hand over control, and resume where it stopped.
- Refuse to continue when it is unsure, and say why.
- Read public facts from one account the operator points at, store them locally, and describe the
  pattern without copying the material.

## Terms of service

Automating a signup flow may violate a platform's terms. That is a decision for the operator, made
with their eyes open, about their own account. This project does not hide the risk and does not
claim that "it works" means "it is allowed".

If a platform asks the operator to stop, the assistant stops. There is no retry-until-allowed path
in the code, and adding one is a `priority/p0` defect.

## Reporting a safety problem

A way to make the assistant act without a consent gate, hide its browser, or send a credential
anywhere is a security report. See [SECURITY.md](../SECURITY.md). Do not open a public issue.
