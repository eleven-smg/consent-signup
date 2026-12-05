# ADR-0006 — The credential store is the OS keyring, or nothing

- **Status:** accepted
- **Date:** 2026-12-05
- **Deciders:** project owner
- **Related:** #4, [docs/VAULT.md](../VAULT.md), [docs/PRIVACY.md](../PRIVACY.md)

## Context

The tool holds four kinds of secret: a mailbox password or app password, a generated account
password, an optional TOTP secret, and an optional CAPTCHA solver key. They are used once or twice
per run and must survive between runs, because the operator signs in later.

Five of the eleven audited repositories shipped real secrets in the repository: a Twilio SID and
auth token, a solver key in a comment, a proxy list with inline credentials, and CSV exports of
generated accounts with plaintext passwords. A file in the working directory is exactly how that
happens: it is easy to commit, easy to paste into an issue and easy to copy to another machine.

Python's `keyring` is the obvious answer and has a trap. When no system store is available it can
return `keyrings.alt.file.PlaintextKeyring`, which writes secrets to a file with no encryption, and
it does so without a warning. Trusting the library default is how a project ends up with plaintext
secrets while believing it has a vault.

## Decision

1. **The OS keyring is the only backend.** `keyring>=24` through the `[secrets]` extra, keys
   namespaced `consent-signup/...`.
2. **The backend is named and checked before use.** A fail, null or plaintext backend is refused with
   `E-VAULT-PLAINTEXT`. `keyrings.alt` is never a supported install.
3. **No keyring means no run.** `E-VAULT-NO-KEYRING`, with the install command in the message.
4. **An account record stores a reference, never a value.** `password_ref(account_id)` is the single
   builder of the key layout.
5. **No second copy.** No decrypted cache, no `.env`, no temporary file, no field in a checkpoint.

## Alternatives considered

| Alternative | Why it was rejected |
| --- | --- |
| **A file encrypted with `age` or `cryptography`, unlocked by a passphrase** | A real option for machines with no keyring, and deferred rather than refused forever. It adds a passphrase prompt, a KDF choice, a file format and a recovery story — four new ways to lose data — for a case the OS keyring already covers on Windows, macOS and a desktop Linux. Revisit if operators report a platform with no store. |
| **A plaintext `secrets.json` with `chmod 600`** | The exact failure in the audited set. File permissions do not survive a backup, a sync folder or a `git add -A`. |
| **Environment variables** | Visible in process listings, inherited by every child process, and pasted into CI logs. |
| **Ask every time and store nothing** | Tempting and genuinely safe, but the operator signs in later without the tool, so the password has to exist somewhere they can read. That somewhere is the keyring. |
| **Encrypt with a key derived from the operator's login** | Platform-specific, undocumented and fragile. `keyring` already does this correctly where the platform supports it. |

## Consequences

- On a headless Linux box or a CI runner the tool refuses to run. That is correct: CI must not hold
  a real credential, and `MemoryStore` covers tests and dry runs.
- The keyring may be locked at the moment of use. That is `E-VAULT-LOCKED`, not a crash: the run
  pauses and resumes after the operator unlocks it.
- Revocation is one key deletion per record, and the proof is a `get_password` that returns `None`.
- The encrypted-file fallback stays on the table. It needs its own ADR, because it is a data-recovery
  design, not a configuration toggle.
