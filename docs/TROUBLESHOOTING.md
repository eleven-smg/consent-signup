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
| [`E-VAULT-NO-KEYRING`](VAULTS.md) | `keyring` extra not installed, or no OS backend | `consent-signup --mailbox-check imap.gmail.com --mailbox-user <address>` with an empty `keyring` module first on `PYTHONPATH` | `E-VAULT-NO-KEYRING: no keyring backend; install it with: pip install -e '.[secrets]' (see docs/VAULT.md)`, exit `3`, no traceback | verified |
| `refusing this checkpoint: unexpected checkpoint field(s)` | checkpoint from a newer version, or a hand-edited field | `consent-signup --report <file> --strict` | exit `3`, field named | verified |
| [`E-ACCOUNT-EXPORT-INSIDE-REPO`](ACCOUNTS.md) | exporting secrets inside the checkout | `consent-signup --accounts --export accounts.csv --with-secrets` | exit `3`, path refused | verified |
| [`E-EXPORT-RESCAN`](CLI.md) | an event line still looked like a secret after redaction | `consent-signup export <run_id>` | exit `3`, line number, no file written | verified |
| [`E-EGRESS-STATE`](EGRESS.md) | no plan yet, or a hand-edited state file | `consent-signup --egress` | exit `2`, path named | verified |
| [`E-PROFILE-NO-PILLOW`](PROFILES.md) | avatar work without the `[profiles]` extra | `consent-signup --profile-preview seed1` with `data/avatars/avatar.png` present and `PIL` hidden (an empty `PIL` package first on `PYTHONPATH`) | `E-PROFILE-NO-PILLOW: avatar validation needs Pillow; install consent-signup[profiles]`, exit `3` | verified |
| [`E-WARMUP-PLAN-CHANGED`](WARMUP.md) | the plan was edited after the account started | `consent-warmup run --plan plan-a.json --account demo --dry-run --data-dir data/warmup`, then the same `run` with `plan-b.json` (a different seed) | `E-WARMUP-PLAN-CHANGED: the plan changed since this account started; finish the old plan or delete demo.json to start over`, exit `3` | verified |
| [`E-WARMUP-STATE`](WARMUP.md) | corrupt or hand-edited warm-up state | `consent-warmup status --plan plan.json --account demo --data-dir data/warmup` after writing `{ not json` to `data/warmup/demo.json` | `E-WARMUP-STATE: demo.json is not readable JSON: Expecting property name enclosed in double quotes`, exit `3` | verified |
| [`E-WARMUP-BUDGET`](WARMUP.md) | state or adapter claims more than the day allows | the same `run --dry-run` with `follows_today`, `likes_today` and `actions_today` set to 999 | `E-WARMUP-BUDGET: state says more was spent than day 1 allows (4 follows, 10 likes, 14 actions); refusing to continue`, exit `3` | verified |
| [`E-WARMUP-CAP`](WARMUP.md) | a plan's count is above the daily ceiling | `pytest tests/test_warmup_session.py -k oversized_follow_count` | `1 passed`; `E-WARMUP-CAP` names the ceiling and the plan's value | verified (test; library only) |
| [`E-WARMUP-REFERENCE-PRIVATE`](WARMUP.md) | a named reference account's following list is private | `pytest tests/test_warmup_session.py -k private_reference` | `2 passed`; a typed refusal naming the handle, never a silent empty pool | verified (test; library only) |
| [`E-WARMUP-APPROVAL`](WARMUP.md) | no approval record, or the plan changed since it was approved | `pytest tests/test_warmup_session.py -k "no_action_without or changed_count or changed_source"` | `3 passed`; the refusal says the plan changed since the approval | verified (test; library only) |
| [`E-WARMUP-HEALTH`](WARMUP.md) | the visibility result is weak, or the account is not usable | `pytest tests/test_warmup_session.py -k "weak_result or dead_account"` | `7 passed`; `poor` needs an override, a dead account refuses even with one | verified (test; library only) |
| [`E-BROWSER-NO-DRIVER`](BROWSER.md) | the `browser` extra is missing, or neither bundled Chromium nor installed Chrome could open | `consent-browser drive` in a virtual environment without `.[browser]` | `E-BROWSER-NO-DRIVER: the browser extra is not installed: pip install -e ".[browser]"`, exit `3` | verified |
| [`E-SELECTOR-MOVED`](BROWSER.md) | a field could not be identified unambiguously | `consent-browser fields tests/fixtures/unknown-page.json --require email,password` | `E-SELECTOR-MOVED: could not find 'email', 'password' on the page (locale 'en')`, exit `3` | verified |
| [`E-BROWSER-SELECTOR`](BROWSER.md) | a step still has an unset or unverified selector | `consent-browser steps --require-ready` | the map, then the step and selector names, exit `3` | verified |
| [`E-BROWSER-UNKNOWN`](BROWSER.md) | a page matched no known marker | `consent-browser classify page.json` (a page-signal JSON, e.g. `{"text": "nothing familiar here"}`) | `unknown  no known marker matched; the operator must look at the page`, exit `3` | verified |
| [`E-SESSION-EXISTS`](SESSION.md) | a run id already has a profile with something in it | `consent-signup --session-check <run_id>` with `.runs/<run_id>/profile/Preferences` present | `E-SESSION-EXISTS: .runs/<run_id>/profile already holds a browser profile; finish or reset that run first, or start a new run id`, exit `3`, and the profile is left alone | verified |
| [`E-CONCURRENCY-PROXIES`](CONCURRENCY.md) | more workers were asked for than there are live proxies | `consent-signup --worker-plan 4 --proxy-count 2` | `E-CONCURRENCY-PROXIES: 4 workers were asked for but only 2 proxies are live; one worker per pinned proxy is the bound`, exit `3` | verified |
| [`E-CONCURRENCY-MEMORY`](CONCURRENCY.md) | the worker count would exceed free memory minus the 25% reserve | `consent-signup --worker-plan 4 --proxy-count 4 --available-mb 3000` | `E-CONCURRENCY-MEMORY: 4 workers need about 4800 MB and this machine has 3000 MB free with 750 MB kept in reserve; 1 worker(s) fit`, exit `3` | verified |
| [`E-EGRESS-DOWN`](EGRESS.md) | the chosen route did not answer the probe, or a proxy reported the direct exit IP | `consent-signup --egress-check dead-proxy.json` (a proxy at `127.0.0.1:1`) | `E-EGRESS-DOWN: http://127.0.0.1:1 did not answer the probe: URLError`, exit `3` | verified |
| [`E-NETWORK-NO-TUNNEL`](EGRESS.md) | `vpn` mode was chosen and no interface looked like a tunnel | `pytest tests/test_egress_health.py -k no_tunnel` | `1 passed`; the refusal names `wireguard`, `wg`, `tun`, `tap`, `vpn`, `tailscale` | verified (test; no host without a tunnel here) |
| [`E-EMAIL-IN-USE`](VAULTS.md) | three addresses in a row were already registered | `pytest tests/test_signup_email.py -k three_collisions` | `1 passed`; the step paused with a masked list | verified (test; no CLI surface yet) |
| [`E-VAULT-EXHAUSTED`](VAULTS.md) | the email queue has no usable address left | `pytest tests/test_signup_email.py -k empty_vault` | `1 passed`; a typed refusal, not a crash | verified (test; no CLI surface yet) |
| [`E-BROWSER-SCRIPT`](BROWSER.md) | the rehearsal script is not readable JSON or is malformed | `consent-browser rehearse docs/BROWSER.md` | `E-BROWSER-SCRIPT: not valid JSON: Expecting value: line 1 column 1 (char 0)`, exit `2` | verified |
| `pip install` or `git` hangs with the tunnel on | `HTTP(S)_PROXY` points at a local port that is not listening | print the proxy variables (below) | the local port, then `NO_PROXY` for the host | verified |
| `playwright install` missing or the wrong browser build | the `[browser]` extra is not installed, or the browser build was removed | `python -m playwright install --dry-run` | the browser list with install locations, exit `0`, no download | verified |
| Mailbox sign-in rejected ([`E-MAILBOX-AUTH`](MAILBOX.md)) | an account password was used instead of an app password, or the app password was revoked | `consent-signup --mailbox-check imap.gmail.com --mailbox-user <address>` | `E-MAILBOX-AUTH: ...` and exit `3` when the password is wrong; `mailbox ok:` when it is right | verified |
| A step sits in `waiting` with no challenge visible | no live page yet, or a selector drift | step map from #6 | the step, its state and the last event | pending #6, #14 |

## Details

### `E-VAULT-NO-KEYRING`

```console
$ consent-signup --mailbox-check imap.gmail.com --mailbox-user someone@example.test
E-VAULT-NO-KEYRING: no keyring backend; install it with: pip install -e '.[secrets]' (see docs/VAULT.md)
store the app password first: python -c "import keyring; keyring.set_password('consent-signup', 'mailbox', '<app password>')"
```

Reproduced with an empty `keyring` module first on `PYTHONPATH`, so the import fails the way a
missing extra would. The typed code and the sentence print on stderr, and the exit is `3`: a
missing store is a refusal, never a traceback pasted into a report.

The password itself is never written to a JSON file. Install the extra, then run the same command
again; with a working keyring it reaches the mailbox and prints `mailbox ok:` or `E-MAILBOX-AUTH`.
On a headless Linux box you may also need a backend such as `keyrings.alt`, but check
`keyring.get_keyring()` first rather than installing packages at random.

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
$ consent-signup --profile-preview seed1
E-PROFILE-NO-PILLOW: avatar validation needs Pillow; install consent-signup[profiles]
```

Reproduced with `data/avatars/avatar.png` present and `PIL` hidden by an empty `PIL` package first
on `PYTHONPATH`. The exit is `3`, the sentence names the extra, and the preview still prints the
text fields.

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

### Playwright and the browser build

```console
$ python -m playwright install --dry-run
Chrome for Testing 151.0.7922.34 (playwright chromium v1234)
  Install location:    C:\Users\Devine\AppData\Local\ms-playwright\chromium-1234
  Download url:        https://cdn.playwright.dev/builds/cft/151.0.7922.34/win64/chrome-win64.zip

Chrome Headless Shell 151.0.7922.34 (playwright chromium-headless-shell v1234)
...
$ echo $LASTEXITCODE
0
```

32 lines on the author's machine, no download. If the command instead says the module is missing, the
`[browser]` extra was never installed: `pip install -e '.[browser]'`, then run it again. A build
listed here is not a build downloaded; `--dry-run` only prints the plan, which is why it is safe to
run before deciding.

### Mailbox sign-in rejected

```console
$ consent-signup --mailbox-check imap.gmail.com --mailbox-user nobody.consent.signup@gmail.com
E-MAILBOX-AUTH: The mailbox refused the sign-in. Use an app password for the mailbox, not the account
password, then resume.
$ echo $LASTEXITCODE
3
```

A refused login is not retried: a wrong password does not become right on the second try. Store the
app password once, in the OS keyring and nowhere else:

```console
$ python -c "import keyring; keyring.set_password('consent-signup', 'mailbox', '<app password>')"
$ consent-signup --mailbox-check imap.gmail.com --mailbox-user you@gmail.com
mailbox ok: imap.gmail.com INBOX, 0 code(s) in the last 10 minutes
```

An unreachable host is the other half, and it is a different sentence on purpose:

```console
$ consent-signup --mailbox-check imap.invalid.example --mailbox-user you@gmail.com
E-MAILBOX-DOWN: The mailbox could not be reached. Check the host and the network, then resume.
$ echo $LASTEXITCODE
3
```

Neither message contains the address, the password or a code. The app-password click path is in
[MAILBOX.md](MAILBOX.md).

### A run id that already has a profile

```console
$ consent-signup --session-check demo
E-SESSION-EXISTS: .runs/demo/profile already holds a browser profile; finish or reset that run
first, or start a new run id
$ echo $LASTEXITCODE
3
```

The refusal is the feature: reusing a profile is how one account's cookies reach the next account's
session. The command leaves the directory exactly as it found it. Finish the old run, or use a new
run id; delete the directory by hand only when you have read what is in it. See
[SESSION.md](SESSION.md).

### A worker count the proxies or the RAM will not carry

```console
$ consent-signup --worker-plan 10 --proxy-count 4 --available-mb 32768
E-CONCURRENCY-PROXIES: 10 workers were asked for but only 4 proxies are live; one worker per pinned
proxy is the bound
$ echo $LASTEXITCODE
3
```

```console
$ consent-signup --worker-plan 8 --proxy-count 10 --available-mb 4096
E-CONCURRENCY-MEMORY: 8 workers need about 9600 MB and this machine has 4096 MB free with 1024 MB
kept in reserve; 2 worker(s) fit
```

The egress refusal comes first because it is the cheaper fix. `--allow-memory-risk` removes the
reserve only after the word `risk` is typed, and it still refuses above the memory that is actually
free: a reserve is a choice, free RAM is a fact. Neither message contains a proxy address or a
credential. See [CONCURRENCY.md](CONCURRENCY.md).

### Every address was already registered

```console
$ pytest tests/test_signup_email.py -k three_collisions
1 passed, 22 deselected
```

The email step is a library contract today, so the reproduction is a test rather than a command.
Three collisions (the default bound) mark each address `failed` with reason `registered` and pause
with `E-EMAIL-IN-USE`; the message lists the addresses masked, never in full. The step never probes
a password-reset or account-existence endpoint, and a test asserts that the only page it opens is the
signup form. See [VAULTS.md](VAULTS.md#an-already-registered-address).

### Pending rows

One row remains: a step that sits in `waiting` with no challenge visible needs the in-window step
map, and the map needs the later steps (#6, #14). The terminal map and the driver's waiting result
answer the neighbouring question today:

```console
$ consent-browser steps --require-ready
step     selectors verified  action
email            2        2  fill the address field and continue
captcha          2        0  detect, show the blocked-step control, and continue only when clear
...
selectors: 2 of 15 verified
a live drive needs every selector for its step (the email step has both)
E-BROWSER-SELECTOR: step 'captcha' still has unverified selector(s): captcha_frame, captcha_done;
record them on a live page before driving (#14)
$ echo $LASTEXITCODE
3
```

The refusal moved from `email` to `captcha` when the entry page was recorded. The email step's own
waiting result (field missing, control never enabled, challenge) is tested with a fake page and
documented in [BROWSER.md](BROWSER.md).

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
E-BROWSER-NO-DRIVER: the browser extra is not installed: pip install -e ".[browser]"

$ consent-browser classify page.json
unknown  no known marker matched; the operator must look at the page
```

`E-BROWSER-NO-DRIVER` means the optional extra is missing, or neither bundled Chromium nor
installed Chrome could be opened; the message names the install line and every channel it tried.
A challenge, an unknown page or a control that never enables is not an exception: `drive` exits
`3` and leaves the page with the operator. A field wait that expires is reported as a possible
challenge requiring visual confirmation. To check a saved page description without opening a
window, run `consent-browser captcha observation.json`; `challenge-present` exits `3`, `clear`
exits `0`, and malformed JSON exits `2`. See [BROWSER.md](BROWSER.md).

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
| `E-CONCURRENCY-*` | [CONCURRENCY.md](CONCURRENCY.md) |
| `E-SELECTOR-MOVED` | [BROWSER.md](BROWSER.md) |
| `E-EMAIL-IN-USE`, `E-VAULT-EXHAUSTED` | [VAULTS.md](VAULTS.md) |
| `E-SESSION-*` | [SESSION.md](SESSION.md) |
| `E-CHALLENGE-*` | [STEPMAP.md](STEPMAP.md) |
| `E-MAILBOX-*` | [MAILBOX.md](MAILBOX.md) |
| `E-OTP-*` | [MAILBOX.md](MAILBOX.md) |
| the `E-CONSENT-*`, `E-VAULT-LOCKED` and the rest of the taxonomy | [FAILURES.md](FAILURES.md) |
