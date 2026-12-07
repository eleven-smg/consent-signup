# SPEC — the consent-based signup run

This document defines the behaviour every implementation must satisfy. If code and this document
disagree, the code is wrong.

## 1. Actors

| Actor | Role |
| --- | --- |
| **Operator** | The human who owns the account being created. Has final say on every step. |
| **Assistant** | This project. Fills fields, waits, reports. Never acts while the operator is not watching. |
| **Provider** | Email and (optionally) phone services. Out of scope for v0.1 except read-only mailbox access. |

## 2. Step map

A run is a fixed sequence of steps. Each step has: an id, a precondition, a user-visible prompt, and
a completion signal.

| # | Step id | Precondition | Operator sees | Completes when |
| --- | --- | --- | --- | --- |
| 1 | `email` | A vault entry exists | "Address to use" + edit box | Operator confirms the address |
| 2 | `captcha` | Signup page shows a challenge | "Solve this yourself, then press Continue" | Operator presses Continue |
| 3 | `signup` | Challenge cleared | "Review the filled fields" | Operator presses Submit |
| 4 | `verify` | OTP requested | "Paste the code" + inbox poll status | Operator pastes a code |
| 5 | `profile` | Account exists | Optional: photo, display name, bio | Operator saves or skips |
| 6 | `review` | Profile saved | Summary of what was created | Operator acknowledges |

Steps may be skipped only by an explicit operator action, which is recorded as `skipped` — never as
`done`.

## 3. States and transitions

```
idle ──start──▶ running ──pause──▶ paused ──resume──▶ running
                  │  ▲                 │
          takeover│  └──continue───────┘
                  ▼
               takeover ──handback──▶ running
                  │
     fail/timeout ▼
                failed ──reset──▶ idle

running ──complete──▶ done ──reset──▶ idle
```

Rules:

1. `idle` is the only state in which a new run may start.
2. `done` and `failed` are terminal until `reset`.
3. A transition that is not in the table throws `TransitionError`; it is never silently ignored.
4. Every transition appends to `history` with a UTC timestamp and the step it happened on.
5. Checkpoints are written **after** each transition, not on a timer.

## 4. Consent gates

For each step, before any field is written:

1. The assistant must be in `running`.
2. The operator must have pressed the step's action in the last 120 seconds (a stale "Continue" does
   not authorise the next step).
3. The step map must show the step as `active`.

If any condition fails, the assistant pauses. It must not "retry until allowed".

The precise contract is in [docs/CONSENT.md](CONSENT.md). In short:

4. An action is a random token bound to one run, one step and one kind of move (`continue`,
   `takeover`, `submit`, `skip`), issued when the prompt appears, and spent on first use. A second
   use is `E-CONSENT-REPLAYED`.
5. It expires 120 seconds after issue. A stale action is `E-CONSENT-STALE` and never authorises a
   move.
6. Losing focus invalidates every outstanding action (`E-CONSENT-UNFOCUSED`), including one that was
   already in flight.
7. A refusal is recorded as `E-CONSENT-DECLINED` with a timestamp, so "declined" is never read as
   "timed out".

## 5. CAPTCHA policy

Three modes, held as a saved setting and recorded per run in the checkpoint. See ADR-0005.

| Mode | Requirement |
| --- | --- |
| `off` | No solving, no waiting loop. The step stays `waiting` and the operator is told why. |
| `manual` (default) | Detect, bring into view, explain, wait for the operator, continue on their action. |
| `auto` | Solving stays enabled until the operator switches it off; the pinned extension obtains and injects a token. |

The mode persists between runs in `data/captcha-settings.json`. It is displayed at all times, and a
change takes effect at the next step boundary — never in the middle of a challenge. Each run's
checkpoint records the mode it ran under, so a report can say what happened without inferring it.
`consent-browser captcha-mode` shows or saves the switch; `--check` proves the prerequisites for the
current mode without starting a solver, and `auto` without a key refuses with `E-CAPTCHA-KEY`
without changing the saved value. `consent-browser captcha-extension` verifies every pinned file.

In every mode the assistant must:

- detect the challenge and show which step is blocked,
- keep the browser visible,
- stop after `max_solves` attempts or `max_consecutive_failures` and hand the step back.

Detection checks a visible challenge frame, then a visible challenge container, then a page-level
indicator, then a bounded timeout that the operator confirms by eye. An unrecognised page is
`challenge-present`, never clear. The shared detector has no solver client, key or network call.
The full contract is [ADR-0005](docs/adr/0005-captcha-solving-extension.md).

A detected challenge produces `paused` with `step: captcha`, a short explanation and a persistent
**I've solved it — continue** control. The reason and detection source are saved as
`<checkpoint>.captcha.json`; `--report` includes them. In the terminal map, `solved` is the continue
control and neither plain `resume` nor `enter` can bypass it. The assistant never clicks inside the challenge,
scrolls it aggressively, reloads to dodge it, or retries the same challenge more than once.

In `auto` mode the assistant must not:

- run without a key in the vault,
- download an extension at runtime,
- solve in a hidden or headless browser,
- solve more than one challenge at a time,
- write the token, the provider response or the key to any log, checkpoint or export.

`manual` remains the default because it is free, has no key to leak, and cannot fail halfway. `auto`
is a standing choice the operator can revoke at any time.

## 6. Logging and redaction

Every log line passes through `consent_signup.redact.redact` before being written or printed.
Redacted classes: email addresses, OTPs (6–8 digits), `Authorization: Bearer …`, `auth_token`
cookies, API keys. A log file must never contain a value that could be replayed as a credential.

## 7. Checkpoints

```json
{
  "schema": 1,
  "run_id": "uuid4",
  "state": "paused",
  "step": "verify",
  "completed": ["email", "captcha", "signup"],
  "history": [{"at": "2026-01-01T00:00:00Z", "from": "running", "to": "paused", "step": "verify"}],
  "captcha_mode": "manual",
  "captcha_attempts": []
}
```

`captcha_mode` and `captcha_attempts` record the switch that was in force and the typed, secret-free
solve accounting: provider, step, challenge reference (a SHA-256 of public frame facts), attempt
number, duration, outcome and estimated cost. There is no token or key field, and an attempt object
with an unknown field is rejected. Older checkpoints without these two fields still load under
`strict`, defaulting to `manual` and no attempts.

A checkpoint never stores passwords, OTPs, cookies or tokens. On load, an unknown `schema` is a hard
error, not a migration.

## 8. Non-goals

- Unbounded batch creation, rotation of identities per request, or operating an account on behalf of
  someone who has not consented.
- Bypassing rate limits, device checks or phone verification.
- Selling or transmitting credentials, or writing passwords to a plaintext file.

A queue is a list the operator owns. Parallelism is off by default and bounded by the live proxy
count and by available memory, never by an arbitrary number. A machine that can multiply itself without
a human is out of scope; a machine that works through a list the human wrote is not.
