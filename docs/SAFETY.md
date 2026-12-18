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
| **Nothing outlives the run.** The browser is started contained: on Windows in a job object that kills it when the tool's handle closes, and on Linux with a parent-death signal. Kill the tool and the window closes with it. macOS has no parent-death primitive, so a hard kill there can leave the window running; that gap is stated rather than hidden. | An orphan browser is still signed in, still holding the profile, and no longer watched. |
| **Research is read-only.** `xray` records public facts from one account per operator action: profile text, post text, public counts and media shape. It never downloads or republishes media, never posts, follows, likes or messages, and never runs on its own. | Analysing a public account is not the same as copying it or engaging with it. |

## Why there is no headless mode

Headless is the one thing this project will not do, and it is a refusal in code rather than a
promise in a document.

- `consent-browser drive --headless` and `consent-browser record --headless` exit `2` with
  `E-HEADLESS`. The flag is accepted by the argument parser for one reason: so the operator gets
  the reason and a way forward, not `unrecognized arguments` and a hunt for a typo.
- `PlaywrightDriver.launch(..., headless=True)` raises the same code before Playwright is imported,
  so a caller cannot reach an invisible window by going around the CLI.
- No environment variable is read at all, which is the only version of "cannot be turned on" that is
  true.
- A test greps `src/` for `Xvfb`, `xvfb-run`, `--window-position` and `window-position=-10000` and
  fails if any of them appears. A hidden window smuggled in as a helper is still a hidden window.

The alternative is a real, visible window that the operator is allowed to **minimise** after
consenting. Minimised is not hidden: the window exists, the taskbar entry exists, and one click
brings it back. That is the entire difference, and it is enough.

What an unattended run will never do is guess at a point that needs a human. `unattended.pause_decision`
returns every reason a run must stop, not a boolean:

| Condition | Reason reported |
| --- | --- |
| A challenge is present and the saved CAPTCHA mode is not `auto` | `captcha` |
| An identity, checkpoint or rate-limit page | `checkpoint`, `rate-limited` |
| A page no rule can name | `unknown-page` |
| A suspended account | `suspended` |
| A consent action is pending | `consent` |
| A failure that needs a choice | `decision` |

An ordinary step (`logged-out`, `login-form`, `signup-form`, `verify-code`, `birthday-form`,
`notifications-prompt`) continues. A raw
observation passed in is detected first, so "I did not look" can never be reported as "no challenge".
`E-HEADLESS` is in [FAILURES.md](FAILURES.md).

**The live view and minimise/restore are built** (`liveview`, `stepwindow`). One redacted thumbnail
a second: the driver reports the input rectangles, `redact_frame` paints them solid **before**
downscaling (a blurred secret is still readable, and resampling first would smear one into the
pixels around it), and only then does the window receive the picture. `LiveView` polls on the shared
clock, so a test can prove the one-second cadence without sleeping; a provider that raises shows
"live view unavailable" and never stops the run. **Minimise** iconifies the window and the run keeps
going; **Restore** brings the same window back, with no new browser and no new run. Closing the
window stops the feed. A missing Pillow is `E-LIVEVIEW-NO-IMAGING`, and an undecodable frame is
`E-LIVEVIEW-FRAME`; neither ever falls back to an unredacted picture.

**Still not built:** the `--unattended` flag itself, and the browser feed that supplies the frames.
The pause matrix, the live view and minimise/restore are ready for it; the flag is not documented as
if it worked.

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
