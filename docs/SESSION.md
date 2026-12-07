# One run, one profile, one process

The audited tools share a habit: before starting, they kill every browser on the machine, and
between accounts they clear browsing data through the settings page. The first closes the operator's
own windows and every unsaved tab. The second is a best-effort wipe of a profile that was never
separate in the first place.

This project does the boring version instead. Each run gets its own directory, its own profile, and
its own process, and nothing outside that is touched.

## What it guarantees

| Guarantee | How |
| --- | --- |
| A run starts from an empty profile | `.runs/<run_id>/profile` is created fresh; a directory that already holds a profile is refused with `E-SESSION-EXISTS` |
| Two runs cannot see each other | separate directories, and the profile is removed when the run ends |
| Only the process we started is stopped | the launched object is recorded; `stop()` calls its `terminate()`, never a name |
| The process cannot outlive the run | Windows: a job object with kill-on-close, whose handle is never closed; Linux: `PR_SET_PDEATHSIG` before `exec`. Killing the tool kills the browser it started |
| Teardown happens on every path | one context manager: normal exit, exception and Ctrl-C all run the same `stop()` and `reset()` |
| Removal is proven | `reset()` removes the profile and then checks that it is gone |
| No system-wide kill exists in the source | a test walks `src/` and fails on `taskkill`, `pkill` or `killall` |

## The layout

```text
.runs/<run_id>/
  checkpoint.json      state, step and history (the run layer)
  events.jsonl         the redacted log
  profile/             the browser user-data directory, this run only
```

The profile is created with owner-only permissions. It is the one place a cookie lives; nothing
copies it into a checkpoint, an event log, a diagnostics bundle, an export or a commit.

## The API

```python
from consent_signup.session import Session

with Session("run-1", keep_profile=False) as session:
    session.launch(["chrome", f"--user-data-dir={session.profile}"])
    # ... the steps ...
# here: the process is stopped and the profile is gone, on every path
```

| Member | What it does |
| --- | --- |
| `Session(run_id, root=".runs", keep_profile=False, launcher=spawn)` | validate the run id and fix the paths; nothing is created yet |
| `open()` | create the run directory and an empty profile, or refuse to reuse one |
| `launch(command)` | start one process and record it; returns the pid |
| `pid` | the recorded pid, or `None` |
| `stop()` | stop the recorded process only; safe twice, safe after it exited |
| `reset()` | stop, remove the profile, check that it is gone |
| the context manager | `open()` on entry; `stop()` and, unless `keep_profile`, `reset()` on exit |

A run id is a directory name, so `../escape`, `a/b` and an empty id are refused before anything is
created.

## Checking it on your machine

```console
$ consent-signup --session-check demo
run      .runs/demo
profile  .runs/demo/profile
empty    yes
removed  the profile, and its absence was checked
```

Nothing is launched: the check proves the directory half, which is the half that can be proven
before the driver exists. Running it twice is safe because the first one removes what it created. If
a profile is already there with something in it, the check refuses and leaves it alone:

```console
$ consent-signup --session-check demo
E-SESSION-EXISTS: .runs/demo/profile already holds a browser profile; finish or reset that run first,
or start a new run id
```

## `--keep-profile`

```console
$ consent-signup --session-check demo --keep-profile
run      .runs/demo
profile  .runs/demo/profile
empty    yes
kept     the profile is still there; it holds cookies and history, so delete it
```

The switch exists for debugging a page that only misbehaves after a login. It is a privacy decision:
the kept directory holds live session cookies for every account that run touched, so it must be
deleted by hand, and it must never be attached to a bug report. The diagnostics bundle never includes
it.

## The driver uses this module

`consent-browser drive` now opens its window inside `Session`, so the directory rule applies to the
real browser: the profile is `.runs/<run_id>/profile`, a run id is generated per launch
(`drive-YYYYmmdd-HHMMSS`), `--run-id` and `--root` override it, and a directory that already holds a
profile is refused with `E-SESSION-EXISTS` before Playwright is imported. `--keep-profile` skips
the removal and is documented as a privacy decision.

A live smoke on 2026-12-06 opened the entry page in a fresh run, filled the address, closed the
window, and left no profile directory and no `chrome.exe` process carrying that profile path. The
profile is removed only after the browser releases it, so a successful removal is itself evidence
that the window closed cleanly on Windows.

## What is not built yet

- The cookie-level proof. A fake process proves the bookkeeping and the directory lifecycle; that a
  real browser writes no cookie outside the profile has not been instrumented yet.
- A pid file on disk, so a crash that skips teardown can be cleaned up on the next start. Today the
  rule is "the next run uses a new id", which is simpler and cannot stop the wrong process.

Containment is built: a hard kill of the tool no longer leaves the browser running on Windows or
Linux. macOS has no parent-death primitive, so there the child is only in its own session and a hard
kill can orphan the window; `SAFETY.md` states that gap.

## How it is tested

`tests/test_session.py` injects a fake process through `launcher` for the bookkeeping tests, so the
default suite starts no browser. It covers the fresh profile and its permissions, two runs with
separate directories, a second run that cannot see the first run's cookies, a leftover profile that is
refused rather than reused, reset and its absence check, the pid and command recorded at launch, a
second live launch refused, a new launch after the first exited, stopping only the recorded process, a
stubborn process that is killed, the three teardown paths, `keep_profile`, the CLI check, and the
static scan with a planted kill to prove the scan works.

Two tests launch real processes. `stop` ends the child it recorded. The containment test starts a
helper that launches a child through the same `spawn`, reads the child pid, kills the helper outright
and then waits for the child to disappear: the row #16 was missing. The same kill against a plain
`Popen` leaves the child alive, which is how we know the test is measuring containment and not luck.
