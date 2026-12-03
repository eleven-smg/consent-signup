## What this changes

<!-- One or two sentences. Link the issue. -->

Closes #

## Type

- [ ] bug fix
- [ ] feature
- [ ] documentation
- [ ] tests / CI
- [ ] chore

## Checklist

- [ ] I read `CONTRIBUTING.md` and `docs/SAFETY.md`
- [ ] This PR does **not** add headless mode, hidden CAPTCHA solving, proxy rotation or bulk creation
- [ ] Any CAPTCHA solving added follows ADR-0005: a saved toggle that stays until switched off, key in the vault, pinned extension, budget and failure limit
- [ ] No credential, OTP, cookie, real email address or API key appears in the diff, tests or fixtures
- [ ] New behaviour has a test, or a note below explains why not
- [ ] `ruff check .`, `ruff format --check .`, `mypy` and `pytest -q` pass locally
- [ ] The changelog has an entry under `## [Unreleased]`
- [ ] I have signed off my commits (`git commit -s`)

## How I verified it

<!-- Commands you ran and what you saw. A dry-run transcript is enough for most changes. -->

```console
$ python -m consent_signup --dry-run
$ pytest -q
```

## Notes for the reviewer

<!-- Anything you were unsure about, decisions you made, or follow-up issues you opened. -->
