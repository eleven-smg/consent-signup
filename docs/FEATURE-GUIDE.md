# Feature guide

What exists in the repository today, how to use it, and what is deliberately not built yet. Every
command below was run against `main` before this page was written; the outputs are real.

The project is pre-alpha. There is no browser automation yet, so nothing here creates an account.
What exists is the part that must be right before any page is touched: state, checkpoints, redaction,
events, the email queue and the alias generator.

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

Prints the six-step map and walks a synthetic run through every transition. It never launches a
browser, reads a mailbox or writes a file.

```console
$ consent-signup --dry-run
consent-signup 0.1.0 - dry run, no browser will be launched
step map: email -> captcha -> signup -> verify -> profile -> review
transitions: idle -> running

  [ ] email    collect an address the user controls
  [ ] captcha  hand the challenge to the operator and wait
  [ ] signup   fill the reviewed fields, submit on request
  [ ] verify   retrieve the code and let the operator paste it
  [ ] profile  optional photo, display name and bio
  [ ] review   summarise what was created

  final state: done
  completed:   email, captcha, signup, verify, profile, review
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
- Redaction runs on read as well as write, so a hand-edited checkpoint cannot put a credential in
  your terminal.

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
- `run.advance()` moves to the next step; `run.complete()` when the last one is done.
- `run.save(path)` writes atomically: temp file, `fsync`, `os.replace`, owner-only. A failed write
  leaves the previous checkpoint intact.
- `Run.from_checkpoint(data, strict=True)` refuses an unknown schema instead of migrating it.

```python
from consent_signup.state import Run

run = Run()
run.start()  # idle -> running, step = email
run.advance()  # step = captcha
run.pause("needs the operator")
path = run.save(".runs/demo/checkpoint.json")
```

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

## Repository plumbing

- **Tests:** 98 collected, 97 pass, 1 POSIX-only skip (`chmod` test on Windows). No test touches a
  live page, a real mailbox or a network service.
- **Lint:** `ruff check`, `ruff format --check`, `mypy --strict` on 8 source modules.
- **CI:** lint and tests on Python 3.10, 3.11 and 3.12, plus gitleaks on every push and pull request.
- **Pre-commit:** ruff, ruff-format, secret scanning, `detect-private-key`.
- **Issue backlog:** 44 issues generated from `issues/backlog.json` with
  `python tools/backlog.py render`; publishing is idempotent by title.

```console
$ pytest -q
97 passed, 1 skipped

$ ruff check .
All checks passed!
```

## Not built yet

Nothing in the list below exists as running code. Each points at the issue that specifies it, so this
page never claims more than the repository can do.

| Area | Issue |
| --- | --- |
| Browser automation, step map UI, take-over | #6, #8, #14, #15, #16 |
| Live signup and OTP retrieval | #17, #18, #27 |
| Proxy or VPN egress and pool allocation | #25, #32 |
| CAPTCHA detection and the solving extension | #5, #33 |
| One browser profile per account | #34 |
| Account record, password vault, profile fields | #37, #38, #39 |
| Onboarding, optional TOTP, email-in-use rotation | #40, #41, #42 |
| Unattended mode, workers, diagnostics, notifications | #43, #44, #45, #46 |
| Account visibility check and warm-up | #47, #48 |

## Where to look next

- `SPEC.md` — the step map, consent gates, CAPTCHA policy, checkpoints.
- `docs/SAFETY.md` — the hard limits and what is permanently out of scope.
- `docs/VAULTS.md` — the email queue and both alias levers.
- `docs/CLI.md` — the exit-code contract.
- `docs/tour/onboarding.md` — a five-minute CLI walkthrough.
