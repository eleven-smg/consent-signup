# ADR-0003 — The human is the CAPTCHA solver

- **Status:** superseded by [ADR-0005](0005-captcha-solving-extension.md)
- **Date:** 2026-12-03
- **Deciders:** maintainers

> **Superseded 2026-12-03.** The requirement changed: the tool must be able to clear a challenge
> without a human standing at that exact step. ADR-0005 keeps the parts of this decision that still
> hold (visible browser, operator consent, no hidden solving) and adds an explicit, budgeted,
> recorded `auto` mode. This file is kept for the reasoning, not the rule.

## Context

Every audited repository treats a challenge as an obstacle to outsource:

| Repo | Approach | Result |
| --- | --- | --- |
| Hassan | 2Captcha MV3 extension | incompatible with its own `headless = True` |
| ozguryilmaz07 | Capsolver/YesCaptcha FunCaptcha task | works, costs money per account |
| MatrixTM | 2Captcha or AnyCaptcha, token injected via `postMessage` | works until the frame id changes |
| Skuxblan | NopeCHA CRX downloaded at runtime | works, executes third-party code on every start |
| Rasukarusan, toxtli, Twitch | nothing | stalls, or asks the human with no UI |

Outsourcing also means the token is produced by a service that sees the challenge, and the code
carries an API key.

## Decision

The assistant detects the challenge, brings it into view, explains what is being asked, waits for
the operator, and continues on an explicit action. No solver service, no token injection, no
retry-until-challenge-disappears loop.

## Detection

The current, binding detection contract is in [ADR-0005 — Detection](0005-captcha-solving-extension.md#detection).
It preserves this decision's fail-safe rule: a challenge frame, a visible container and a page
indicator are checked before a bounded timeout, and an unrecognised page is never treated as clear.
ADR-0005 adds the separately authorised `auto` mode; it does not weaken detection or operator
visibility.

## UI

The current, binding blocked-step contract is in [ADR-0005 — UI](0005-captcha-solving-extension.md#ui).
The operator sees which step is blocked, a short explanation and a persistent **I've solved it —
continue** control. The run is `paused` at `captcha`, and the reason survives a restart beside the
checkpoint.

## Consequences

- Runs are slower and need a human present. That is the product, not a limitation.
- No captcha API key to leak — one fewer secret in the tree.
- A run cannot continue past a challenge while the operator is away. The state machine records
  `paused` with `step: captcha`, so the operator knows exactly where it stopped.
- Detection still has to work across variants; see issue #12 and the fixture policy in
  [../TESTING.md](../TESTING.md).
