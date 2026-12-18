# Feature guide

What exists in the repository today, how to use it, and what is deliberately not built yet. Every
command below was run against `main` before this page was written; the outputs are real.

The project is pre-alpha. The visible browser driver runs only the email step and does not create
an account end to end. The tested foundation includes state, checkpoints, redaction, events, the
email queue, the alias generator, the account record and the password vault. Two separate commands
ship in the same package: `consent-warmup` (a readable warm-up budget) and `xray` (read-only
research on one public account). Neither opens a browser on its own.

## Command line

Install the package in editable mode once:

```console
$ python -m pip install -e ".[dev]"
```

### `--version`

```console
$ consent-signup --version
consent-signup 0.1.0
```

### `--dry-run` — the step map, no browser

Prints the step map and walks a synthetic run through every transition. It never launches a
browser, reads a mailbox or writes a file.

```console
$ consent-signup --dry-run
consent-signup 0.1.0 - dry run, no browser will be launched
step map: email -> captcha -> verify -> birthday -> signup -> profile -> notifications -> review
transitions: idle -> running

  [ ] email          collect an address the user controls
  [ ] captcha        hand the challenge to the operator and wait
  [ ] verify         retrieve the six-digit code and let the operator paste it
  [ ] birthday       enter the reviewed birthday and continue
  [ ] signup         fill name, username and password; choose the privacy toggle
  [ ] profile        optional profile picture; skip or upload
  [ ] notifications  enable notifications or choose not now, as reviewed
  [ ] review         check the home feed for a suspension notice, then summarise

  final state: done
  completed:   email, captcha, verify, birthday, signup, profile, notifications, review
```

Add `--json` for one object: `version`, `steps` (each with `step` and `prompt`), `final_state`,
`completed`.

### `--report CHECKPOINT` — a redacted run summary

```console
$ consent-signup --report .runs/<run_id>/checkpoint.json
run        54d11df3ddc04a6d86addfa0b139d3be
state      running
step       captcha
completed  email
history    1 transition(s)
  2026-12-03T23:53:23+00:00  idle -> running
```

- `--json` emits the same data as one object.
- `--strict` refuses a checkpoint with an unknown field. Without it, extra fields are ignored so an
  older binary can read a newer file.
- A `<checkpoint>.captcha.json` sibling adds the paused CAPTCHA source, reason and timeout flag;
  `<checkpoint>.onboarding.json` adds the onboarding decisions. Invalid sidecars are refused.
- Redaction runs on read as well as write, so a hand-edited checkpoint cannot put a credential in
  your terminal.

### `--mail-pick` / `--mail-plan` — multi-inbox session picker

```console
$ consent-signup --mailboxes-file data/mailboxes.txt --mail-pick all --alias-trick dot
session mail plan: 4 inbox(es), trick dot
  1. erickeatontk@gmail.com  erickeatontk@gmail.com  (2047 dot aliases)
  2. winfreyroy30@gmail.com  winfreyroy30@gmail.com  (2047 dot aliases)
  3. breninsteve@gmail.com  breninsteve@gmail.com  (1023 dot aliases)
  4. russellwilsonson124@gmail.com  russellwilsonson124@gmail.com  (0 dot aliases)
saved data/mailplan.json
```

The operator lists every Gmail inbox they own in `data/mailboxes.txt` (`label=address` or just
`address`). At session start they pick which inboxes to use (`all`, `1,3`, labels, addresses, or
interactive) and which alias trick:

| Trick | When to use |
| --- | --- |
| `dot` (default) | Gmail ignores dots; a dotted address looks ordinary and needs no tag to remember. |
| `plus` | Explicit tags like `+shop`; useful when dots run out or the operator wants visible tags. |
| `both` | Dots first, then plus tags; the historical behaviour. |

The plan is saved to `data/mailplan.json` and reused for the session. Several selected inboxes share
the work round-robin. Each alias knows its inbox, so the code reader connects to the mailbox that
actually received the message. Each inbox has its own app password in the keyring
(`consent-signup/mailbox:<identity>`); the old shared `consent-signup/mailbox` entry is the
single-inbox fallback.

### `--vault EMAILS` — the email queue, masked

```console
$ consent-signup --vault data/emails.txt
vault      data/emails.txt
available  2
reserved   0
used       0
failed     0
  available d*********@gmail.com
  available d*********@gmail.com
```

Keeps the first character and the domain so a row is recognisable, destroys the rest so a screenshot
cannot be replayed. `--json` emits the same rows. The source file and the state sidecar are only
read.

### `--usernames PATH` — the username queue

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

Shows the cursor and one row per candidate. `--json` emits the same data. Source and state are only
read; a missing file is exit code `2`.

### `--accounts [PATH]` — the account record, masked

```console
$ consent-signup --accounts
accounts   data/accounts.jsonl
count      1
  3f2b1a2c  x        devine_x             d*********@gmail.com           confirmed  health - stage 0
```

Folds `data/accounts.jsonl` (or `PATH`) and masks each address to its first character and domain.
`--json` emits the same rows. A missing file is an empty record, not an error. No password or TOTP
secret is ever printed.

### `--export PATH` — CSV without secrets

```console
$ consent-signup --accounts --export accounts.csv
exported 1 account(s) to accounts.csv
```

Safe by default. `--with-secrets` adds a password column, requires a working keyring, and refuses to
write inside the repository with `E-ACCOUNT-EXPORT-INSIDE-REPO`.

### `--reveal ACCOUNT_ID` — one password, after confirmation

Typing the account's username prints exactly one password. A mismatch is exit code `3`, an unknown
id is exit code `2`, and nothing is written to a file. A missing keyring is `E-VAULT-NO-KEYRING`.

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | success |
| `1` | the run reported a failure |
| `2` | bad usage, missing file, unreadable JSON |
| `3` | refused: valid input the tool will not proceed with |

## Run state machine

`consent_signup.state.Run` is the engine behind the CLI and, later, the map.

- States: `idle`, `running`, `paused`, `takeover`, `failed`, `done`.
- Transitions are guarded. `running -> done` skips steps and raises; `paused -> running` requires a
  reason. Illegal moves raise `TransitionError`, they do not silently clamp.
- `run.advance()` completes the current step and moves on; advancing past the last step ends the
  run. `run.skip()` moves on without marking the step done; `run.enter(step)` starts at an
  arbitrary step from `idle` or `paused` and records the entry in the history.
- `run.save(path)` writes atomically: temp file, `fsync`, `os.replace`, owner-only. A failed write
  leaves the previous checkpoint intact.
- `Run.from_checkpoint(data, strict=True)` refuses an unknown schema instead of migrating it.

```python
from consent_signup.state import Run, RunState

run = Run()
run.start()  # idle -> running, step = email
run.advance()  # step = captcha
run.transition(RunState.PAUSED)
path = run.save(".runs/demo/checkpoint.json")
```

## Terminal step map: `--map`

The operator's control surface, working today without a browser. It renders every step from
`STEPS`, shows one row per step and accepts one command per line.

```console
$ consent-signup --map .runs/stepmap.json
consent-signup step map  run cf30  state idle
   #  step           status   note
   1  email          pending
   2  captcha        pending
   3  verify         pending
...
commands: start, done, takeover, handback, continue, resume, skip, enter <step>, stuck [code|reason], captcha [frame|container|page|timeout], solved, onboard [step [state]], unknown <prompt>, remember <state>, save, map, quit
started at email
email done; next captcha
take over captcha; the run will not move until you continue
continued past captcha; next verify
```

| Command | Effect |
| --- | --- |
| `start` | `idle -> running` at the first step |
| `done` | complete the active step and move on |
| `takeover` | hand the active row to the operator; the run stops moving |
| `handback` | return to `running` at the **same** step |
| `continue` | after a take-over, mark the row done and resume at the **next** step |
| `resume` | leave `paused` at the same step |
| `skip` | move on without marking the step done; the row shows `skipped` |
| `enter <step>` | begin at any step; earlier rows show `skipped` and the entry is in the history |
| `stuck [code|reason]` | mark the row `stuck`, record the reason and hand it to the operator |
| `captcha [frame|container|page|timeout]` | pause at `captcha` and save the detector's fixed reason; default `page` |
| `solved` | the persistent **I've solved it — continue** control: complete `captcha` and resume at `verify` |
| `save [path]` / `map` / `quit` | checkpoint now / reprint the table / pause and save |

Rows are derived from `Run` (done, active, waiting, skipped, stuck), never kept in a second copy.
A CAPTCHA pause saves `<checkpoint>.captcha.json` before the checkpoint; `solved` saves the resumed
checkpoint and removes that sidecar. Plain `resume` and `enter <step>` cannot bypass a detected
challenge. A timeout always asks for visual confirmation. `quit` and end-of-input pause a live run and write the
checkpoint, so closing the terminal never kills a run silently. See `docs/STEPMAP.md`.

## Step-map window: `--map-window`

The same map in a small Tk window, for an operator who would rather click than type.

```console
$ consent-signup --map-window
```

- **Every step from `STEPS`**, never a hardcoded list, with the buttons the selected row offers and a
  transcript underneath. Only the selected row is actionable, and the selection follows the run, so
  after `continue` the next row's buttons are already on screen.
- **Buttons match the state**: active offers **Take over** and **Skip**; after a take-over, **Hand
  back** and **Continue**; paused, **Resume**; a CAPTCHA pause, **I've solved it — continue**;
  pending, **Go to step**. Global buttons: **Start**, **Save checkpoint**, **Close and pause**.
- **Keyboard alone works**: arrows, Tab and Shift-Tab to move, Home/End to jump, Enter for the row's
  first button, `t`/`h`/`c`/`s` for the terminal words, Escape to close.
- **Closing pauses and saves** through the same `finish()` as `quit`. It never kills a run silently.
- **No display is a typed refusal**, exit `3` with `E-UI-NO-TOOLKIT` and a pointer to `--map`.
  Tkinter is imported only inside `open_window`, so the package still imports in the dev container.

The window is two thin shells: `stepwindow` draws, `stepview` decides, `StepMap` rules. Nothing about
take-over or resume is implemented twice. 42 tests cover it, including real Tk widgets built
withdrawn (so nothing flashes on screen) that are clicked and closed. A transcript of a real driven
window is in `docs/tour/window-transcript.txt`.

**Not built:** screen recording, and wiring the window to the live browser driver — today it moves
the run state, not a page.

### Live view and minimise/restore (#43)

- **Minimise** iconifies the window and the run keeps going; **Restore** brings the same window
  back, with no new browser and no new run. Minimised is not hidden: the taskbar entry stays.
- **The live view** shows one redacted thumbnail a second. `attach_live_view(provider)` takes a
  callable from the browser layer returning a `Frame` (PNG bytes plus the input rectangles). The
  rectangles are painted solid **before** downscaling, because a blurred secret is still readable
  and resampling first would smear one into neighbouring pixels. Only then does the window hold an
  image, so it never holds an unredacted picture of a password or a code.
- `LiveView` polls on the shared `Clock`, so the one-second cadence is proven with a fake clock and
  no sleeping. A provider that raises shows "live view unavailable" and does not stop the run; a
  provider returning `None` simply keeps the previous picture. Closing the window stops the feed.
- Missing Pillow is `E-LIVEVIEW-NO-IMAGING`; an undecodable frame is `E-LIVEVIEW-FRAME`. Neither
  falls back to an unredacted picture.
- 14 component tests plus 3 window tests, including one that reads the pixels of the image the
  window is holding and asserts the input rectangle is painted out.

**Still not built:** the `--unattended` flag and the browser feed that supplies frames. The pause
matrix, the live view and minimise/restore are ready for it.

## Credential store

Secrets live in the OS keyring, and an account record keeps only a reference
(`consent-signup/accounts/<id>/password`). The backend is named and checked before it is used, so a
`keyrings.alt` plaintext fallback is refused with `E-VAULT-PLAINTEXT` instead of silently writing a
password to a file. No keyring means no run: `E-VAULT-NO-KEYRING`. There is no second copy on disk
and no field in a checkpoint that can hold a secret. See `docs/VAULT.md` and ADR-0006.

## Consent gate

One operator action authorises one move on one step of one run. The action is a random token issued
when the prompt appears, bound to the run, the step and the kind (`continue`, `takeover`, `submit`,
`skip`), valid for 120 seconds and spent on first use. A second use, a stale action, an action from
another step or run, and an action given before the window lost focus are each refused with their
own code. `consent-signup` does not expose it as a flag: it is the primitive the window and the map
call, tested today, so the visible surface plugs into a settled contract.

| Code | What the operator sees |
| --- | --- |
| `E-CONSENT-REQUIRED` | No confirmation was given for this step. |
| `E-CONSENT-STALE` | The confirmation you were asked for has timed out. |
| `E-CONSENT-UNKNOWN` | That confirmation was not issued by this run. |
| `E-CONSENT-MISMATCH` | That confirmation belongs to another step or another run. |
| `E-CONSENT-REPLAYED` | That confirmation has already been used. |
| `E-CONSENT-DECLINED` | You declined this step. |
| `E-CONSENT-UNFOCUSED` | The window did not have focus, so the confirmation was ignored. |

A decline and an expiry are stored as different rows, so a report can tell "the operator said no"
from "the operator was not there". See `docs/CONSENT.md`.

## Failure taxonomy

Every failure has one stable code, one sentence written for a non-technical reader, exactly one run
state, an explicit retry rule and a redacted log line. `docs/FAILURES.md` is generated from
`src/consent_signup/failures.py`, so the document and the strings the code uses cannot drift.

| Code | What the operator sees | Run state | Retry |
| --- | --- | --- | --- |
| `E-CONSENT-STALE` | The confirmation you were asked for has timed out. | `paused` | after confirming again |
| `E-CHALLENGE-PRESENT` | The site is asking for a human check. | `paused` | never automatically |
| `E-SELECTOR-MOVED` | A field the tool expected is not on the page. | `takeover` | never automatically |
| `E-MAILBOX-AUTH` | The mailbox refused the sign-in. | `paused` | after the mailbox is fixed |
| `E-OTP-EXPIRED` | The code arrived after its window closed. | `paused` | after a new code |
| `E-OTP-INVALID` | The site rejected the code. | `paused` | after the newest message |
| `E-SESSION-LOST` | The browser or the page is gone. | `paused` | once |
| `E-VAULT-LOCKED` | The credential store is locked or unavailable. | `paused` | after it is unlocked |

A message never contains an address, a code, a password or a token; `validate()` and the test suite
enforce it. `consent-signup --failures` prints the table, and the step map accepts a code directly:
`stuck E-CHALLENGE-PRESENT`. Regenerate the page with `python tools/failures.py render`. See
`docs/FAILURES.md`.

## Bounded waits

`consent_signup.wait.wait_until(predicate, timeout=..., reason=..., poll=..., clock=...,
on_timeout=..., code=...)` checks immediately, then polls until the predicate returns something
truthy or raises `WaitTimeout` carrying the taxonomy code, the reason and the recovery sentence. The
deadline is on the monotonic clock, so a wall-clock change cannot move it. There is no default of
"forever": a missing timeout, a missing reason or a non-positive poll is a `ValueError`. A test
walks `src/` and fails on a bare `sleep(` outside `consent_signup.clock`, and a planted sleep proves
the scan works. The timeouts in use today are listed under **Timeouts** in `docs/FAILURES.md`.

## Redaction

Every log sink is filtered, and the filter is tested against the shapes that matter: email
addresses, 6–8 digit codes, `Authorization` headers, `auth_token`/`ct0`/`kdT` cookies, and API keys
by prefix.

```python
from consent_signup.redact import redact

redact("code 483920 for devine+x01@gmail.com")
# 'code [redacted] for [redacted]'
```

`RedactingFilter` attaches to a logger and rewrites the record before any handler sees it.
`Sensitive` wraps a value so `str()` and `repr()` never reveal it.

## Event log

`consent_signup.events.EventLog` appends one JSON object per line to `events.jsonl`, redacted on
write, with a stable set of fields (time, level, event, step, data). `Sensitive` values are masked
before serialisation.

## One-time codes

`consent_signup.otp` treats a code as a value with a receipt time, a lifetime, a source and one
use, not a string. `Code.consume()` returns the digits once and refuses a second read with
`E-OTP-CONSUMED`; an expired code raises `E-OTP-EXPIRED`, which is deliberately different from the
site rejecting a fresh one (`E-OTP-INVALID`). `wait_for_code` bounds the search three ways at once
(interval, total timeout, attempt count), checks immediately before sleeping, ignores codes older
than the step, and names the bound it hit. `extract_code` prefers the number closest to a hint word
and never mistakes a bare year for a code. Tests use `FakeClock`, so no test sleeps. See
`docs/OTP.md`.

## Mailbox reader (IMAP)

`consent_signup.mailbox` reads a code over IMAP instead of scraping a webmail tab.
`ImapMailbox.connect()` logs in with an app password fetched from the keyring at login time and
selects the folder read-only; `codes_since(since, sender=...)` searches by date and sender, inspects
at most 25 of the newest matches, and turns each message into a `Code`; `recipient=` matches the
exact plus-alias or dot-streak spelling from the `To:` header, so two aliases in one inbox never
share a code; `wait_for_code()` is the bounded poll from `docs/OTP.md`. The log records one line per scan with counts only - never a
subject, a body or an address. `E-MAILBOX-AUTH` says "use an app password"; `E-MAILBOX-DOWN` covers
an unreachable host. `consent-signup --mailbox-check HOST --mailbox-user ADDRESS` proves the app
password, the host and the read-only selection in one step, printing counts only, and exits `3` with
`E-MAILBOX-AUTH` or `E-MAILBOX-DOWN` instead of retrying. Tests inject a fake IMAP client, so no
test opens a socket. See `docs/MAILBOX.md`.

## Email vault

Two files:

| File | Owner | Purpose |
| --- | --- | --- |
| `data/emails.txt` | you | addresses in order, `#` comments, never rewritten by the tool |
| `data/emails.state.json` | the tool | `available`, `reserved`, `used`, `failed`, with timestamps |

Behaviour that matters:

- **Reservation expires** after 10 minutes, so a crashed run does not burn an address.
- **A lock file** guards reserve-and-write. A second process gets `VaultBusy` instead of racing.
- **Used and live-reserved addresses are refused** with `AddressUnavailable`.
- **UTF-8 BOM is handled**, because Notepad writes one and a BOM would otherwise change the address.
- **The queue key is the spelling.** `devine+x01@` and `devine+x02@` are the same inbox and different
  addresses; collapsing them would allow one account per Gmail.

```python
from consent_signup.vault import EmailVault

vault = EmailVault("data/emails.txt")
address = vault.next_address()  # None when the list is empty
vault.reserve(address, account="x01")  # 10-minute reservation, saved atomically
vault.mark_used(address, account="x01")
```

## Gmail alias generator

- `GmailAddress.parse()` accepts `gmail.com` and `googlemail.com`, lowercases, and rejects anything
  else with `AddressError`.
- `.identity` is what Gmail delivers to: dots removed, plus tag dropped.
- `.bare` is the undecorated local part.
- `dot_variants("abc")` returns every dotted spelling.
- `AliasGenerator` is seeded, never repeats a spelling, excludes addresses you already know, and is
  bounded by `max_aliases`.

```python
from consent_signup.aliases import AliasGenerator
from consent_signup.vault import EmailVault

vault = EmailVault("data/emails.txt")
alias = AliasGenerator("devine@gmail.com", exclude=vault.known).next_alias()
vault.add_generated(alias)  # recorded with source="generated"
```

`EmailVault.next_address_or_generate()` does the queue-then-generate hand-off in one call and raises
`VaultExhausted` with the number of candidates tried.

## Username vault and generator

`data/usernames.txt` is the operator's list, read only; `data/usernames.state.json` records the
status and the **cursor by name**, so editing the file cannot shift a status onto the wrong entry.

- Statuses: `available`, `taken`, `used`, `failed`, `invalid`; settled names are never proposed again.
- Validation: 1–15 characters, letters/digits/underscore, no leading or trailing underscore, not
  purely numeric, first character a letter.
- `UsernameGenerator` tries the base alone, then short tokens, then longer ones, bounded by
  `max_attempts` (default 25) with `E-VAULT-USERNAME-EXHAUSTED`.
- Seeded RNG makes the sequence reproducible; generated names are recorded with `source: generated`.
- `--usernames PATH` prints the cursor and one row per candidate; `--json` emits the same data.

See `docs/VAULTS.md`.

## Account record

`consent_signup.accounts.AccountStore` writes `data/accounts.jsonl`: append-only, owner-only, one
JSON object per line. A `create` is written **after** the account is confirmed, never when the form
submits. An `update` records a later status, health result or warm-up stage; reading folds the
records and keeps the latest state per `account_id`.

- The file stores a `password_ref`, never a password or TOTP secret.
- Duplicate `platform` + `username` and duplicate `alias_used` are refused with
  `E-ACCOUNT-DUPLICATE`.
- A partial final line is skipped with a warning; earlier rows survive. A corrupt middle line is a
  hard error.
- `--accounts` prints a masked table; `--export` writes CSV without secrets; `--with-secrets` refuses
  inside the repository.

See `docs/ACCOUNTS.md`.

## Password vault

`consent_signup.passwords` assigns passwords from a supplied pool, generated locally, or both.

- **Modes:** `generated`, `pool`, `pool-then-generate`.
- **Rounds:** every pool entry is used once before any entry is repeated. Ten entries across fifty
  accounts means each entry exactly five times.
- **Reuse on by default:** `allow_reuse` defaults to `true`; the first reuse warns once per run that
  shared passwords link accounts. Set it to `false` for single use.
- **Exhaustion:** `on_empty` is `generate` or `stop` (`E-PASSWORD-POOL-EMPTY`).
- **Storage:** the OS keyring key is `consent-signup/accounts/<account_id>/password`; the state file
  holds only indices and counts. No keyring backend refuses to start with `E-VAULT-NO-KEYRING`.
- **Generated policy:** at least 16 characters with letters, digits and symbols, excluding ambiguous
  look-alikes, quotes and whitespace.

See `docs/VAULTS.md`.

## Profiles

`consent_signup.profiles` builds display name, birthdate, bio and avatar from local files under
`data/`, never from a real person, a search engine or an image API.

- **Deterministic:** the same `account_id` regenerates the same profile and returns its seed.
- **Sources:** `data/names.txt`, `data/bios.txt`, `data/hobbies.txt`, `data/avatars/`; missing files
  fall back to small built-in lists.
- **Age:** between `age_min` and `age_max` (default 21–35), never in the future.
- **Bio:** capped by `bio_max` (default 160); links stripped unless `bio_links` is true.
- **Avatar:** local PNG/JPEG/WebP/GIF, not SVG, at most 5 MB, decodable, at least 200×200. Pillow is
  the optional `[profiles]` extra; without it avatar work refuses with `E-PROFILE-NO-PILLOW`.
- **Skip or regenerate:** any field can be left at the platform default or rebuilt alone.
- **Preview:** `consent-signup --profile-preview <seed> [--data-dir data] [--json]` writes nothing.

See `docs/PROFILES.md`.

## TOTP enrolment (optional 2FA)

`consent_signup.totp` handles the secret for optional 2FA; `twofa.mode` is `off` by default.

- `ask` pauses with a take-over and allows a skip; `on` enrols after a confirmation; `off` never
  begins. A forced 2FA step turns `off` into `ask` for that step only.
- The secret is generated locally, shown once as an `otpauth://` URI, and verified with one code
  before it is saved. The URI is not written to disk; the QR is rendered in memory with the optional
  `[totp]` extra (`E-TOTP-NO-QR` without it).
- Three wrong codes raise `E-TOTP-PAUSED`; there is no retry loop.
- The secret and recovery codes go to the OS keyring at
  `consent-signup/accounts/<id>/totp` and `.../recovery`. The account record keeps only `totp_ref`
  and `twofa`.
- No keyring is `E-TOTP-NO-KEYRING`; there is no plaintext fallback.

See `docs/VAULTS.md`.

## Failure diagnostics bundle

`consent_signup.diagnostics` writes five files into
`.runs/<run_id>/diagnostics/<step>-<timestamp>/` and zips them:

- `screen.png` - the viewport, downscaled to at most 1600 px wide when Pillow is available;
- `dom.html` - every `input`/`textarea` value blanked, the fields kept, text and attributes
  redacted;
- `console.txt` - the last 200 console lines, redacted;
- `meta.json` - URL with the query string stripped, step, state, selector and browser versions,
  viewport, timestamp and the last 20 events;
- `README.txt` - what each file is and a review-before-sharing reminder.

A screenshot failure is recorded (`screen: "raw"` or `"unavailable"`) and never turns a run failure
into a crash. The bundle is refused above 10 MB and is never uploaded. `--diagnose RUN_ID` prints
the newest archive. See `docs/TROUBLESHOOTING.md`.

## Notifications (opt-in)

`consent_signup.notify` sends one Telegram or Discord message per run event; `notify.mode` is `off`
by default.

- `off` never builds a transport, so no socket opens. `telegram` and `discord` read their credential
  from the OS keyring only.
- Four events only: started, failed, waiting, finished. Never one per step.
- The body carries run id, step, status and a count; the username is masked (`d***e`) and the text
  goes through the redacting filter, so no address, OTP or token is sent.
- Three attempts with backoff; a `429` waits its advertised `retry_after`. `send_safe()` never
  raises, so a failed notification cannot change the run result.
- There is no inbound path: the tool never polls the chat for commands.

See `docs/NOTIFICATIONS.md`.

## Proxy pool allocation and egress health

`consent_signup.egress` pins each account to one proxy for the whole account.

- `direct` never opens the proxy file; `proxy` reads `data/proxies.txt`, drops dead entries and
  writes `data/egress.state.json`.
- `share = ceil(accounts / proxies)`; the remainder goes to the first proxies. Ten over ten is one
  each, twenty over ten is two each, three proxies for two accounts leaves one idle.
- The saved mapping is reused on restart, so a restart does not reshuffle.
- A dead proxy is removed before allocation and counted once. A proxy lost mid-account raises
  `E-EGRESS-LOST` and pauses; it is never swapped.
- Labels are `scheme://host:port`; credentials never appear in a label, a report or the state file.
- `consent-signup --egress [path] [--json]` prints `account -> label`.
- `consent-signup --egress-check config.json [--json]` proves the chosen route once and prints
  the mode, endpoint, exit IP and country. Exit `0` proven, `3` refused, `2` config error.

`consent_signup.egress_health` proves the route before the first step. `direct` probes once;
`proxy` probes the proxy and refuses if it reports the same exit IP as the direct route;
`vpn` checks for a local tunnel interface and refuses with `E-NETWORK-NO-TUNNEL` if none is up;
it prints the matched interface and says plainly that it cannot prove the traffic uses it.
The route is fixed for the run (`E-EGRESS-FIXED`), the checkpoint stores the mode, endpoint
label, exit IP and country, and the password comes from the vault at check time. VPN mode only
reads interface names; it never starts, stops or reconfigures a service.

See `docs/EGRESS.md`.

## Redacted run export

`consent_signup.export` writes `export.jsonl` for one run.

- Every event is redacted on the way out with the same rules as the live log.
- The finished lines are **re-scanned** before the file is written; a surviving credential-shaped
  value aborts with `E-EXPORT-RESCAN`, names the line, and leaves no partial export.
- `--since` and `--step` filter the export; `--out` changes the destination.
- `consent-signup export <run_id> [--runs-dir .runs]` prints a reminder to read the file before
  sharing it.

See `docs/CLI.md`.

## Read-only research: `xray`

`xray` records one public account at a time and analyses it locally. It never posts, follows, likes,
messages or downloads media.

```console
$ xray sample --from fixture.json
saved @growthdemo  posts 6  data/research/growthdemo

$ xray report growthdemo
@growthdemo
followers  2400   posts sampled  6
zone       Australia/Sydney  (source: about-panel)
window     2026-11-02T23:40:00Z .. 2026-11-15T10:00:00Z

engagement (per follower)
  median 0.0721  p10 0.0267  p90 0.17  n 5  missing 1
  views median 3.1667  n 4
...
```

- Store: `profile.json`, `posts.jsonl` and one small snapshot per capture under
  `data/research/<handle>/`. No media bytes, avatars, cookies or HTML.
- Every missing count stays `None` and is reported as `missing`, never as zero.
- UTC is the source of truth; the report adds the account's local zone when the About panel actually
  gave a place, and the brief can be read against West Africa Time (UTC+1).
- Formats (text, image, carousel, video, quote, repost), hook buckets and the top decile are
  deterministic rules with the `n` printed next to every number.
- `xray brief HANDLE --out brief.md` writes at most 30 short captions, handles and links replaced,
  plus the computed facts. It never calls a model; `analyse(brief, provider)` takes a function.
- `xray sample HANDLE` (live) refuses until the visible browser layer lands (#6/#14).

See `docs/XRAY.md`.

## Visibility check, not a “shadowban” verdict

Four read-only checks answer `clear`, `restricted` or `unknown` from one logged-out
vantage point. The record stores the checks, the confidence and the timestamp; never a
boolean called "shadowbanned".

| Check | Evidence | `restricted` when | Confidence |
| --- | --- | --- | --- |
| `search-ban` | up to 10 original posts older than 15 minutes, looked up with `from:` | none come back | high |
| `suggestion-ban` | the handle in People search | absent from the top 10 | medium |
| `ghost-ban` | up to 2 replies from 7 days, thread read to the end | a reply is missing | high |
| `deboosting` | the same replies | present chronologically, absent from the default view | high |

- A `restricted` result is measured twice and published only when it reproduces. A clear
  that follows a restriction is re-tested too; if it does not reproduce, the restriction
  stands.
- The score is `round(100 * clear / measured)`. `unknown` is excluded, not averaged in. No
  measured check means a blank score and `not-measurable`.
- Bands: `good` 80+, `ok` 50-79, `poor` below 50. `suspended`, `deleted`, `protected` and
  `logged-out` override the band.
- Sensitive media is its own flag: `search-ban` becomes `unknown`, and the flag is never
  counted as a ban.
- One check per account per 24 hours, plus a deterministic 0-120 minute jitter; a forced
  check ignores the cache once.
- No write action exists: a test reads the source and fails on a write verb or HTTP method.

The live half is the driver (#6); `--health` lands with the run layer. See
`docs/HEALTH.md`.

## Warm-up session plan: targets inside the operator's fence

`warmup.planner` budgets the days; `warmup.session` decides which handle and which post
an action would be, and proves none came from outside the operator's fence. The plan is
one frozen object with no account field: a test asserts no field name contains
"account".

| Piece | Rule |
| --- | --- |
| count | `range` (uniform, tested over 5,000 draws), `choices` (listed values only), `fixed` (exact); a zero count is `skipped` |
| follow sources | `saved_pool`, `signup_suggestions`, `reference_accounts`, `previous_accounts`, `manual`; only enabled ones |
| like surfaces | `home_first`, `home_refresh`, `home_after_follow`, `search_keywords`, `approved_profiles` |
| pick modes | `first_n`, `random_n`, `positions` (1-based, past the end ignored) |
| eligibility | original posts only: no replies, reposts, quotes, ads, own or already-liked posts; sensitive media off by default |
| caps | follows 20/day, likes 50/day; `E-WARMUP-CAP` in the constructor |
| seed | `account_id:day:stage:nonce`, recorded with every target |
| approval | `E-WARMUP-APPROVAL` with no record, or when a changed source or count invalidates the fingerprint |
| health gate | `good`/`ok` start; `poor`/`unknown`/`not-measurable` need an override; dead accounts refuse |
| restart | `Progress` skips spent targets and refuses a repeat |

A private reference following list is `E-WARMUP-REFERENCE-PRIVATE`; the reference account
itself is never followed. A decoy handle in a disabled source can never be picked. A test
reads the module and fails on any post, DM, repost or quote path. See
`docs/WARMUP.md`.

## Warm-up planner: `consent-warmup`

Warm-up is a session policy: one plan, the same counts for every account, different jitter.

```console
$ consent-warmup plan --days 7 --accounts 2 --seed 4
warm-up plan: 7 day(s), 2 account(s), steady
timezone Africa/Lagos  active 09:00-22:00  seed 4
ceilings: 20 follows, 50 likes, 75 actions/day

day  follows  likes  total  browse  slots
  1        4     10     14    21m  09:25, 15:29
  2        7     17     24    36m  09:16, 13:35, 17:40
...
```

- Hard ceilings: 20 follows, 50 likes, 75 actions per day. A plan above one is refused with
  `E-WARMUP-LIMIT` and the limit named, never clipped.
- Day 1 is 20% of the ceiling; 100% arrives by day 7 (`gentle` halves the first three days,
  `assertive` reaches 100% on day 3).
- `days=0` skips warm-up and returns an empty plan. Rest days stay in the calendar with zero actions.
- `--out plan.json` saves it; `consent-warmup show plan.json` reprints it. No browser, no state.
- `consent-warmup run --plan plan.json --account demo --dry-run` prints the next slot and the
  remaining budget without writing state or opening a browser. A live run refuses until the
  browser layer lands; `status` and `resume` manage a pause.

See `docs/WARMUP.md`.

## Fields are found by attribute, not by label

The audited tools match visible Japanese text, hardcode a country name, or click by screen
coordinates; all three break on the first locale change or A/B test. The registry resolves a
field in a fixed order: stable attributes (`autocomplete`, `name`, `type`, `data-testid`,
role), then a landmark (needs geometry, waits for the driver), then a label from a per-locale
table that exists only for `en` and `fr`.

```console
$ consent-browser fields tests/fixtures/signup-fr.json
field          confidence  evidence
email          stable      autocomplete=email
password       stable      autocomplete=new-password
code           stable      name=code
display_name   text        label~"nom d'affichage"
bio            text        label~'a propos de vous'
locale fr, 5 field(s) found
```

An unknown page, two inputs that look like one field, or one input that matches two fields
stops with `E-SELECTOR-MOVED` and exits `3`; `--require email,password` makes a partial result
a refusal. There is no best guess and no blind click. A stable attribute always beats a
misleading label, text matching ignores case and accents, and an untested locale never falls
through to labels. A `landmark` rule cannot be constructed until the driver supplies geometry.
The registry in `browser/selectors.py` is the only place a field attribute or label is written
down; `browser/fields.py` only compares against it.

## Test harness: a page, a driver, a gate

`tests/fakes.py` holds `FakePage` (the page: URL, field present, control state, what a click does)
and `PageDriver` (the same `Driver` interface `PlaywrightDriver` implements). The email step runs
end to end against them with no browser installed and no socket opened. `FakeClock` lives in
`consent_signup.clock`, so a bounded wait is proven against the clock the code reads.

- **The live gate is two variables.** A test marked `live` is skipped unless both
  `CONSENT_LIVE_URL` and `CONSENT_LIVE_ACK=i-am-watching` are set; the second one is typed by a
  human, so a stray export cannot start a browser in CI.
- **Fixtures are trimmed, not captured.** `tests/fixtures/README.md` is the recipe, every fixture
  must be under 200 KB, and a test fails the build if one carries `token`, `csrf`, `set-cookie`,
  `authorization`, `bearer` or `sessionid`.
- **One fixture exists today:** the X entry page's field descriptors (481 bytes, no title, no
  text, no values). The other steps need an operator-authorized live signup (#12, #14).

## Onboarding after verification

Seven sub-steps, each with its own decision, in `consent_signup.onboarding` and
[ONBOARDING.md](ONBOARDING.md):

| Sub-step | Default | Action |
| --- | --- | --- |
| `avatar`, `bio` | `auto` | `fill` from the profile, `skip` when there is none |
| `topics` | `skip` | `skip`; the operator may choose interests |
| `follow` | `skip` | `nothing`; the tool never follows |
| `notifications`, `app-download`, `contact-sync` | `skip` | `decline`; always |

- **`consent-signup --map` → `onboard`** lists them, `onboard defaults` applies the table,
  `onboard avatar done` records a decision, `onboard bio manual` hands one over.
- **An unknown prompt pauses.** `unknown <prompt text>` names a known prompt or pauses with
  `E-ONBOARD-UNKNOWN`; `remember skip` stores a reusable rule for that platform and locale.
  A rule is never `auto`, and a marker that looks like an address or a code is refused.
- **Decisions are saved next to the checkpoint** as `<checkpoint>.onboarding.json`, so a
  resumed run does not re-ask. `--report` prints `onboarding N done, M skipped, K pending`
  and the plan; `--report --json` adds the same object; `--onboarding PATH` overrides the
  sibling location.
- **Not built yet:** clicking the decline control on a real page. The operator presses the
  buttons and the tool keeps the record (#6, #14).

## Browser layer: visible driver and `consent-browser`

One step runs for real. `consent-browser drive` opens a headed window with a persistent profile,
waits for the address field, fills it, and stops before submit unless `--submit` carries a consent
action. The other steps are offline until their selectors are recorded (#14): a page state
named from what the page says, one checklist of selectors, and a scripted walk that proves
take-over and resume.

```console
$ consent-browser steps
step          selectors verified  action
email                 2        2  fill the address field and continue
captcha               2        0  detect, show the blocked-step control, and continue only when clear
...
selectors: 2 of 24 verified
a live drive needs every selector for its step (the email step has both)
```

- `consent-browser classify page.json` names the state of one page signal (`-` reads stdin). A
  challenge, checkpoint or rate limit exits `3` and prints the take-over instruction. A face-liveness
  page ("Confirm you're a human", "Confirm with Face", `#/s/face_liveness`) is a `challenge`; an
  address refusal ("something is not right ... different method to sign up") and a suspended
  account are stop states that also exit `3`.
- `consent-browser captcha observation.json` checks a visible frame, then a visible container, then
  page text, then a timeout. Unknown pages fail safe as `challenge-present` and exit `3`; a
  checkpoint or rate limit exits `3` as `other_block`, not as a CAPTCHA; known clear pages exit
  `0`; bad input exits `2`. `--json` returns the decision. Detection has no key,
  provider client or network call, and nothing inside a challenge is clicked.
- `consent-browser captcha-mode` shows the saved switch and budgets. `--set off|manual|auto` saves
  the new mode (default `manual`, persisted in `data/captcha-settings.json`, atomic, no key inside);
  it stays until changed. `--check` proves the saved mode's prerequisites without starting a solver:
  `auto` without a key at `consent-signup/captcha` exits `3` with `E-CAPTCHA-KEY` and leaves the
  saved mode alone, and a headless start is `E-CAPTCHA-HEADLESS`. `off` and `manual` read no key,
  no extension and open no socket. `--json` returns the same facts, including `provider_wired:
  false`.
- `consent-browser captcha-extension` verifies every file in `extension/captcha/` against
  `PINNED.json` and exits `3` with `E-CAPTCHA-PIN` for a missing, extra, changed or linked file.
  It does not load the extension or open a browser. The manifest must be MV3, match the pinned
  version, declare a pinned service worker and request no permissions or host permissions.
- `consent-browser rehearse docs/tour/page-script.json` walks every step, pauses at a
  challenge, resumes when the next observation shows it cleared, and refuses a second challenge
  at the same step instead of retrying through it.
- `consent-browser fields page.json --require email,password` resolves the fields on a page
  description without reading their labels, and stops with `E-SELECTOR-MOVED` when it cannot.
- `consent-browser drive --fill ADDRESS` opens one headed Chrome window and runs the email step.
  It reads the saved CAPTCHA switch first: `manual`/`off` need no key or extension, and `auto`
  refuses with `E-CAPTCHA-KEY` or `E-CAPTCHA-PIN` before a window, profile or run directory exists.
  It exits `0` only when the field was filled and Continue reached `enabled`; a challenge, an
  unknown page or a control that never enables exits `3` with the operator told to review the page.
  A field wait that expires is a possible challenge requiring visual confirmation, not a clear
  page. `--screenshot` writes a PNG and `--json` prints the same facts as one object. Nothing is
  typed by default and nothing is clicked without `--submit`, which also needs a `Run` and a fresh
  `ConsentGate` action.
- `--egress-config config.json` proves the network route before the run directory is created
  and passes the proxy to Playwright at context level. A dead proxy exits `3` and leaves no
  window, no profile and no run directory.
- `consent-browser record --minutes 10` keeps one headed window open and saves the structural facts
  of every page you reach by hand: one file per settled page with the fields, the controls and the
  CSS candidates in the resolver's order (`data-testid`, `name`, `autocomplete`, then a label). It
  types nothing, clicks nothing, never reads an input's `value`, never stores page text and cuts
  the query string off the URL, so a capture is safe to commit. A page is saved once it has been
  stable for `--settle` reads; `--poll` sets the gap and `--out` the directory. A generated `id` is
  recorded but never proposed. This is what turned "guess the selector" into evidence: on
  2026-12-07 the live flow landed on `https://x.com/i/jf/onboarding/web` with one visible field,
  `input[name="username_or_email"]`, and a password input that stays hidden until the address is
  submitted.
- `consent-browser profiles` keeps one isolated browser profile per account (#34): `reserve` creates
  `.runs/profiles/<account_id>` and registers it in `data/identities.state.json` with the proxy
  label, `list` shows it, `reset`/`--all` deletes the directories and the entries, and `open`
  launches one context visibly for inspection without starting a run. The isolation is a Playwright
  persistent context, not a Chrome profile: separate directories mean separate cookies, localStorage,
  cache and service workers, and there is no picker and no shared lock. A profile is refused with
  `E-PROFILE-DIR` if it sits inside — or would contain — the operator's real Chrome, Edge, Chromium,
  Brave or Firefox data, so nothing under those directories is ever written or deleted. Reusing a
  profile under a different proxy label is refused with `E-PROFILE-ROUTE`, and `--max-profiles`
  (default 50) refuses the next one with `E-PROFILE-LIMIT` instead of filling the disk.

```console
$ consent-browser drive --fill preview@example.invalid --screenshot entry.png
step email  page signup-form
  the account creation form is on screen
  address filled: yes
  control: enabled
  submitted: no
  the address is in the field and the control is enabled; submit withheld
  screenshot: entry.png
```

The driver encodes three live facts: it waits for the field before naming the page (X shows a
spinner for 6-10 s on a cold profile); it treats Continue as enabled only when the visible text
sits inside a `<button>`, because X renders the disabled one as a styled `div`; and two visible
matches raise `E-SELECTOR-MOVED` instead of picking one. After a consented click it waits, bounded,
for the single-page app to leave the state it was in before the click (the 2026-12-18 runs showed
the refusal or code screen about a second later). A refusal or suspension already on the page stops
the step before anything is filled or clicked. A stop state, a take-over state or an unknown page
is never `ready` (exit `3`). Playwright is imported only inside `launch`; bundled Chromium is tried
first and installed Chrome second.

**No headless mode, ever (#43).** `consent-browser drive --headless` and
`consent-browser record --headless` exit `2` with `E-HEADLESS`, and
`PlaywrightDriver.launch(headless=True)` raises the same code before Playwright is imported. The flag
is accepted by the parser only so the answer is "here is why", not "unrecognized arguments". No
environment variable is read. A test greps `src/` for `Xvfb`, `xvfb-run`, `--window-position` and
`window-position=-10000`, so a hidden-window helper cannot be smuggled in.

`consent_signup.unattended.pause_decision` is the rule an unattended run will follow: it returns
every reason to stop, not a boolean — `captcha` when a challenge is present and the saved mode is not
`auto`, `checkpoint` / `rate-limited` for those pages, `unknown-page` for a page no rule can name,
`consent` for a pending consent action, and `decision` for a failure that needs a choice. An ordinary
step continues. A raw observation is detected first, so "I did not look" can never be reported as "no
challenge".

**Not built yet:** `--unattended` itself and the browser frame feed that supplies real frames to
the window's live view (see the window section above for what has landed: the redacted live view
and minimise/restore). They belong to the visible map in #6 and are not documented here as if they
exist.

**CAPTCHA live-verification limit:** fixture tests prove the detector and the semantic DOM adapter,
but no real provider challenge has been available during an authorised run. That live check is
still needed; the provider interface and token channel are separately tracked in #33.

**CAPTCHA solving status (#33):** the saved switch, budgets, pinning and every refusal are offline
and tested. `consent-browser drive` reads the saved switch before opening a window and refuses
`auto` without a key or a pinned extension; `manual` and `off` read neither. The packaged MV3
artifact is a **detection-only observer** with no permissions, provider client, storage or network
call. No `SolverProvider` is implemented and no token is injected, so a run switched to `auto` is
correctly refused at the provider boundary rather than pretending to solve. `--report` prints the
mode and any secret-free attempt records (provider, attempt, duration, outcome and estimated cost),
and an attempt object with a token field is rejected by the checkpoint reader.

- The selector checklist is 24 entries: 2 recorded from X's live entry page on 2026-12-06
  (`email_input`, `email_continue`), 22 still unverified. The 2026-12-17 manual signup recording
  added the real order (verify code, birthday, account form plus privacy toggle, profile picture,
  notifications) and a suspension notice, but recorded pixels only, so its selectors stay unverified. A selector cannot claim verification
  without a value and the date it was seen.
- `consent-browser fields --strict` refuses a label-only resolution; CI gates the live entry
  fixture on it, and a test keeps every CSS selector value inside the registry.

See `docs/BROWSER.md`.

## Session isolation: `consent_signup.session`

Each run gets `.runs/<run_id>/profile`, created empty, used by that run only, and removed on reset
and on exit - on normal exit, on exception and on Ctrl-C, through one context manager. A directory
that already holds a profile is refused with `E-SESSION-EXISTS` instead of reused, because reuse is
how one account's cookies reach the next account's session. The launched process is recorded and
stopped by object, never by name: a test walks `src/` and fails on `taskkill`, `pkill` or `killall`,
and a planted kill proves the scan works. `--keep-profile` keeps the directory for debugging, and the
docs say plainly that it then holds live session cookies.

The process is also **contained**, so it cannot outlive the run. On Windows the browser goes into a
job object with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` and the handle is deliberately never closed:
Windows closes it when the tool ends, including when it is killed in Task Manager, and the job then
kills every process the browser spawned. On Linux the child gets `PR_SET_PDEATHSIG` before `exec`, so
the kernel kills it when its parent dies. Two tests prove it the hard way: a helper process launches a
child through the same `spawn`, the helper is killed outright, and the child must be gone. A plain
`Popen` in the same test survives that kill, which is why the test means something. macOS has no
parent-death primitive, so there the child is only in its own session; a hard kill of the tool can
leave the window running, and `SAFETY.md` says so instead of pretending otherwise.

```console
$ consent-signup --session-check demo
run      .runs/demo
profile  .runs/demo/profile
empty    yes
removed  the profile, and its absence was checked
```

`consent-browser drive` generates `drive-YYYYmmdd-HHMMSS`, opens the window in that run's
profile, and removes it on exit; `--run-id`, `--root` and `--keep-profile` are the overrides.

See `docs/SESSION.md`. `consent-browser drive` opens its window inside this session, so the
profile rule applies to the real browser: a fresh `.runs/<run_id>/profile` per launch, refused
if it already holds one, removed on exit unless `--keep-profile`.

## Parallel workers: two measured bounds

Parallelism is off by default and has no fixed worker cap. The two bounds are the ones
that would actually stop the machine: one worker per live proxy, and free memory minus a
25% reserve against a conservative 1200 MB per worker. Both are measured, and a refusal
names the numbers instead of a policy.

```console
$ consent-signup --worker-plan 4 --proxy-count 10 --available-mb 32768
concurrency  on, 4 worker(s)
proxies      10 live
memory       4 x 1200 MB = 4800 MB; 32768 MB available, 8192 MB reserved
fits         yes, up to 20 worker(s) on this machine
nothing was started
```

`E-CONCURRENCY-PROXIES` carries both counts; `E-CONCURRENCY-MEMORY` carries the estimate,
the free memory, the reserve and the largest count that fits. `--allow-memory-risk`
removes the reserve only after the word `risk` is typed, and still refuses above the
memory that is free. See `docs/CONCURRENCY.md`.

`consent_signup.workers.Pool` is the half that runs the decision: one `Slot` per worker (its own
profile through the identity registry, its own checkpoint, its own proxy label), at most
`plan.workers` jobs at a time, and a summary grouped by worker. `stop_all()` stops intake and lets a
running step finish, so its checkpoint stays loadable; one worker failing leaves the others running;
`with pool.solve():` is a global CAPTCHA gate (`peak` is 1 by construction); and
`pool.reserve_address(vault)` / `pool.next_username(vault)` hold one pool-wide lock, so two workers
never take the same address or name. `E-WORKER-FAILED` names a worker that raised without a code of
its own, and `E-WORKER-EXHAUSTED` names a vault that ran dry. What is still missing is the worker
that drives the browser through every step (#6, #14); the pool and its guarantees are built and
tested.

## A registered address costs one address, not one run

The audited tools submit an address, hit "already in use", and either abort the run or
retry the same address forever. With an alias queue that collision should cost one entry.
The signup form is the only oracle: there is no password-reset probe and no
account-existence check, because that is enumeration.

| Outcome | What happens |
| --- | --- |
| `email-in-use` | mark `failed`, reason `registered`; reserve and submit the next address in the same step |
| three collisions (default) | pause with `E-EMAIL-IN-USE` and a masked list of what was tried |
| no usable address | pause with `E-VAULT-EXHAUSTED` |
| address on a confirmed account | mark `used`, never submit it again |

The page state is named by the classifier (`email-in-use`), so the step compares an enum
instead of matching strings. The bound is `EmailStep(vault, max_attempts=3)` today and
becomes `email.max_address_attempts` with the run config layer. The live form is the
driver's half (#6, #14); the rotation, the vault marking and the bound are tested with a
fake form. See `docs/VAULTS.md`.

## Run it in a container, or with nothing installed

`.devcontainer/` is a real environment, not a suggestion: `python:3.12-slim` pinned by digest,
the package installed editable with the dev and browser extras, `git`, a C toolchain, `tzdata`, and
Playwright's Chromium plus its system libraries baked into the image layer.

- **Codespaces:** repository -> **Code** -> **Codespaces** -> **Create codespace on main**. The
  image builds once; `pytest -q` and `--dry-run` work immediately afterwards.
- **Docker:** `docker build -f .devcontainer/Dockerfile -t consent-signup:dev .` then
  `docker run --rm consent-signup:dev`. The default command is `pytest -q`.
- **VS Code:** Dev Containers extension -> **Reopen in Container**.

A `devcontainer` CI job builds that image and runs the suite and the dry run **inside** it on every
pull request, so the documented path cannot drift from the real one. `.dockerignore` keeps `.git`,
`.runs`, `data` and the caches out of the build context, so a contributor's live run directory never
becomes part of an image.

## Repository plumbing

- **Tests:** 1109 collected, 1103 pass, 4 skips, 2 live tests **deselected**. The skips are three
  POSIX permission-bit checks on Windows and one link check this Windows account does not permit.
  The two live tests (a real page, and two contexts not sharing cookies) are deselected by
  `addopts = -m "not live"` and run only under `pytest -m live` with `CONSENT_LIVE_URL` plus
  `CONSENT_LIVE_ACK=i-am-watching`; `tests/test_live_gate.py` proves the selection in a subprocess.
  No other test touches a live page, a real mailbox or a network service.
- **Lint:** `ruff check`, `ruff format --check`, `mypy --strict` on 61 source modules.
- **CI:** lint and tests on Python 3.10, 3.11 and 3.12, plus gitleaks on every push and pull request.
- **Pre-commit:** ruff, ruff-format, secret scanning, `detect-private-key`.
- **Issue backlog:** 49 issues generated from `issues/backlog.json` with
  `python tools/backlog.py render`; publishing is idempotent by title.

```console
$ pytest -q
1137 passed, 4 skipped, 2 deselected

$ ruff check .
All checks passed!
```

## Not built yet

Nothing in the list below is finished end to end. Each points at the issue that specifies it, so this
page never claims more than the repository can do. Where an offline half is running, the row says
so.

| Area | Issue |
| --- | --- |
| The later browser steps, and wiring the map window to the live driver (the email step, take-over, the terminal map and the Tk window work) | #6, #14 |
| Live egress check on a real run (the three modes, refusals and fixity work) | #25 with #6 |
| Real provider-challenge detection check, a solver provider and token injection (the fail-safe detector, saved switch, budgets, pinning, refusals and terminal control work) | #33; live verification follows #5 |
| Onboarding decline clicks on a real page (the seven decisions, rules, skip and report work offline) | #40 with #6, #14 |
| Unattended mode: the `--unattended` flag and the browser frame feed (the headless refusal, pause matrix, live view with blanked inputs, and minimise/restore all work) | #43 with #6 |
| The worker that drives the browser through every step (the plan, both bounds, the pool, per-worker profiles, `Stop all`, shared-vault safety and one solve at a time all work) | #44 with #6, #14 |
| Live visibility probe and `--health` (the checks, confirmation, score and cache work) | #47 |
| `--no-warmup`, `--warmup` and the live follow/like clicks (the session plan, fence, caps, approval, progress and `--off`/`--show-config`/`--dry-run` CLI work) | #48 with #6 |
| Live `xray sample HANDLE` (fixture import works) | #6, #14 |
| Live warm-up run (state, budget, target resolution and dry-run work) | #6, #14, #48 |

The browser layer's first step *is* running: `consent-browser drive` fills the address and stops
before submit, and `consent-browser steps`, `classify` and `rehearse` work offline. `consent-signup
--map` is a working terminal control surface with take-over, skip and resume. The other steps
wait on #14. See `docs/BROWSER.md` and `docs/STEPMAP.md`.

## Where to look next

- `SPEC.md` — the step map, consent gates, CAPTCHA policy, checkpoints.
- `docs/SAFETY.md` — the hard limits and what is permanently out of scope.
- `docs/THREAT-MODEL.md` — six assets, five adversaries, and every gap with an issue.
- `docs/COMPLIANCE.md` — what each platform's page says, the stop list and the reviewer checklist.
- `docs/VAULTS.md` — the email queue, the password pool and both alias levers.
- `docs/VAULT.md` — the credential store: the OS keyring, the plaintext trap and revocation.
- `docs/ACCOUNTS.md` - the account record, its schema and the export flags.
- `docs/XRAY.md` - the read-only research boundary, the store and a real report.
- `docs/WARMUP.md` - the warm-up ceilings, curves and a real plan.
- `docs/HEALTH.md` - the visibility checks, the confirmation rule, the score and what
  cannot be detected.
- `docs/BROWSER.md` - page states, the selector checklist and the rehearsal.
- `docs/CONSENT.md` - what counts as an operator action, and what never does.
- `docs/STEPMAP.md` - the terminal control surface, take-over and resume.
- `docs/FAILURES.md` - one code, one plain sentence, one run state.
- `docs/OTP.md` - lifetimes, the four failure codes and the three bounds.
- `docs/MAILBOX.md` - the IMAP reader, the app-password steps and the log rule.
- `docs/SESSION.md` - one run, one profile, one process, and the rule behind it.
- `docs/CONCURRENCY.md` - the worker switch, the egress bound, the memory guard and
  the typed risk confirmation.
- `docs/CLI.md` - the exit-code contract.
- `docs/tour/onboarding.md` — a five-minute CLI walkthrough.
