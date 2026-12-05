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

## What is not built yet

This is the arithmetic half. It starts no browser and creates no worker. Still waiting on the run
layer and the driver:

- per-worker profile, checkpoint and log (#34, #6, #14);
- two workers with two proxies creating two accounts at once, with a fake browser;
- two workers never reserving the same address or username from a shared vault;
- `Stop all` leaving every checkpoint resumable;
- one CAPTCHA solve in flight at a time across all workers.

Those acceptance items stay unticked on #44 until the driver lands. The numbers above are the part
that can be proven now, and the docs say which part that is.

## How it is tested

`tests/test_concurrency.py` covers the default off state, the no-ceiling setting, ten workers with
ten proxies accepted, more workers than proxies refused with both numbers, the egress check winning
over the memory check, a memory refusal that names the largest safe count, the 25% reserve,
`--allow-memory-risk` dropping the reserve but still refusing above free RAM, a measurement failure
turning into a typed refusal, the rendered arithmetic, both taxonomy codes, and the CLI: a printed
plan, both refusals, the typed confirmation, the wrong confirmation, the still-refuses case, a
worker count below one, and the flags used without `--worker-plan`.
