# Troubleshooting

Every row below says whether it was run on the author's machine or is **pending**, with the issue
that will make it runnable. Nothing here is written from memory: the verified rows paste the output
they actually produced. If a row says pending, the feature it debugs does not exist yet, and the
command is the check to run once it does.

The one rule: do not "reinstall everything". Change one thing, run the check, and read the code the
tool prints. Exit code `3` means the tool refused on purpose; it is not a crash.

## Matrix

| Symptom | Likely cause | Command | Expected | Status |
| --- | --- | --- | --- | --- |
| `E-VAULT-NO-KEYRING` | `keyring` extra not installed, or no OS backend | `python -c "from consent_signup.passwords import KeyringStore; KeyringStore()"` | the typed error, not a traceback in a report | verified |
| `refusing this checkpoint: unexpected checkpoint field(s)` | checkpoint from a newer version, or a hand-edited field | `consent-signup --report <file> --strict` | exit `3`, field named | verified |
| `E-ACCOUNT-EXPORT-INSIDE-REPO` | exporting secrets inside the checkout | `consent-signup --accounts --export accounts.csv --with-secrets` | exit `3`, path refused | verified |
| `E-EXPORT-RESCAN` | an event line still looked like a secret after redaction | `consent-signup export <run_id>` | exit `3`, line number, no file written | verified |
| `E-EGRESS-STATE` | no plan yet, or a hand-edited state file | `consent-signup --egress` | exit `2`, path named | verified |
| `E-PROFILE-NO-PILLOW` | avatar work without the `[profiles]` extra | `consent-signup --profile-preview <seed>` with `data/avatars/` | exit `3`, install hint | verified |
| `E-WARMUP-PLAN-CHANGED` | the plan was edited after the account started | `consent-warmup run --plan <file> --account <id> --dry-run` | exit `3`, state file named | verified |
| `E-WARMUP-STATE` | corrupt or hand-edited warm-up state | `consent-warmup status --plan <file> --account <id>` | exit `3`, never a fresh start | verified |
| `E-WARMUP-BUDGET` | state or adapter claims more than the day allows | same `run --dry-run` | exit `3`, the day's limit named | verified |
| `E-BROWSER-NO-DRIVER` | `drive` was called; the live browser layer is not built | `consent-browser drive` | exit `3`, #6/#14 named | verified |
| `E-BROWSER-SELECTOR` | a step still has an unset or unverified selector | `consent-browser steps` | the step and selector names, exit `3` | verified |
| `E-BROWSER-UNKNOWN` | a page matched no known marker | `consent-browser classify page.json` | exit `3`, "operator must look" | verified |
| `E-BROWSER-SCRIPT` | the rehearsal script is not readable JSON or is malformed | `consent-browser rehearse <file>` | exit `2`, the observation named | verified |
| `pip install` or `git` hangs with the tunnel on | `HTTP(S)_PROXY` points at a local port that is not listening | print the proxy variables (below) | the local port, then `NO_PROXY` for the host | verified |
| `playwright install` missing or the wrong browser build | browser extra not installed | `python -m playwright install --dry-run` | the browser list, no download | pending #17 |
| Mailbox auth rejected | an account password was used instead of an app password | adapter check from #18 | `AUTHENTICATIONFAILED`, not a timeout | pending #18 |
| A step sits in `waiting` with no challenge visible | no live page yet, or a selector drift | step map from #6 | the step, its state and the last event | pending #6, #14 |

## Details

### `E-VAULT-NO-KEYRING`

```console
$ python -c "from consent_signup.passwords import KeyringStore; KeyringStore()"
consent_signup.passwords.VaultUnavailable: no keyring backend; install it with:
pip install -e '.[secrets]' (see docs/VAULTS.md)
```

The password itself is never written to a JSON file. Install the extra, then run the same line
again; it should print nothing and exit `0`. On a headless Linux box you may also need a backend
such as `keyrings.alt`, but check `keyring.get_keyring()` first rather than installing packages at
random.

### Checkpoint schema mismatch

```console
$ consent-signup --report checkpoint.json --strict
refusing this checkpoint: unexpected checkpoint field(s): surprise
$ echo $LASTEXITCODE
3
```

Without `--strict` the unknown field is ignored and the summary prints. `--strict` is the upgrade
check: it tells you the file was written by a different schema instead of silently dropping a field.
Do not edit the checkpoint to make it pass; move it aside and start the run.

### Account export inside the checkout

```console
$ consent-signup --accounts --export accounts.csv --with-secrets
E-ACCOUNT-EXPORT-INSIDE-REPO: refusing to write secrets inside the repository: accounts.csv
```

A plain `--export` (no secrets) is allowed inside the checkout. The refusal is only for the bulk
password dump. Export to your home directory or another folder outside the clone. The CLI checks the
repository root before it reads any password, so a missing keyring will not mask this message.

### `E-EXPORT-RESCAN`

```console
$ consent-signup export run-1
E-EXPORT-RESCAN (line 7): export line 7 still contains a credential-shaped value; refusing to write the file
```

The export re-scans its own output after redaction. A hit means an event carried something the
filter did not recognise, not that the export is broken. Send the line number, not the line, and do
not paste the event. The partial export is deleted, so there is nothing to clean up.

### `E-EGRESS-STATE`

```console
$ consent-signup --egress
E-EGRESS-STATE: no egress state at data\egress.state.json
```

The separator follows your OS; on macOS and Linux it is `data/egress.state.json`.

A plan is written the first time `consent_signup.egress.plan(...)` runs in `proxy` mode. In `direct`
mode there is deliberately no state file. If the file exists but does not parse, move it aside and
re-plan; the queue is not lost.

### `E-PROFILE-NO-PILLOW`

```console
$ consent-signup --profile-preview account-1
E-PROFILE-NO-PILLOW: avatar validation needs Pillow; install consent-signup[profiles]
```

Text fields still work without Pillow. Install `python -m pip install -e ".[profiles]"` only if you
want local avatar checks and the square crop.

### Proxy variables set by the environment

```console
$ python -c "import os; print({k: v for k, v in os.environ.items() if k.lower().endswith('_proxy')})"
{'ALL_PROXY': 'http://127.0.0.1:47831', 'HTTPS_PROXY': 'http://127.0.0.1:47831', 'HTTP_PROXY': 'http://127.0.0.1:47831', 'NO_PROXY': 'localhost,127.0.0.1,::1'}
```

If a tunnel or VPN sets those ports and is not running, `pip` and `git` wait on a dead socket while
the CLI itself keeps working, because it makes no network call. Fix the one command you are running,
not the machine:

```console
$ $env:HTTPS_PROXY = ""        # PowerShell, this shell only
$ export HTTPS_PROXY=          # bash, this shell only
```

Or add the host to `NO_PROXY`. Never uninstall the tunnel to fix one command.

### Pending rows

The browser rows are listed with the issue that makes them runnable. Until then the honest answer is
"not built yet", and the [feature guide](FEATURE-GUIDE.md#not-built-yet) is the source of truth.
When #17, #18, #6 or #14 land, replace the pending row with the real command and paste its output.

## What to attach to a bug report

Run `consent-signup --diagnose <run_id>`. It prints the newest archive under
`.runs/<run_id>/diagnostics/`. Attach the **zip**, and read every file first: the screenshot and the
DOM can still contain personal data even after redaction.

The bundle holds:

| File | What it answers |
| --- | --- |
| `screen.png` | what the page looked like, at most 1600 px wide |
| `dom.html` | which fields and labels existed, with every value blanked |
| `console.txt` | the last 200 console lines, redacted |
| `meta.json` | URL without its query string, step, state, versions, viewport, last 20 events |
| `README.txt` | the same reminder, for whoever opens the zip |

Do not paste a screenshot into a public issue without checking it. Do not attach `data/` or a
vault; the bundle never includes either. If the archive is refused as too large, the message names
the byte count and nothing is written — send the step and the error code instead.

### `E-WARMUP-*`

```console
$ consent-warmup run --plan b.json --account demo --dry-run
E-WARMUP-PLAN-CHANGED: the plan changed since this account started; finish the old plan or delete
demo.json to start over

$ consent-warmup status --plan plan.json --account demo
E-WARMUP-STATE: demo.json is not readable JSON: Expecting property name enclosed in double quotes

$ consent-warmup run --plan plan.json --account demo --dry-run
E-WARMUP-BUDGET: state says more was spent than day 1 allows (4 follows, 10 likes, 14 actions);
refusing to continue
```

The fix is never to delete a state file silently. Finish the old plan, or delete the file on purpose
after reading it. See [WARMUP.md](WARMUP.md).

### `E-BROWSER-*`

```console
$ consent-browser drive
E-BROWSER-NO-DRIVER: the live driver is not built (#6) and 15 of 15 selectors are unverified
(#14); use `consent-browser rehearse` to walk the step map offline

$ consent-browser classify page.json
unknown  no known marker matched; the operator must look at the page
```

`drive` failing is the honest state of the project, not a bug: there is no visible browser driver
and no selector has been recorded on a real page. `rehearse` is the supported path. See
[BROWSER.md](BROWSER.md).

## Error code index

| Code | Page |
| --- | --- |
| `E-VAULT-NO-KEYRING` | [VAULTS.md](VAULTS.md) |
| `E-ACCOUNT-*` | [ACCOUNTS.md](ACCOUNTS.md) |
| `E-EXPORT-*` | [CLI.md](CLI.md) |
| `E-EGRESS-*` | [EGRESS.md](EGRESS.md) |
| `E-PROFILE-*` | [PROFILES.md](PROFILES.md) |
| `E-DIAGNOSTICS-*` | this page |
| `E-WARMUP-*` | [WARMUP.md](WARMUP.md) |
| `E-BROWSER-*` | [BROWSER.md](BROWSER.md) |
| the `E-CONSENT-*`, `E-CHALLENGE-*`, `E-SELECTOR-*`, `E-MAILBOX-*`, `E-OTP-*`, `E-SESSION-*` and `E-VAULT-LOCKED` taxonomy | [FAILURES.md](FAILURES.md) |
