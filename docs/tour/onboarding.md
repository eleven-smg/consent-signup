# Five-minute tour

A guided walkthrough of everything that runs today. No browser opens, no account is created, and no
file outside the paths you make is touched.

Run the commands from the repository root.

---

## 1. Install

```console
$ python -m pip install -e ".[dev]"
```

Expected: pip finishes with `Successfully installed consent-signup-0.1.0`.

Check it:

```console
$ consent-signup --version
consent-signup 0.1.0
```

---

## 2. See the step map without touching anything

```console
$ consent-signup --dry-run
```

Expected: the six steps `email -> captcha -> signup -> verify -> profile -> review`, a synthetic walk
that ends in `done`, and the line `no browser will be launched`.

This is the contract the future UI renders. If a step is renamed, this output and the tests change
together.

---

## 3. Make an email queue

`data/emails.txt` is yours. The tool reads it and never writes to it.

```console
$ python -c "from pathlib import Path; Path('data').mkdir(exist_ok=True); Path('data/emails.txt').write_text('devine+x01@gmail.com\ndevine+x02@gmail.com\n', encoding='utf-8')"
```

Look at the queue:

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

Expected: two `available` rows, local parts masked. Nothing was reserved by looking.

---

## 4. Reserve an address and watch the state file

```console
$ python -c "from consent_signup.vault import EmailVault; v=EmailVault('data/emails.txt'); print(v.reserve('devine+x01@gmail.com', account='demo'))"
```

Expected: an `Entry` with `status='reserved'`. A `data/emails.state.json` file now exists, owner-only,
with a `reserved_until` ten minutes ahead.

Ask the queue again:

```console
$ consent-signup --vault data/emails.txt
available  1
reserved   1
```

The reservation expires on its own, so a crashed run does not burn the address.

---

## 5. Generate an alias when the list runs out

```console
$ python -c "from consent_signup.vault import EmailVault; v=EmailVault('data/emails.txt'); print(v.next_address_or_generate('devine@gmail.com'))"
```

Expected: a fresh spelling such as `d.evine+x0003@gmail.com`, added to the state file with
`"source": "generated"`. It is never a spelling the vault already knows.

---

## 6. Write and read a checkpoint

```console
$ python -c "from consent_signup.state import Run; r=Run(); r.start(); r.advance(); r.save('.runs/demo/checkpoint.json'); print(r.run_id)"
```

Expected: a UUID. The file is written atomically; a second save cannot corrupt the first.

```console
$ consent-signup --report .runs/demo/checkpoint.json
run        <the uuid>
state      running
step       captcha
completed  email
history    1 transition(s)
  2026-12-04T...  idle -> running
```

Try a stricter read:

```console
$ consent-signup --report .runs/demo/checkpoint.json --strict
```

Expected: the same output. Add a made-up field to the JSON and `--strict` refuses it with exit code
`3`; without `--strict` the field is ignored.

---

## 7. See redaction do its job

```console
$ python -c "from consent_signup.redact import redact; print(redact('code 483920 for devine+x01@gmail.com'))"
```

Expected:

```text
code [redacted] for [redacted]
```

The same filter is attached to every log sink, not just this call.

---

## 8. Run the suite

```console
$ pytest -q
```

Expected: `97 passed, 1 skipped`. The skip is a POSIX permission test that cannot run on Windows.

```console
$ ruff check .
$ ruff format --check .
$ mypy
```

Expected: `All checks passed!`, `36 files already formatted`, `Success: no issues found in 8 source
files`.

---

## 9. Clean up

```console
$ python -c "from pathlib import Path; Path('data/emails.state.json').unlink(missing_ok=True); import shutil; shutil.rmtree('.runs/demo', ignore_errors=True)"
```

The demo state is disposable. `data/emails.txt` is yours and was never modified.

---

## What you just verified

- the step map and its exit codes,
- an email queue that masks output and never rewrites your list,
- expiring reservations and generated aliases,
- atomic checkpoints and a redacted reader,
- redaction at the sink,
- a green suite on your machine.

Everything else in the repository is specified in an issue and is not running yet; see
[`docs/FEATURE-GUIDE.md`](../FEATURE-GUIDE.md#not-built-yet) for the exact list.
