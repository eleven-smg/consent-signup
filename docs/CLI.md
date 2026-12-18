# Command line

Thirteen commands, one exit-code contract, no browser. If a wrapper script needs to tell "the tool
refused" from "the tool broke", this page is the answer.

```console
$ consent-signup --dry-run
$ consent-signup --report .runs/<run_id>/checkpoint.json
$ consent-signup --vault data/emails.txt
$ consent-signup --usernames data/usernames.txt
$ consent-signup --accounts [data/accounts.jsonl]
$ consent-signup --accounts --export accounts.csv [--with-secrets]
$ consent-signup --reveal <account_id>
$ consent-signup --profile-preview <seed> [--data-dir data] [--json]
$ consent-signup export <run_id> [--out PATH] [--since T] [--step STEP]
$ consent-signup --egress [data/egress.state.json]
$ consent-signup --mailbox-check imap.gmail.com --mailbox-user <address>
$ consent-signup --session-check <run_id> [--keep-profile]
$ consent-signup --worker-plan <workers> --proxy-count <n> [--available-mb <n>] [--allow-memory-risk]
$ consent-signup --diagnose RUN_ID
$ python -m consent_signup --dry-run
```

Two more commands ship in the same package, with their own pages:

- `consent-warmup` - print or save a warm-up budget: [WARMUP.md](WARMUP.md).
- `xray` - sample one public account, report on it, write a brief: [XRAY.md](XRAY.md).

## `--dry-run`

Prints the step map and walks a synthetic run through every transition. It never launches a
browser, reads a mailbox or writes a file.

```console
$ consent-signup --dry-run
consent-signup 0.1.0 - dry run, no browser will be launched
step map: email -> captcha -> verify -> birthday -> signup -> profile -> notifications -> review
transitions: idle -> running
  [ ] email          collect an address the user controls
  ...
  final state: done
  completed:   email, captcha, verify, birthday, signup, profile, notifications, review
```

With `--json`:

```json
{
  "completed": ["email", "captcha", "verify", "birthday", "signup", "profile", "notifications", "review"],
  "final_state": "done",
  "steps": [{"prompt": "collect an address the user controls", "step": "email"}],
  "version": "0.1.0"
}
```

## `--report CHECKPOINT`

Loads a checkpoint, validates its schema, and prints a **redacted** summary. Redaction happens on
read as well as on write: a checkpoint edited by hand cannot get a credential into your terminal.

```console
$ consent-signup --report .runs/9f3/checkpoint.json
run        9f3c1e...
state      paused
step       verify
completed  email, captcha, verify
history    4 transition(s)
  2026-12-03T10:00:00+00:00  idle -> running
  ...
```

- `--json` emits the same data as one object.
- A `<checkpoint>.captcha.json` sibling adds the paused challenge's source, fixed reason and
  timeout-confirmation flag. `<checkpoint>.onboarding.json` adds onboarding decisions. Invalid
  sidecars are refused rather than half-read.
- A checkpoint with `captcha_mode` or solve attempts prints `solve mode` and a secret-free line per
  attempt (provider, step, outcome, duration) plus the summed estimated cost. The JSON form adds a
  `captcha_policy` object with the mode, attempts and cost.
- `--strict` refuses a checkpoint containing a field this version does not know. Without it,
  extra fields are ignored so an older binary can still read a newer file.

## `--vault EMAILS`

Prints the queue behind `data/emails.txt`: how many addresses are available, reserved, used and
failed, then one row per address with the local part masked.

```console
$ consent-signup --vault data/emails.txt
vault      data/emails.txt
available  2
reserved   0
used       3
failed     0
  used      d*********@gmail.com  x01
  used      d*********@gmail.com  x02
  available d*********@gmail.com
  available d*********@gmail.com
```

The mask keeps the first character and the domain so an operator can recognise a row, and destroys
the rest so a screenshot or a pasted report does not leak an address. `--json` emits the same rows
as an object. The source file and the state sidecar are only read.

## `--usernames PATH` — the username queue

```console
$ consent-signup --usernames data/usernames.txt
vault      data/usernames.txt
cursor     devine
available  1
taken      1
used       0
failed     0
invalid    0
  taken     devine
  available devine_x
```

Shows the cursor (the last attempted name) and one row per candidate. `--json` emits the same data.
The source file and the state sidecar are only read; a missing file is exit code `2`.

## `--accounts [PATH]` — the account record, masked

Reads `data/accounts.jsonl` (or `PATH`), folds the create/update records, and prints one row per
account. The address is masked to its first character and domain; no password is printed.

```console
$ consent-signup --accounts
accounts   data/accounts.jsonl
count      1
  3f2b1a2c  x        devine_x             d*********@gmail.com           confirmed  health - stage 0
```

`--json` emits the same rows as `{"path": ..., "accounts": [...]}`. A missing file is an empty
record, not an error.

## `--export PATH` — CSV without secrets

```console
$ consent-signup --accounts --export accounts.csv
exported 1 account(s) to accounts.csv
```

The default export contains every field except secrets. `--with-secrets` adds a `password` column and
is refused with exit code `3` if the destination is inside the repository
(`E-ACCOUNT-EXPORT-INSIDE-REPO`). It needs a working keyring. See `docs/ACCOUNTS.md`.

## `--reveal ACCOUNT_ID` — one password, after confirmation

```console
$ consent-signup --reveal 3f2b1a2c-...
Type the username for 3f2b1a2c-... to reveal its password: devine_x
```

The typed username must match the account. A mismatch is exit code `3`; an unknown id is exit code
`2`. It prints exactly one password and writes nothing. A missing keyring backend is exit code `3`
with `E-VAULT-NO-KEYRING`.

## `--profile-preview SEED` — a local profile, written nowhere

```console
$ consent-signup --profile-preview account-1 --data-dir data
seed        9f1f3ad68a46400487ccc38709dbd978
display     Example Person
birthdate   1999-04-12  (age 27)
bio         Hiking most days. Learning in public.
avatar      data/avatars/me.png
skipped     -
```

`SEED` is normally the `account_id`. The same seed always produces the same profile. `--json` emits
the same object plus `age`. Missing source files fall back to small built-in lists; an invalid avatar
is exit code `3` with `E-PROFILE-AVATAR-INVALID`, and a missing Pillow install is `E-PROFILE-NO-PILLOW`.
See `docs/PROFILES.md`.

## `export RUN_ID` — a redacted JSONL view of one run

```console
$ consent-signup export 3f2b1a2c --runs-dir .runs
exported 42 event(s) to .runs/3f2b1a2c/export.jsonl
read it before sharing: redaction is defence in depth, not a guarantee
```

`RUN_ID` is a directory under `--runs-dir` (default `.runs`) or a path to the run directory or its
`events.jsonl`. Every record is redacted on the way out and the finished line is **re-scanned**:
if anything credential-shaped survives, the command exits `3` with `E-EXPORT-RESCAN`, names the
line, and writes no file. `--since` keeps events at or after an ISO timestamp; `--step` keeps one
step. `--out` writes somewhere else. A missing log is `E-EXPORT-NO-EVENTS`; a bad line is
`E-EXPORT-BAD-EVENT` with its number.

## `--egress [PATH]` — the proxy plan, labels only

```console
$ consent-signup --egress
state      data/egress.state.json
mode       proxy
proxies    10
share      2
dropped    0
  account-0  http://10.0.0.1:8080
  account-1  http://10.0.0.1:8080
```

Reads a plan written by `consent_signup.egress`; it never touches the proxy file and never prints a
credential. `--json` emits the same object. A missing or corrupt file is exit code `2` with
`E-EGRESS-STATE`. See `docs/EGRESS.md`.

## `--mailbox-check HOST` - prove the app password works

```console
$ consent-signup --mailbox-check imap.gmail.com --mailbox-user you@gmail.com
mailbox ok: imap.gmail.com INBOX, 0 code(s) in the last 10 minutes
```

Reads the app password from the OS keyring at `consent-signup/mailbox`, connects over TLS, selects
the folder read-only and scans the last 10 minutes. Only counts are printed; the address, the
password and any code stay out of the output. `--mailbox-folder NAME` changes the folder (default
`INBOX`). A refused login is `E-MAILBOX-AUTH` and an unreachable host is `E-MAILBOX-DOWN`, both exit
code `3`, because retrying a wrong password only hides the cause. See `docs/MAILBOX.md`.

## `--session-check RUN_ID` - a fresh profile, then gone

```console
$ consent-signup --session-check demo
run      .runs/demo
profile  .runs/demo/profile
empty    yes
removed  the profile, and its absence was checked
```

Creates the run directory and an empty profile, prints where they are, and removes the profile
again. Nothing is launched. A profile that already holds something is refused with `E-SESSION-EXISTS`
and left untouched, exit code `3`. `--keep-profile` keeps the directory for debugging and prints the
privacy consequence; a kept profile holds live session cookies, so delete it before sharing anything.
See `docs/SESSION.md`.

## `--worker-plan WORKERS` - what parallelism would cost

```console
$ consent-signup --worker-plan 4 --proxy-count 10 --available-mb 32768
concurrency  on, 4 worker(s)
proxies      10 live
memory       4 x 1200 MB = 4800 MB; 32768 MB available, 8192 MB reserved
fits         yes, up to 20 worker(s) on this machine
nothing was started
```

Prints the arithmetic of a parallel run and starts nothing. More workers than live
proxies is `E-CONCURRENCY-PROXIES`, exit `3`, with both numbers in the message. A
count that would exceed free memory minus a 25% reserve is `E-CONCURRENCY-MEMORY`,
exit `3`, naming the largest count that fits. `--available-mb` replaces the measured
free memory for a reproducible demonstration. `--allow-memory-risk` removes the
reserve after the word `risk` is typed, and still refuses above the memory that is
free. See `docs/CONCURRENCY.md`.

## `--diagnose RUN_ID` - the newest failure bundle

```console
$ consent-signup --diagnose run-1
bundle  .runs/run-1/diagnostics/verify-20261204T103000Z.zip
folder  .runs/run-1/diagnostics/verify-20261204T103000Z
review every file before sharing: redaction is defence in depth, not a guarantee
```

Prints the newest archive for the run under `--runs-dir` (default `.runs`). It does not capture
anything; the bundle is written when a step fails. A missing bundle is exit code `2` with
`E-DIAGNOSTICS-NOT-FOUND`. See `docs/TROUBLESHOOTING.md`.

## `--map` and `--map-window` - the step map, terminal or window

```console
$ consent-signup --map
$ consent-signup --map-window .runs/stepmap.json
```

Both open the same step map on the same checkpoint, so a run started in one can be finished in
the other. `--map` is a terminal control surface (`takeover`, `handback`, `continue`, `skip`,
`enter`, `save`, `quit`). `--map-window` opens a Tk window with the same rows as buttons, a
transcript, keyboard navigation, and a close button that pauses the run and saves.

The window also has **Minimise** and **Restore**: minimising only iconifies it and the run keeps
going. `StepWindow.attach_live_view(provider)` adds a once-a-second thumbnail with input values
painted out before downscaling; there is no CLI flag for it yet because the browser feed is not
wired. `--unattended` does not exist yet and is deliberately not documented as a working flag.

### Mailbox session picker (`--mail-pick` / `--mail-plan`)

```console
$ consent-signup --mailboxes-file data/mailboxes.txt --mail-pick all --alias-trick dot
```

The operator lists every Gmail inbox they own in `data/mailboxes.txt` (`label=address` or just
`address`). At the start of a session they pick:

* **Which inboxes to use:** `all`, a comma list of indices/labels/addresses, or interactive.
* **Which alias trick:** `dot` (default, looks ordinary), `plus` (explicit tags), or `both`
  (dots then plus).

The plan is saved to `data/mailplan.json` and reused by the runner. Each alias knows its inbox,
and each inbox has its own app password in the keyring (`consent-signup/mailbox:<identity>`).
The old shared `consent-signup/mailbox` entry still works for single-inbox mode.

`--mail-plan` prints the saved plan and its dot-alias capacity. `--mailbox-check` now prefers the
per-inbox keyring entry and falls back to the shared one.

`--map-window` exits `3` with `E-UI-NO-TOOLKIT` where there is no Tk or no display, and the message
points at `--map`. Both exit `2` for a checkpoint that cannot be read. See
[STEPMAP.md](STEPMAP.md#the-same-map-in-a-window).

## `--headless` - accepted, then refused

```console
$ consent-browser drive --headless
E-HEADLESS: this tool never runs headless - the window must stay visible so you can see and stop
what is happening. Start it headed and minimise the window instead.
$ echo $LASTEXITCODE
2
```

The flag exists so the refusal is an answer rather than an argparse typo. `record` refuses it the
same way, and `PlaywrightDriver.launch(headless=True)` refuses it below the CLI. No environment
variable turns it on. `--unattended` and its live view are not built yet; see
[SAFETY.md](SAFETY.md#why-there-is-no-headless-mode) for the pause matrix that will govern them.

## Exit codes

| Code | Name | When |
| --- | --- | --- |
| `0` | success | the command did what was asked |
| `1` | failed | a run reached `failed` |
| `2` | usage | bad arguments, missing file, unreadable JSON |
| `3` | refused | the input is valid but the tool will not proceed — unknown checkpoint schema, unexpected field under `--strict`, a safety policy block |

Code `3` is the interesting one. A wrapper can treat it as "a human must look at this" rather than
retrying, and the message says what to look at.

## What the CLI will never do

- Launch a browser without being asked.
- Start a worker, a process or a profile. `--worker-plan` only prints the arithmetic.
- Print an email address, code, cookie or token. Everything goes through
  `consent_signup.redact`. `--reveal` prints one password only, after a typed confirmation.
- Write outside the paths you name. `--report` and `--accounts` are read-only.

Tests for every code and both output modes live in `tests/test_cli.py`.
