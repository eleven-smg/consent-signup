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

## 5. CAPTCHA policy

The assistant may:

- detect that a challenge is present,
- scroll it into view,
- display guidance,
- wait while the operator solves it,
- continue when the operator says so.

The assistant may not:

- call a solving service,
- inject a solution token,
- automate challenge interaction,
- keep retrying page loads to dodge the challenge.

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
  "history": [{"at": "2026-01-01T00:00:00Z", "from": "running", "to": "paused", "step": "verify"}]
}
```

A checkpoint never stores passwords, OTPs, cookies or tokens. On load, an unknown `schema` is a hard
error, not a migration.

## 8. Non-goals

- Bulk creation, rotation of identities, or "warming up" accounts.
- Bypassing rate limits, device checks or phone verification.
- Operating an account on behalf of someone who has not consented.
- Storing, transmitting or selling credentials.
