# ADR-0001 — Record decisions as ADRs

- **Status:** accepted
- **Date:** 2026-12-03
- **Deciders:** maintainers

## Context

The repositories this project studied have no record of *why* anything is the way it is. A selector
matches Japanese label text; nobody knows if that was a choice or an accident. When the flow breaks
there is no way to tell which parts were load-bearing.

## Decision

Every decision that constrains future code gets a numbered file in `docs/adr/`, with context,
decision and consequences. A pull request that contradicts an accepted ADR must either update it or
add a new one that supersedes it.

ADRs are short. One page is the target; two is the ceiling.

## Consequences

- Reviewers can point at a document instead of re-arguing in a thread.
- New contributors can read the reasoning in order and see how the design moved.
- A superseded ADR stays in the tree with its status changed. History is not rewritten.
