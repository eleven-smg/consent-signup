# Changelog

All notable changes are recorded here. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versions follow [SemVer](https://semver.org/).

## [Unreleased]

### Added

- `consent_signup.state`: run state machine (`idle`, `running`, `paused`, `takeover`, `failed`,
  `done`) with guarded transitions, step tracking and JSON checkpoints (#2).
- `consent_signup.redact`: redacting log filter for emails, OTPs, bearer tokens, `auth_token`
  cookies and API keys (#10).
- `consent_signup.cli`: `--dry-run` step map and `--report` for checkpoints (#19, partial).
- Contributor scaffolding: issue templates, PR template, CODEOWNERS, CI, pre-commit, gitleaks.
- Documentation: `SPEC.md`, field notes from eleven audited repositories, three ADRs, safety,
  privacy, testing and roadmap documents.
- Backlog of 22 published issues across three milestones.

### Changed

- Nothing yet; first release.

### Security

- Secret scanning (gitleaks) and `detect-private-key` run before every commit and in CI.

## [0.1.0] — unreleased

Prototype only. Nothing writes to a live signup page; `--dry-run` never launches a browser.
