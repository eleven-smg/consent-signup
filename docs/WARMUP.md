# Warm-up planner - a readable budget

Warm-up is what an account does **after** creation and before it starts posting: follow a few
people, like a few posts, read for a while. It is a session policy, not a per-account override
(#48): one plan, the same counts for every account, different jitter so two accounts do not act in
lockstep.

The package has two halves. The **planner** is deterministic, offline and safe to run today. The
**runner core** owns the state file, the resume rule and the budget arithmetic; its browser
adapter is not wired yet (#6/#14), so a live run refuses and `--dry-run` is the safe path.

## The ceilings

| Budget | Ceiling per day |
| --- | --- |
| follows | 20 |
| likes | 50 |
| total actions | 75 |

They are hard limits, not defaults to be tuned per account. A request above one is refused with
`E-WARMUP-LIMIT` and the limit named in the message. A plan that would exceed the daily total is
refused too, never silently clipped.

## A real plan

```console
$ consent-warmup plan --days 7 --accounts 2 --seed 4
warm-up plan: 7 day(s), 2 account(s), steady
timezone Africa/Lagos  active 09:00-22:00  seed 4
ceilings: 20 follows, 50 likes, 75 actions/day

day  follows  likes  total  browse  slots
  1        4     10     14    21m  09:25, 15:29
  2        7     17     24    36m  09:16, 13:35, 17:40
  3        9     23     32    48m  09:19, 12:15, 15:14, 18:11
  4       12     30     42    60m  09:35, 11:45, 14:28, 16:13, 19:24
  5       15     37     52    60m  09:43, 11:44, 13:33, 15:27, 17:21, 19:16
  6       17     43     60    60m  09:26, 11:23, 13:11, 15:26, 17:27, 19:22
  7       20     50     70    60m  09:20, 11:29, 13:28, 15:50, 17:33, 19:15

slots above are account 0; other accounts use the same counts with different jitter
```

Day 1 is 20% of the ceiling. The ramp reaches 100% by day 7, then holds. `gentle` halves the first
three days; `assertive` reaches 100% on day 3. The default is `steady`.

## Commands

```console
$ consent-warmup plan --days 14 --accounts 5 [--json] [--out plan.json]
$ consent-warmup show plan.json [--json]
$ consent-warmup session [--off] [--show-config] [--dry-run] [--config PATH]
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `--days` | `14` | length of the plan; `0` means skip warm-up and returns an empty plan |
| `--accounts` | `1` | how many accounts share the counts |
| `--timezone` | `Africa/Lagos` | label used in the plan |
| `--active-hours` | `9-22` | local window; slots stay inside it |
| `--curve` | `steady` | `gentle`, `steady` or `assertive` |
| `--seed` | `0` | jitter seed; the same seed always gives the same slots |
| `--follows-per-day` | `20` | ceiling is 20 |
| `--likes-per-day` | `50` | ceiling is 50 |
| `--actions-per-day` | `75` | ceiling is 75; follows + likes may not exceed it |
| `--rest-days` | none | comma-separated day numbers with zero actions, e.g. `1,7` |
| `--out` | none | write the plan as JSON |
| `--json` | off | print the plan as JSON |

Session plan commands:

| Flag | Default | Meaning |
| --- | --- | --- |
| `--off` | off | skip warm-up for this session (mode off) |
| `--show-config` | off | print the session plan as JSON and exit |
| `--dry-run` | off | show counts, sources and resolved targets without acting |
| `--config` | `data/warmup-session.json` | session config path |

## Rules the planner enforces

- `days < 0`, `accounts < 1`, an unknown curve, `active_hours` outside 0-24, or a rest day outside
  `1..days` is `E-WARMUP-INVALID`.
- A budget above a ceiling, or `follows + likes > actions_per_day`, is `E-WARMUP-LIMIT`.
- Rest days stay in the plan with zero actions and no slots, so the calendar still adds up.
- Every account gets the same follow/like counts. Only the time jitter differs, derived from
  `seed + account_index`.
- A plan is deterministic for a given seed. The same command twice gives the same table.

## The session plan (#48)

The planner above budgets the days. `consent_signup.warmup.session` decides **which** handle and
**which** post an action would be, and proves that none of them came from outside the operator's
fence. It is a library today: the live follow and like clicks wait for the driver (#6).

### One plan for the whole session

`SessionPlan` is frozen and has no account field at all - a test asserts that no field name
contains "account". The account id is an input to the *seed*, never to the plan, so two accounts in
one session cannot be given different rules.

- `mode`: `off`, `ask` or `auto`. `off` resolves no actions even with full sources, and
  `skipped_reason()` says why. `auto` still needs one approval record: there is no `none` mode.
- `approval`: `batch` (the resolved list is shown once) or `per_action` (a pause before each one).

### The shared count object

```json
{"mode": "range", "min": 1, "max": 5}
{"mode": "choices", "choices": [1, 3, 5, 7]}
{"mode": "fixed", "value": 5}
```

`range` is uniform between `min` and `max` inclusive (tested over 5,000 draws), `choices` only ever
returns a listed value, `fixed` is exact. A count that can only be zero marks the stage `skipped`,
not failed.

### Follow sources

| Source | What it supplies |
| --- | --- |
| `saved_pool` | one handle per line from the operator's file |
| `signup_suggestions` | handles captured on the recommendation screen during onboarding |
| `reference_accounts` | the **public** following list of accounts the operator named |
| `previous_accounts` | the operator's own earlier accounts |
| `manual` | handles pasted at approval time |

Only the enabled sources are unioned, and every handle keeps its provenance. A handle that appears
in two sources records both. A **decoy handle** in a disabled source can never be picked: a test
puts one in `signup_suggestions` while only `saved_pool` is enabled and asserts it is absent.

A private following list raises `E-WARMUP-REFERENCE-PRIVATE` instead of silently returning nothing.
The reference account itself is never followed, even when it appears in its own following list or
in the saved pool.

### Like surfaces

`home_first`, `home_refresh`, `home_after_follow`, `search_keywords`, `approved_profiles`. Only the
enabled surfaces contribute items, and each item keeps its surface so "why did it like that post"
has an answer.

**Eligibility**: original posts only. Replies, reposts, quotes, ads, promoted posts, the account's
own posts and anything already liked are excluded. Sensitive media is excluded unless
`allow_sensitive` is true.

### Pick modes

| Mode | Rule |
| --- | --- |
| `first_n` | the first N eligible items in load order |
| `random_n` | N distinct items, drawn uniformly from the seeded pool |
| `positions` | only the 1-based positions listed, e.g. `[1, 3, 5, 7]`; positions past the end are ignored |

### Caps

- Follows at most **20** per account per day, likes at most **50**: a count whose maximum exceeds
  the ceiling raises `E-WARMUP-CAP` in the constructor, before any target is resolved.
- 20 + 50 is 70 actions, so the 75-action daily ceiling cannot be crossed by any plan that passes
  the two per-kind caps. The planner's own `--actions-per-day` ceiling still applies to the budget.
- `follows_total_max` (30) and `likes_total_max` (100) bound the plan's lifetime, and the draw is
  capped by the pool size as well.

### Seed and record

Every choice comes from `random.Random(f"{account_id}:{day}:{stage}:{nonce}")`. The same seed gives
the same resolved list; a different nonce changes the draw. `Resolved.to_dict()` records the account,
the day, the nonce, the counts drawn and every target with its sources.

### Approval

`approve(plan, at=...)` stores the plan's SHA-256 fingerprint. `require_approval` refuses with
`E-WARMUP-APPROVAL` when there is no record, or when the fingerprint no longer matches: changing a
source or a count invalidates the saved `auto` approval, and a test proves both.

### Health gate

`check_health(health)` reads the visibility result (#47):

| Result | What happens |
| --- | --- |
| `good`, `ok` | start |
| `poor`, `unknown`, `not-measurable` | `E-WARMUP-HEALTH` unless the operator passes `override=True` |
| `suspended`, `deleted`, `protected`, `logged-out` | refused even with an override |

### Restart

`Progress` records each completed target as `follow:<handle>` or `like:<post id>` and saves
atomically. `remaining()` skips what was spent, and `complete()` raises on a repeat. A progress file
for another account or day is refused rather than reused.

### No write path

A test reads the module and fails on `requests.`, `urlopen`, an `http` URL, or any
`post`/`dm`/`repost`/`quote` function. This module resolves targets; it never performs them.

## The runner core (#65)

`consent-warmup run` owns the state file, the resume rule and the budget arithmetic. It does not own
a browser: a live run refuses with the browser issue, and `--dry-run` works today.

### State

`data/warmup/<account>.json` holds the plan fingerprint, the day, the next slot, the actions spent
today and whether the run is paused.

| Situation | Result |
| --- | --- |
| restart after a completed slot | resumes at the next slot, never repeats one |
| plan edited after the account started | `E-WARMUP-PLAN-CHANGED`, the state file is named |
| corrupt or hand-edited state | `E-WARMUP-STATE`, never a fresh start |
| state claims more than the day allows | `E-WARMUP-BUDGET`, refuses to continue |
| challenge or checkpoint | pauses with a reason; never retries through it |

### Inspect the next slot

```console
$ consent-warmup plan --days 3 --seed 2 --out plan.json
wrote plan.json

$ consent-warmup run --plan plan.json --account demo --dry-run
account demo  day 1/3  next slot 09:13
remaining follows 4  likes 10  actions 14
```

`--dry-run` writes nothing and opens nothing. A live `run` refuses:

```console
$ consent-warmup run --plan plan.json --account demo
the warm-up runner needs the visible browser layer (#6/#14); use --dry-run to inspect the next
slot and the remaining budget
```

### Pause and resume

A challenge, checkpoint, CAPTCHA or rate-limit notice pauses the account. After the operator handles
the page:

```console
$ consent-warmup status --plan plan.json --account demo
account demo  day 1/3
today follows 1  likes 1  actions 2
paused  challenge

$ consent-warmup resume --plan plan.json --account demo
resumed demo at day 1, next slot 2
```

`status` prints the day, today's counts and the pause reason. `resume` clears the pause; the next run
continues at the slot after the one that blocked.

### Budget, twice

The planner refuses an over-limit plan. The runner also refuses to spend past the day's budget if
the state file was edited, and refuses an adapter result that asks for more follows, likes or
actions than remain.

## What it does not do

- No browser adapter yet; a live run refuses and `--dry-run` is the safe path.
- No posting, replying or messaging. Warm-up is follows and likes only.
- No per-account override. That is the point of #48.
- No automatic retry through a challenge.

## Tests

```console
$ pytest tests/test_warmup.py tests/test_runner.py -q
30 passed
```

The planner suite covers `days=0`, the day-one 20% rule, every ceiling across 25 seeds and three
curves, assertive vs gentle, rest days, identical counts with different jitter, typed refusals,
monotonic ramp, the table, JSON save/reload and the CLI exit codes.

The runner suite covers three slots running and stopping, a restart resuming without a repeat, a
changed plan hash, a challenge pausing without a retry, a tampered state refusing to overspend, an
adapter result over the remaining budget, a corrupt state, a bad account id, a side-effect-free
dry run, rest-day skipping, plan round-tripping and the CLI status/resume paths.
