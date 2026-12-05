# The credential store

This page is about the one place a secret lives: the OS keyring. The queues that decide *what an
account is called* are a different thing and live in [VAULTS.md](VAULTS.md).

The rule is short. A secret is written to the operating system's credential store, an account record
keeps a **reference** to it, and if there is no usable store the tool refuses to run. There is no
plaintext fallback, no dotfile, no environment variable and no fourth option.

The code is `src/consent_signup/passwords.py` (`KeyringStore`, `password_ref`, `MemoryStore`). The
decision is recorded in [ADR-0006](adr/0006-credential-store.md).

## Backends, in priority order

| Order | Backend | Status |
| --- | --- | --- |
| 1 | The OS keyring through `keyring>=24` — Windows Credential Manager, macOS Keychain, Secret Service or KWallet on Linux | shipped, the `[secrets]` extra |
| 2 | A file encrypted with `age` or `cryptography` and an operator passphrase | deferred; see the ADR. Not needed while a real keyring exists, and a passphrase prompt is a new failure surface. |
| 3 | Refuse to run | shipped: `E-VAULT-NO-KEYRING` |

"Refuse" is a real option, not a fallback: the operator installs a store, or the run does not happen.

## What a record holds

| Field | Stored where |
| --- | --- |
| Mailbox host, port, username | `data/accounts.jsonl` and the local config, in plain text — these are not secrets |
| Mailbox password or app password | OS keyring, key `consent-signup/mailbox/<address>` |
| Account password | OS keyring, key `consent-signup/accounts/<account_id>/password` |
| TOTP secret, if enrolment is on | OS keyring, key `consent-signup/accounts/<account_id>/totp` |
| CAPTCHA solver key, only in `auto` mode | OS keyring, key `consent-signup/captcha` |

The account record stores the reference string, not the value:

```json
{ "id": "3f2b1a2c", "platform": "x", "password_ref": "consent-signup/accounts/3f2b1a2c/password" }
```

`password_ref(account_id)` builds that string, so the key layout exists in one function and cannot
drift between writer and reader.

## The plaintext trap

`keyring` will happily return a backend that writes secrets to `~/.local/share/python_keyring/` with
no encryption when `keyrings.alt` is installed and nothing better is available. It does not warn.
A tool that trusts `keyring.get_password()` has silently written a password to a file.

So the backend is named and checked before it is used:

```python
from consent_signup.passwords import backend_name, is_plaintext_backend

backend = keyring.get_keyring()
print(backend_name(backend))  # e.g. keyring.backends.Windows.WinVaultKeyring
print(is_plaintext_backend(backend))  # False
```

`KeyringStore()` refuses `keyring.backends.fail.Keyring`, `keyring.backends.null.Keyring` and
anything whose name contains `plaintext`, with `E-VAULT-PLAINTEXT`. The test suite covers the
`keyrings.alt.file.PlaintextKeyring` case by name.

## Locked, missing or shared

| Situation | Code | What the operator sees | What to do |
| --- | --- | --- | --- |
| The store is locked (a locked KWallet or a macOS keychain prompt declined) | `E-VAULT-LOCKED` | The credential store is locked or unavailable. | Unlock it, then resume. |
| No backend at all, or `keyring` is not installed | `E-VAULT-NO-KEYRING` | The credential store is unavailable. | `python -m pip install -e ".[secrets]"`, or install a system store. |
| The backend would write plaintext | `E-VAULT-PLAINTEXT` | The credential store would save secrets without encryption. | Install a real store; do not use `keyrings.alt`. |
| The store is shared with other applications | none | nothing — the key namespace is `consent-signup/` | Nothing. No other application can read these keys by accident. |
| A key is missing | `E-VAULT-NO-PASSWORD` | No password is stored for this account. | Re-run the assignment, or import the value by hand. |

A shared store is fine because every key is namespaced. Two applications using the same Secret
Service collection do not collide, and revocation removes exactly one key.

## Revocation, and how to prove it

Revoking a record is deleting one key. The tool never keeps a second copy, so there is nothing else
to clean up.

| Platform | Command |
| --- | --- |
| Windows | Credential Manager → Windows Credentials → remove `consent-signup/accounts/<id>/password` |
| macOS | Keychain Access → search `consent-signup` → delete the item |
| Linux | `secret-tool clear service consent-signup username accounts/<id>/password` |

Then prove it:

```console
$ python -c "import keyring; print(keyring.get_password('consent-signup', 'accounts/<id>/password'))"
None
```

`None` is the proof. If the command prints a value, the key was not removed. The account record in
`data/accounts.jsonl` still contains the *reference*, which is a pointer and not a secret; delete the
record too if the account itself is gone.

## Worked example

```python
from consent_signup.passwords import KeyringStore, PasswordPool, PasswordVault

store = KeyringStore()  # refuses a plaintext backend here
pool = PasswordPool("data/passwords.txt")
vault = PasswordVault(pool=pool, store=store)

assignment = vault.assign("3f2b1a2c")
print(assignment.password_ref)  # consent-signup/accounts/3f2b1a2c/password
print(assignment.source)  # "pool" or "generated"

vault.reveal("3f2b1a2c")  # reads it back for the operator, on request only
```

Nothing above writes to `.runs/`. The checkpoint format has no field that can hold a secret, and
`tests/test_state.py` asserts that a checkpoint never contains the words `password`, `otp`,
`auth_token`, `cookie` or `bearer`.

## What is deliberately not here

- **No export of secrets.** The account export writes the reference, never the value.
- **No secret in a log.** The redactor in `consent_signup.redact` masks addresses, codes, bearer
  tokens and API keys on write and on read.
- **No second copy on disk.** A decrypted cache, a temporary file or a `.env` would defeat the
  keyring, so none exists.
