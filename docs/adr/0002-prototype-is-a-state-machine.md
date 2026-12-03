# ADR-0002 — The prototype is a state machine, a logger and a CLI

- **Status:** accepted
- **Date:** 2026-12-03
- **Deciders:** maintainers
- **Supersedes:** —

## Context

Eleven public "X account creator" repositories were read, line by line, before this project started.
Their features look complete and their behaviour is untestable. Typical failure modes:

- `time.sleep(9999)` in a live code path
- `WebDriverWait(driver, 20)` inside a `while True` with no exit
- a 300-second blind wait for a button class that changes on every deployment
- a false claim in the README ("no captcha needed") that hides a manual step

None of them can answer "what state is this run in" without looking at a screenshot.

## Decision

Ship the skeleton first, with no browser:

1. `consent_signup.state` — an explicit state machine with guarded transitions.
2. `consent_signup.redact` — a redacting log filter.
3. `consent_signup.cli` — a `--dry-run` that prints the step map and a synthetic walk.

Browser automation arrives only after the M1 specification issues close.

## Consequences

- A contributor can run the project on the first day, with no driver, no proxy and no account.
- The first pull requests are reviewable without a screen recording.
- The project cannot "demo" account creation for a while. That is the trade: a demo that cannot be
  tested is how the other eleven repos ended up unmaintained.
- `pyproject.toml` keeps `playwright` as an optional extra so the base install stays empty.
