# Vaults

Two queues decide what an account is called: one for the address it registers with, one for the
username it keeps. Both are plain files the operator can read, edit and version, plus a state
sidecar the tool owns.

| File | Owner | Purpose |
| --- | --- | --- |
| `data/emails.txt` | operator | addresses to use, in order |
| `data/emails.state.json` | tool | what happened to each address |
| `data/passwords.txt` | operator | password pool, one per line |
| `data/passwords.state.json` | tool | round order, cursor and use counts |
| `data/usernames.txt` | operator | candidate usernames, in order |
| `data/usernames.state.json` | tool | taken / used / invalid, plus the cursor |

Neither source file is ever rewritten. A run that crashes leaves the operator's list exactly as they
wrote it, and the state file says where the run stopped.

## Email vault

### `data/emails.txt`

One address per line. Blank lines and `#` comments are ignored. Order is the queue order. Duplicate
spellings collapse; invalid lines are skipped silently at load and reported once as a count.

```text
# base address, then aliases and dot streaks
devine@gmail.com
devine+x01@gmail.com
de.vine+x02@gmail.com
```

### `data/emails.state.json`

```json
{
  "schema": 1,
  "entries": {
    "devine+x01@gmail.com": {
      "status": "used",
      "source": "vault",
      "account": "x01",
      "at": "2026-12-03T12:00:00+00:00"
    }
  }
}
```

| Status | Meaning | Leaves the queue |
| --- | --- | --- |
| `available` | untouched, next in line | no |
| `reserved` | claimed by a run, with `reserved_until` | until the reservation expires |
| `used` | an account exists with this address | yes |
| `failed` | the site rejected it, or the run gave up; `reason` says which | yes |

A failed email carries a `reason` when the tool knows one. Today the only reason is
`registered`: the platform said the address was already in use, so the email step marked
it and moved to the next address (#42). See [An already-registered address](#an-already-registered-address).

A reservation lasts 10 minutes (`reserve_ttl`). If a run is killed mid-signup, the address returns
to the queue after the expiry instead of being burned forever.

### Deduplication is by spelling

`devine+x01@gmail.com` and `devine+x02@gmail.com` are the **same inbox** and **different addresses**.
Gmail delivers both to `devine@gmail.com`, but the platform treats them as separate emails — which is
the entire reason aliasing works.

So the vault keys entries by the spelling, lowercased and trimmed. It does not collapse entries that
share a mailbox; doing that would allow exactly one account per Gmail.

`aliases.GmailAddress.identity` still exists, because matching an incoming message to the address
that was used needs the delivery identity, not the spelling. That is the only place it belongs.

### An already-registered address

The signup form is the only oracle. The tool never probes a password-reset or
account-existence endpoint: that is enumeration, it is noisy, and it looks like an attack.
It submits an address to the signup form, reads the page state, and acts on that.

| Outcome | What happens |
| --- | --- |
| `email-in-use` | the address is marked `failed` with reason `registered`, and the next address is reserved and submitted **inside the same step** |
| any other state | the reserved address is handed back to the step layer; the caller decides what it means |
| no usable address left | `E-VAULT-EXHAUSTED`, pause; add addresses or let the alias generator fill the queue |
| bound reached | `E-EMAIL-IN-USE`, pause with a masked list of the addresses tried |

`email.max_address_attempts` defaults to **3**. Three collisions mean the queue is
unhealthy, so the step pauses instead of spending the whole vault. The count is a
constructor argument today (`EmailStep(vault, max_attempts=3)`) and becomes a config key
with the run config layer.

An address already attached to a confirmed account is never submitted again: the step
marks it `used` with that account id and picks the next one. Both `email` and `alias_used`
on the account record count.

### When the list runs out

`EmailVault.next_address()` returns `None`. The run then asks `aliases.AliasGenerator` for a new
spelling of the base address and calls `EmailVault.add_generated()`, which appends it as
`available` with `"source": "generated"`. Generated addresses are recorded, so the next run does not
propose them again.

## Alias levers

Gmail ignores two things, and both are free:

| Lever | Example | Notes |
| --- | --- | --- |
| plus tag | `devine+x01@gmail.com` | everything from `+` is ignored for delivery; tag is `[a-z0-9]` only |
| dot streak | `de.vine@gmail.com` | dots are ignored entirely; no leading, trailing or doubled dot |
| both | `de.vine+x01@gmail.com` | last resort, after either alone is exhausted |

`AliasGenerator` emits dot streaks first (seeded, so the order is stable across restarts), then the
tag list, then generated `x0001`-style tags. Dot streaking multiplies by `2**(n-1)`, so it is only
attempted for local parts of 12 characters or fewer; longer names use tags.

```python
from consent_signup.aliases import AliasGenerator
from consent_signup.vault import EmailVault

vault = EmailVault("data/emails.txt")
address = vault.next_address()

if address is None:
    address = AliasGenerator("devine@gmail.com", exclude=vault.known).next_alias()
    if address is None:
        raise SystemExit("no address left to try")
    vault.add_generated(address)

vault.reserve(address, account="x07")
```

## Username vault

Two files, same shape as the email queue:

```text
data/usernames.txt          # one candidate per line, # comments
data/usernames.state.json   # cursor plus { "name": { "status": ..., "at": ..., "account": ... } }
```

Statuses: `available`, `taken`, `used`, `failed`, `invalid`. `taken`, `used` and `invalid` are never
proposed again; `failed` is retryable.

The cursor is the **last attempted name**, not a line number. If you delete an earlier line, every
status stays attached to its name and the next candidate is still the one after the cursor.

Validation happens before anything is typed: 1–15 characters, letters, digits and underscore only,
no leading or trailing underscore, not purely numeric, and the first character must be a letter.
An invalid line is marked `invalid` and skipped, not retried.

`next_username()` returns the next free candidate or `None`; exhaustion hands off to
`UsernameGenerator`:

```python
from consent_signup.usernames import UsernameGenerator, UsernameVault

vault = UsernameVault("data/usernames.txt")
name = vault.next_username()
if name is None:
    name = UsernameGenerator("devine", exclude=vault.known, rng=seeded).generate()
    vault.add_generated(name, source="generated")
```

The generator tries the base alone, then short tokens (`devine7`, `devine_x`), then longer tokens,
staying inside 15 characters. A seeded RNG makes the sequence reproducible; `max_attempts` (default
25) then raises `E-VAULT-USERNAME-EXHAUSTED` with the number of tries. Generated names are written to
the same state file with `"source": "generated"`, so a later run does not repeat them.

Three examples for base `devine`: `devine`, `devine7`, `devine_x`.

## Password vault

`data/passwords.txt` is the operator's own pool, read-only. `consent_signup.passwords` assigns one
entry per account in a shuffled **round**: every entry is used once before any entry is used twice.
Ten entries across fifty accounts produce five complete rounds, each entry used exactly five times.

Three modes:

| Mode | Behaviour |
| --- | --- |
| `generated` | never reads the pool; generates locally |
| `pool` | reads only the pool; exhausts according to `on_empty` |
| `pool-then-generate` | uses the pool, then generates when it is spent |

`allow_reuse` defaults to **true**, because a supplied pool exists to be used. Reuse links the
accounts that share a password: if one leaks, the others can be correlated. The tool warns once per
run when the first reuse happens. `allow_reuse: false` restores single use and hands exhaustion to
`on_empty` (`generate` or `stop`).

The generated policy is at least 16 characters, at least one letter, one digit and one symbol, with
no `O`/`0`, `I`/`l`/`1`, quotes, backslashes or whitespace, so a password can be read aloud and typed
twice.

The state file records round order, position and per-entry use counts — **never a password**. The
value goes to the OS keyring at `consent-signup/accounts/<account_id>/password`; the account record
stores only the reference and the source (`generated`, `pool:<index>`, `pool-reused:<index>`).

No keyring backend means the tool refuses to start with `E-VAULT-NO-KEYRING`, and a backend
that would write plaintext is refused with `E-VAULT-PLAINTEXT`. There is no unencrypted
fallback file. The store itself is described in [VAULT.md](VAULT.md).

## TOTP vault (optional 2FA)

`twofa.mode` is `off` by default. `ask` pauses at the enrolment step with a take-over and lets the
operator skip; `on` enrols after a confirmation. Skipping leaves the account created with
`twofa: "skipped"` — it is not a failure. If the platform forces 2FA, `off` becomes `ask` for that
step only and says so; it never enrols silently.

The secret is generated locally with `secrets.token_bytes`, shown once as an `otpauth://` URI in the
local UI, and verified with one code before it is saved. Three wrong codes pause the step
(`E-TOTP-PAUSED`); there is no retry loop.

Storage keys:

| Value | Key |
| --- | --- |
| TOTP secret | `consent-signup/accounts/<account_id>/totp` |
| recovery codes | `consent-signup/accounts/<account_id>/recovery` |

The account record stores only `totp_ref` and `twofa`. The secret never goes to a CSV, a log, an
event, a checkpoint or the clipboard. The QR is rendered in memory from the URI and is not written to
disk unless the operator calls `export_qr` explicitly; rendering needs the optional `[totp]` extra
(`segno`), otherwise it refuses with `E-TOTP-NO-QR`.

To revoke: delete both keyring entries and set `twofa: "off"` on the account. Without the keyring the
module refuses with `E-TOTP-NO-KEYRING`; there is no plaintext fallback.

```python
from consent_signup.totp import Enroller, TwoFactorConfig

enroller = Enroller("3f2b1a2c-...", config=TwoFactorConfig("ask"), store=keyring_store)
enrolment = enroller.begin()  # None in "off" mode
if enrolment:
    print(enrolment.uri)  # render this as a QR, do not save it
    enroller.submit(input("code: "))  # three wrong codes -> E-TOTP-PAUSED
```

```console
$ consent-signup --reveal <account_id>
Type the username for <account_id> to reveal its password: devine_x
```

`--reveal` prints exactly one password after a typed confirmation and never writes it to a file.
`--export --with-secrets` from `docs/ACCOUNTS.md` is the only bulk path.

## What is never stored

- a password in `data/passwords.txt` beyond the operator's own pool, or in any state file
- passwords, app passwords or OTPs in checkpoints, events, the account record or an export (only
  keyring references)
- cookies, `auth_token`, `ct0`, `kdt`
- the content of a message beyond the code that was extracted
- anything about the new account except its label, the address used and the timestamp

## Resetting

```console
$ rm data/emails.state.json     # forget what was used; the list is untouched
$ rm data/emails.txt            # stop using the queue entirely
$ rm data/passwords.state.json  # forget the rounds; the pool is untouched
```

Deleting the state file deliberately re-arms every address. That is a recovery action for a broken
state file, not a routine step.
