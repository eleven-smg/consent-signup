# Architecture

One visible browser, one run, one profile, one process, and a human who can see every step. The
modules are small on purpose: each one is testable without a browser, a mailbox or a network, and
the parts that need a live page are named as missing rather than faked.

## The layers

```text
consent gate (a human action per step)
        |
  vault, passwords, usernames   ->  run state machine  ->  step map (terminal today)
        |                                   |
        +---------- checkpoints (JSON, redacted)
        |
  browser layer: headed only, one profile per run
        |
  egress: one pinned proxy per account, never rotated
```

| Layer | Module | State |
| --- | --- | --- |
| Run state, guarded transitions, checkpoints | `consent_signup.state` | working |
| Redaction, events, export | `redact`, `events`, `export` | working |
| Email queue, aliases, usernames, passwords | `vault`, `aliases`, `usernames`, `passwords` | working, values in the OS keyring |
| Account record | `accounts` | working, stores a keyring reference |
| Egress plan | `egress` | working, sticky labels only |
| Egress health | `egress_health` | working offline; live check waits on a run (#25) |
| Mailbox reader | `mailbox` | working against a real IMAP host |
| Session isolation | `session` | directory and process half working |
| Parallel worker arithmetic | `concurrency` | working, starts nothing |
| Step map | `stepmap` | terminal control surface working |
| Browser driver | `browser` | email step in a headed window (#6, #14) |
| Warm-up budget and runner core | `warmup` | working without a browser (#65) |
| Read-only account research | `lab` | fixture import works; live sample waits on #6, #14 |

## The bound on parallel work

Parallelism is a switch, not a default, and the bound is **not a fixed number**. It is:

1. **one worker per pinned egress** - ten live proxies allow ten workers, and four is not a policy
   limit;
2. **free memory minus a 25% reserve**, against a conservative 1200 MB per worker - a guard against
   swapping, not a hidden maximum.

Both are measured before a run, and a refusal names the numbers: the count asked for, the count that
fits, and why. `--allow-memory-risk` removes the reserve after a typed confirmation and still refuses
above the memory that is actually free. See [CONCURRENCY.md](CONCURRENCY.md).

Each worker, once the driver exists, gets its own profile (#34), its own pinned proxy (#32), its own
checkpoint and its own log. No shared browser context, no shared cookie jar, and no system-wide
process kill: `stop()` acts on the process object that was launched.

## Where data lives

| Data | Location |
| --- | --- |
| Run checkpoint and redacted events | `.runs/<run_id>/` |
| Browser profile (cookies, cache, history) | `.runs/<run_id>/profile`, removed on exit |
| Email and username queues, account record, egress plan | `data/` |
| Passwords, TOTP secrets, mailbox and CAPTCHA secrets | OS keyring only |

Nothing is written outside the working directory except the keyring entry. The profile is the one
place a cookie lives, and it is never copied into a checkpoint, an export, a diagnostics bundle or a
commit. See [PRIVACY.md](PRIVACY.md).

## What is deliberately absent

No headless mode, no off-screen window, no hidden tab, no proxy rotation, no rented phone numbers,
no rented CAPTCHA tokens in a shared pool, and no unbounded spawning. The reasons are in
[SAFETY.md](SAFETY.md); the failure modes and their recovery are in [FAILURES.md](FAILURES.md).
