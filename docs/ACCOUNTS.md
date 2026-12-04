# Account record

`data/accounts.jsonl` is the one place that says which account exists, what it is called, which
address and alias it used, and where its password lives. It is written by
`consent_signup.accounts.AccountStore` (#37).

The file is append-only and owner-only (`0600` on POSIX, owner-only ACL on Windows). A create record
is written only after the account is confirmed — the profile loads and the address is verified — not
when the form submits. A failed attempt writes nothing.

## Schema

One JSON object per line, `schema: 1`. Two record kinds.

### `create`

```json
{"kind": "create", "schema": 1, "account_id": "3f2b...", "platform": "x",
 "username": "devine_x", "display_name": "Devine", "birthdate": "1994-06-12",
 "email": "devine@gmail.com", "alias_used": "devine+x07@gmail.com",
 "email_identity": "devine@gmail.com", "password_ref": "consent-signup/accounts/3f2b.../password",
 "password_source": "pool:4", "proxy_label": "proxy-3", "profile_dir": ".runs/demo/profiles/3f2b...",
 "created_at": "2026-12-04T10:00:00+00:00", "status": "confirmed",
 "health": {"score": null, "checked_at": null}, "warmup_stage": 0, "twofa": "off"}
```

### `update`

```json
{"kind": "update", "schema": 1, "account_id": "3f2b...", "at": "2026-12-04T11:00:00+00:00",
 "status": "suspended"}
```

An update may carry `status`, `health`, `warmup_stage`, `twofa`, `proxy_label` or `profile_dir`.
`status` is one of `confirmed`, `suspended`, `protected`, `logged-out`, `unknown`, `skipped`.

`password` and any TOTP secret are **never** in this file. `password_ref` points at the OS keyring;
`password_source` is `generated`, `pool:<index>` or `pool-reused:<index>`.

## Reading

`AccountStore.accounts()` folds every record and keeps the latest state per `account_id`. History is
never rewritten, so a status change is auditable. A partial final line is a crashed append: the
reader skips it with a warning and keeps every earlier row. A corrupt line anywhere else is a hard
error, because silently dropping history would make the record lie.

Uniqueness is enforced on `platform` + `username` (case-insensitive) and on `alias_used`. A duplicate
is refused with `E-ACCOUNT-DUPLICATE` and names the existing id.

## Command line

```console
$ consent-signup --accounts
accounts   data/accounts.jsonl
count      1
  3f2b1a2c  x        devine_x             d*********@gmail.com           confirmed  health - stage 0
```

`--accounts` masks the address (first character and domain only) and prints no password. `--json`
emits the same rows. With no path, it reads `data/accounts.jsonl`.

```console
$ consent-signup --accounts data/accounts.jsonl --export accounts.csv
exported 1 account(s) to accounts.csv
```

`--export PATH` writes CSV with every field except secrets. It is safe by default.

```console
$ consent-signup --accounts data/accounts.jsonl --export accounts.csv --with-secrets
E-ACCOUNT-EXPORT-INSIDE-REPO: refusing to write secrets inside the repository: accounts.csv
```

`--with-secrets` is a second, explicit flag. It refuses to write anywhere inside the checkout, because
a credential dump in a repository is one `git add` away from a leak. Write it to a reminder-managed
folder outside the repository.

## Deleting

```console
$ rm data/accounts.jsonl        # forget every account; the keyring entries remain
$ python -m keyring del consent-signup accounts/<account_id>/password
```

Deleting the record does not delete the OS keyring entries, and deleting a keyring entry does not
touch the record. Both steps are deliberate: one without the other leaves a half-truth.

See `docs/PRIVACY.md` for the full list of what is stored and `docs/VAULTS.md` for the password pool.
