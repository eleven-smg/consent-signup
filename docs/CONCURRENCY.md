# Parallel workers: a switch, a number, and two measured bounds

Parallelism multiplies a bug. A mistake in a sequential run costs one account; the same mistake
across ten costs ten. So it is a decision the operator takes, with the arithmetic shown before
anything starts, and the switch is off by default.

There is **no fixed worker cap**. The two real bounds are the ones that would actually stop the
machine:

| Bound | What it means | Refusal |
| --- | --- | --- |
| Egress | One worker per pinned proxy (#32). Ten live proxies allow ten workers; four is not a policy limit. | `E-CONCURRENCY-PROXIES`, naming the worker count and the proxy count |
| Memory | A headed browser, a fresh profile, a checkpoint and its share of the runtime are estimated at **1200 MB per worker**. If the total exceeds free RAM minus a 25% reserve, the run would swap. | `E-CONCURRENCY-MEMORY`, naming the estimate, the free memory, the reserve and the largest count that fits |

The egress bound is checked first: it is cheaper, and a hopeless memory budget should not hide the
clearer refusal.

## The setting

```json
{ "concurrency": { "enabled": false, "workers": 1 } }
```

`enabled` is `false` by default. `workers` is `1` by default, minimum `1`, and has no numeric
ceiling. A disabled setting with a worker count other than one is rejected when it is loaded, so a
stale `"workers": 8` cannot quietly turn parallelism back on.

## The plan, before anything starts

```console
$ consent-signup --worker-plan 4 --proxy-count 10 --available-mb 32768
concurrency  on, 4 worker(s)
proxies      10 live
memory       4 x 1200 MB = 4800 MB; 32768 MB available, 8192 MB reserved
fits         yes, up to 20 worker(s) on this machine
nothing was started
```

`--available-mb` is for a reproducible demonstration; without it the free memory is measured on the
machine that runs the command (Windows `GlobalMemoryStatusEx`, POSIX `sysconf`).

More workers than proxies:

```console
$ consent-signup --worker-plan 10 --proxy-count 4 --available-mb 32768
E-CONCURRENCY-PROXIES: 10 workers were asked for but only 4 proxies are live; one worker per pinned
proxy is the bound
$ echo $LASTEXITCODE
3
```

A count that would swap:

```console
$ consent-signup --worker-plan 8 --proxy-count 10 --available-mb 4096
E-CONCURRENCY-MEMORY: 8 workers need about 9600 MB and this machine has 4096 MB free with 1024 MB
kept in reserve; 2 worker(s) fit
```

## `--allow-memory-risk`

The switch removes the reserve, not the limit. It prints the same numbers, then asks for the word
`risk`:

```console
$ consent-signup --worker-plan 6 --proxy-count 10 --available-mb 8192 --allow-memory-risk
concurrency  on, 6 worker(s)
proxies      10 live
memory       6 x 1200 MB = 7200 MB; 8192 MB available, no reserve (risk accepted)
fits         yes, up to 6 worker(s) on this machine

no reserve: other programs may be pushed into swap
type risk to continue: risk
nothing was started
```

A wrong answer starts nothing and exits `3`. Above the memory that is actually free, it still
refuses, because that is not a reserve question:

```console
$ consent-signup --worker-plan 8 --proxy-count 10 --available-mb 8192 --allow-memory-risk
E-CONCURRENCY-MEMORY: 8 workers need about 9600 MB and this machine has 8192 MB free with 0 MB kept
in reserve; 6 worker(s) fit
```

## The pool that runs the plan

`consent_signup.workers` is the other half: it takes a `WorkerPlan` and runs one job per worker.

```python
from pathlib import Path

from consent_signup.concurrency import Concurrency, plan
from consent_signup.workers import Pool, render_reports

chosen = plan(Concurrency(enabled=True, workers=3), proxies=3, available_mb=32768)
pool = Pool(chosen, root=Path(".runs/pool"), proxies=("proxy-1", "proxy-2", "proxy-3"))
reports = pool.run(run_one_account)  # one call per slot, at most three at a time
print(render_reports(reports))
```

What the pool guarantees, and what it deliberately does not:

- **The switch is honoured.** With concurrency off it runs one job on the calling thread: no extra
  thread, no extra context, nothing to stop.
- **One slot per worker, one profile per slot.** A slot owns its profile directory (through the
  identity registry from #34), its checkpoint path and its proxy label, so two workers cannot share a
  cookie jar. The registry's `max_profiles` therefore applies per worker, not per run.
- **`stop_all()` stops intake, not work in progress.** Queued jobs are reported as `skipped`; a job
  already running finishes the step it is on, which is what leaves its checkpoint loadable. Nothing
  is killed by name and no thread is abandoned.
- **One failure does not stop the others.** Each report carries its own outcome, its taxonomy code and
  the first line of its message.
- **One CAPTCHA solve at a time.** `with pool.solve():` is a global lock across every worker, so a
  budget cannot be spent many times in the same second. `pool.gate.peak` is 1 by construction and a
  test asserts it.
- **Reservations are serialised in-process.** The vault's own lock refuses a second holder rather
  than waiting (right for a UI, wrong for a busy pool), so `pool.reserve_address(vault)` and
  `pool.next_username(vault)` hold one pool-wide lock across each read-check-write. Two workers in
  one run cannot take the same address or name; another process still gets the honest `VaultBusy`.

## What is not built yet

The arithmetic and the pool are in place; the run layer is not yet wired to the driver, so no real
account is created by a worker:

- a worker that drives the browser through the six steps;
- the step map grouped per worker with its own take-over (#6);
- two workers with two proxies creating two accounts at once against a fake browser.

Those acceptance items stay unticked on #44 until that wiring lands. Everything else on the list -
the switch, the bounds, per-worker profiles, the shared-vault proof, `Stop all` and the serialised
solver - is built and tested.

## How it is tested

`tests/test_concurrency.py` covers the default off state, the no-ceiling setting, ten workers with
ten proxies accepted, more workers than proxies refused with both numbers, the egress check winning
over the memory check, a memory refusal that names the largest safe count, the 25% reserve,
`--allow-memory-risk` dropping the reserve but still refusing above free RAM, a measurement failure
turning into a typed refusal, the rendered arithmetic, both taxonomy codes, and the CLI: a printed
plan, both refusals, the typed confirmation, the wrong confirmation, the still-refuses case, a
worker count below one, and the flags used without `--worker-plan`.

`tests/test_workers.py` covers the pool: one job on the calling thread when the switch is off, ten
slots with ten distinct profiles, checkpoints and proxies, one failure among three leaving the other
two ok, a worker's own code surviving, a stop before the run skipping every worker, a running job
allowed to finish, every checkpoint loadable after a stop, two workers never taking the same address
or username from a shared vault, an exhausted vault naming `E-WORKER-EXHAUSTED`, the solver gate's
peak of 1 across four workers and two raw threads, the profile cap applying per worker, and the
summary renderer for ok, failed and skipped rows.
