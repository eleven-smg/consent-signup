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
| Parallel worker pool | `workers` | working without a browser (#44) |
| Unattended rules | `unattended` | refusal and pause matrix working; live view is #6 (#43) |
| Step map | `stepmap` | terminal control surface working |
| Step-map window | `stepview`, `stepwindow` | real Tk window working; not yet wired to the driver (#6) |
| Live view | `liveview` | redaction and cadence working; browser feed pending (#43) |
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

`consent_signup.workers` is that sentence as code: one `Slot` per worker (profile, checkpoint, proxy),
a pool that runs at most `plan.workers` jobs, `stop_all()` that stops intake and lets the running step
finish, one failure that does not stop the others, one global CAPTCHA gate and one in-process lock in
front of vault reservations. See [CONCURRENCY.md](CONCURRENCY.md).

## Why browser contexts, not Chrome profiles (#34)

A signed-in Chrome profile is built for a handful of people sharing a laptop. It is a single
directory with its own lock, its own singleton and its own "who is using Chrome" state, and it does
not scale to a queue of accounts: the picker becomes a list you cannot read, two runs collide on the
same lock, and the shortcut everybody reaches for is a system-wide browser kill that closes the
operator's own windows.

So the unit is a Playwright **persistent context**, not a Chrome profile. One call,
`launch_persistent_context(user_data_dir=...)`, gives that context its own cookies, localStorage,
cache and service workers; disposing the context and its directory ends the identity. There is no
picker, no shared lock with the operator's browser, and nothing to close by name.

- The directory is per account: `.runs/profiles/<account_id>`, registered in
  `data/identities.state.json` with the proxy label it was created under.
- The proxy is set on the context at creation, so two contexts in one run cannot leak into each
  other's route; reusing a profile under a different proxy label is refused (`E-PROFILE-ROUTE`).
- A restart reuses the same directory, because that is what keeps an account signed in; `reset`
  removes the directory and the entry, and checks that the directory is gone.
- A profile is refused (`E-PROFILE-DIR`) if it sits inside — or would contain — the operator's own
  Chrome, Edge, Chromium, Brave or Firefox data, so a reset can never delete real browsing data.
- A hard cap (`max_profiles`, default 50) refuses the next profile (`E-PROFILE-LIMIT`) instead of
  filling the disk silently.

The cost is memory: a context is heavier than a tab. That is accepted, capped at one account at a
time per worker, and measured before a run rather than assumed. See [BROWSER.md](BROWSER.md).

## Where data lives

| Data | Location |
| --- | --- |
| Run checkpoint and redacted events | `.runs/<run_id>/` |
| Browser profile (cookies, cache, history) | `.runs/<run_id>/profile`, or `.runs/profiles/<account_id>`, removed on reset |
| Email and username queues, account record, egress plan | `data/` |
| Passwords, TOTP secrets, mailbox and CAPTCHA secrets | OS keyring only |

Nothing is written outside the working directory except the keyring entry. The profile is the one
place a cookie lives, and it is never copied into a checkpoint, an export, a diagnostics bundle or a
commit. See [PRIVACY.md](PRIVACY.md).

## What is deliberately absent

No headless mode, no off-screen window, no hidden tab, no proxy rotation, no rented phone numbers,
no rented CAPTCHA tokens in a shared pool, and no unbounded spawning. The reasons are in
[SAFETY.md](SAFETY.md); the failure modes and their recovery are in [FAILURES.md](FAILURES.md).
