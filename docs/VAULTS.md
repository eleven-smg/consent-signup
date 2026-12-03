# Vaults

Two queues decide what an account is called: one for the address it registers with, one for the
username it keeps. Both are plain files the operator can read, edit and version, plus a state
sidecar the tool owns.

| File | Owner | Purpose |
| --- | --- | --- |
| `data/emails.txt` | operator | addresses to use, in order |
| `data/emails.state.json` | tool | what happened to each address |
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
| `failed` | the site rejected it, or the run gave up | yes |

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

Not implemented yet — see #29 and #30. The shape is fixed now so the two modules agree:

```text
data/usernames.txt          # one candidate per line, # comments
data/usernames.state.json   # { "name": { "status": "taken|used|invalid", "at": "..." } }
```

The cursor is a **name**, not a line number, so deleting a line does not shift every status onto the
wrong entry.

## What is never stored

- passwords, app passwords or OTPs
- cookies, `auth_token`, `ct0`, `kdt`
- the content of a message beyond the code that was extracted
- anything about the new account except its label, the address used and the timestamp

## Resetting

```console
$ rm data/emails.state.json     # forget what was used; the list is untouched
$ rm data/emails.txt            # stop using the queue entirely
```

Deleting the state file deliberately re-arms every address. That is a recovery action for a broken
state file, not a routine step.
