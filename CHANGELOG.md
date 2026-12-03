# Changelog

All notable changes are recorded here. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versions follow [SemVer](https://semver.org/).

## [Unreleased]

### Added

- `consent_signup.state`: run state machine (`idle`, `running`, `paused`, `takeover`, `failed`,
  `done`) with guarded transitions, step tracking and JSON checkpoints (#2).
- Atomic checkpoint persistence: temp file, `fsync`, `os.replace`, owner-only permissions, and a
  failing-write test proving the previous checkpoint survives (#2).
- `consent_signup.redact`: redacting log filter for emails, OTPs, bearer tokens, `auth_token`
  cookies and API keys, applied on write and on read (#10).
- `consent_signup.events`: append-only redacted `events.jsonl` and a `Sensitive` wrapper that masks
  itself in `str()` and `repr()` (#10).
- `consent_signup.cli`: `--dry-run`, `--report`, `--json`, `--strict`, documented exit codes
  `0/1/2/3`, and `docs/CLI.md` (#19).
- Contributor scaffolding: issue templates, PR template, CODEOWNERS, CI, pre-commit, gitleaks.
- Documentation: `SPEC.md`, field notes from eleven audited repositories, four ADRs, safety,
  privacy, testing, CLI and roadmap documents.
- Backlog of 32 published issues across three milestones.

### Changed

- **CAPTCHA policy.** ADR-0005 supersedes ADR-0003: solving a challenge is allowed in an explicit,
  budgeted `auto` mode, with a version-pinned extension and a key in the vault. `manual` stays the
  default. `SAFETY.md`, `README.md`, `CONTRIBUTING.md`, `SPEC.md` §5 and the PR template now say
  "no hidden bypass" rather than "no bypass" (#33).

### Security

- Secret scanning (gitleaks) and `detect-private-key` run before every commit and in CI.

## [0.1.0] — unreleased

Prototype only. Nothing writes to a live signup page; `--dry-run` never launches a browser.
