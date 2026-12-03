# Security policy

## Supported versions

Nothing has been released. The `main` branch is the only supported version.

## Reporting a vulnerability

Use GitHub's private advisory form:
**Security → Advisories → Report a vulnerability**.

Do not open a public issue for:

- a way to make the assistant act without a consent gate,
- a way to make a log, checkpoint or export contain a credential,
- a path that writes to a location outside the run directory,
- a dependency that executes code fetched at runtime.

Include: the version or commit, a minimal reproduction, and what an attacker gains. If the report
involves a live credential you found in the wild, redact it and tell us where it came from instead
of pasting it.

**Response times:** acknowledgement within 72 hours; triage within 7 days; a fix or mitigation plan
within 30 days for anything rated high.

## What we will not treat as a vulnerability

- "Automation is against X's Terms of Service." That is a policy question, documented in
  [docs/SAFETY.md](docs/SAFETY.md), not a code vulnerability.
- Detection by the platform. The assistant is visible by design.
- Reports that require the operator to hand over their own credentials first.

## Handling secrets found in the repository

If a commit contains a credential:

1. Treat it as already leaked — rotate it immediately, before anything else.
2. Report it privately so the history can be rewritten.
3. Do not open a PR that merely deletes the line; the history still contains it.

## Our own history

`gitleaks` runs on every push and pull request. Releases are tagged from a branch that has passed a
full-history scan.
