# Warm-up planner - a readable budget

Warm-up is what an account does **after** creation and before it starts posting: follow a few
people, like a few posts, read for a while. It is a session policy, not a per-account override
(#48): one plan, the same counts for every account, different jitter so two accounts do not act in
lockstep.

This module is the **planner**. It is deterministic, offline and safe to run today. It never opens a
browser and never touches an account. The runner that spends the plan is #65 and is deliberately
blocked on the browser layer.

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

## Rules the planner enforces

- `days < 0`, `accounts < 1`, an unknown curve, `active_hours` outside 0-24, or a rest day outside
  `1..days` is `E-WARMUP-INVALID`.
- A budget above a ceiling, or `follows + likes > actions_per_day`, is `E-WARMUP-LIMIT`.
- Rest days stay in the plan with zero actions and no slots, so the calendar still adds up.
- Every account gets the same follow/like counts. Only the time jitter differs, derived from
  `seed + account_index`.
- A plan is deterministic for a given seed. The same command twice gives the same table.

## What it does not do

- No browser, no login, no state file, no progress.
- No posting, replying or messaging. Warm-up is follows and likes only.
- No per-account override. That is the point of #48.
- No automatic continuation into the runner. `consent-warmup` only prints or saves the budget.

## Tests

```console
$ pytest tests/test_warmup.py -q
15 passed
```

The suite covers `days=0`, the day-one 20% rule, every ceiling across 25 seeds and three curves,
assertive vs gentle, rest days, identical counts with different jitter, typed refusals, monotonic
ramp, the table, JSON save/reload and the CLI exit codes.
