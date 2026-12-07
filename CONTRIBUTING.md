# Contributing

Thanks for looking. This project is designed so a first contribution can land in an afternoon.

## Ground rules

1. **Consent and visibility are not negotiable.** No headless mode, no hidden CAPTCHA solving, no
   bulk creation. The only permitted path to automatic CAPTCHA handling is the `auto` mode from
   [ADR-0005](docs/adr/0005-captcha-solving-extension.md): a saved setting that stays on until
   switched off, budgeted, recorded, with the browser on screen. Its provider client is not
   implemented yet, so nothing in this build solves a challenge. PRs that hide it are closed with a pointer to [docs/SAFETY.md](docs/SAFETY.md).
2. **No secrets in the tree.** Not in code, tests, fixtures, logs or example files. CI runs
   `gitleaks`; a hit fails the build.
3. **Every behaviour change needs a test or a note** explaining why a test is not possible yet.
4. **Check the platform first.** A change that touches the browser layer must pass the four
   questions in [docs/COMPLIANCE.md](docs/COMPLIANCE.md). Twitch is out of scope: its terms
   prohibit automated access of any kind.
5. **One issue per PR.** If you find adjacent work, open an issue instead of expanding scope.

## Finding work

| Label | Meaning |
| --- | --- |
| `good first issue` | Self-contained, expected under ~2 hours, reviewed within a week |
| `help wanted` | Maintainer is not planning to do it soon |
| `area/*` | Which part of the codebase |
| `type/*` | Feature, bug, research, docs, chore |
| `priority/p0` | Safety or data-loss issue; we stop and fix |

The backlog lives in [issues/backlog.md](issues/backlog.md). Issues are published from that file, so
you can read the whole plan without opening GitHub.

## Claiming an issue

Comment `/claim` on the issue. A maintainer assigns it to you within 48 hours. If there is no
response after a week you may take it anyway and say so in the PR.

Issues unclaimed for 21 days are returned to the pool.

## Local setup

```console
$ python -m venv .venv
$ .venv\Scripts\activate        # Windows
$ python -m pip install -e ".[dev]"
$ python -m consent_signup --dry-run
$ pytest -q
```

The prototype has no runtime dependencies outside the standard library. Browser automation
dependencies arrive with the M2 issues and will be optional extras.

## Pull requests

1. Branch from `main`: `git switch -c fix/15-bounded-waits`.
2. Reference the issue in the title: `Bounded waits (#15)`.
3. Fill the PR template. The checklist is not decorative.
4. Keep commits small and sign off with `git commit -s`.
5. CI must be green. A human reviews; nothing merges on a bot approval alone.

## Commit messages

```
area: short imperative summary (#issue)

Why this change exists, in one or two sentences. What was observed,
not what you think someone wants to hear.
```

## Review SLA

- First response: 7 days for `good first issue`, 3 days otherwise.
- If a PR goes stale for 30 days with no review from us, ping the issue; we will merge or close it
  with a reason rather than leave it hanging.

## Code of conduct

By participating you agree to [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
