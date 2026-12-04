# Profiles

`consent_signup.profiles` builds display name, birthdate, bio and avatar from files the operator
provides. Nothing is copied from a real person, fetched from a search engine or sent to an image
API. The same `account_id` always regenerates the same profile, and the seed is returned with it.

## Sources

| File | Required | Purpose |
| --- | --- | --- |
| `data/names.txt` | no | display names, one per line, `#` comments |
| `data/bios.txt` | no | templates with `{name}` and `{hobby}` |
| `data/hobbies.txt` | no | values for `{hobby}` |
| `data/avatars/` | no | local PNG, JPEG, WebP or GIF files you have the right to use |

Missing files fall back to small built-in generic lists. `names.txt` is never treated as a list of
real users: it is a list of labels the operator chose.

## Rules

- **Age:** between `age_min` and `age_max` (default 21–35), date only, never in the future.
- **Bio:** capped by `bio_max` (default 160). Links are stripped unless `bio_links` is true.
- **Avatar:** local file, not SVG, at most 5 MB, decodable, at least 200×200. `crop_square` is
  available as an explicit step.
- **Skip:** any field can be left at the platform default. Skipping writes nothing, not a blank.
- **Regenerate:** one field can be rebuilt with a round number; the other fields stay put.
- **No network:** the module only reads under `data/`.

Pillow is needed only for avatar validation and cropping:

```console
$ python -m pip install -e ".[profiles]"
```

Without Pillow, an avatar request refuses with `E-PROFILE-NO-PILLOW`; the text fields still work.

## Python

```python
from consent_signup.profiles import ProfileBuilder

builder = ProfileBuilder("data")
profile = builder.build("3f2b1a2c-...")  # deterministic
print(profile.to_dict())
# {"display_name": "Example Person", "birthdate": "1999-04-12",
#  "bio": "Hiking most days. Learning in public.", "avatar": "data/avatars/me.png",
#  "seed": "9f1f3ad68a46400487ccc38709dbd978", "skipped": []}

profile = builder.build("3f2b1a2c-...", skip={"avatar"})  # leave the avatar alone
profile = builder.regenerate("3f2b1a2c-...", "bio", round_number=1)
```

## CLI preview

```console
$ consent-signup --profile-preview account-1 --data-dir data
seed        9f1f3ad68a46400487ccc38709dbd978
display     Example Person
birthdate   1999-04-12  (age 27)
bio         Hiking most days. Learning in public.
avatar      data/avatars/me.png
skipped     -
```

`--json` emits the same object plus `age`; the preview writes nothing and needs no account row.

## Recording

`display_name`, `birthdate`, `bio` and `avatar` are columns in `data/accounts.jsonl` (#37). The seed
is returned by the builder so a later review can reproduce the exact choices; it is not a secret.

## Errors

| Code | Meaning |
| --- | --- |
| `E-PROFILE-INVALID` | an age, bio or field name is invalid |
| `E-PROFILE-OUTSIDE-DATA` | a configured source resolves outside `data/` |
| `E-PROFILE-AVATAR-MISSING` | the avatar file does not exist |
| `E-PROFILE-AVATAR-INVALID` | wrong format, SVG, oversized, undecodable or too small |
| `E-PROFILE-NO-PILLOW` | avatar work needs the `[profiles]` extra |
