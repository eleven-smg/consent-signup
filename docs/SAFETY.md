# Safety

This document is the boundary of the project. A pull request that crosses one of these lines is
closed, with a link here. Nothing in the list is negotiable for convenience.

## What this tool is for

One consenting adult, operating their own account, with the assistant doing the tedious typing
while they watch. The assistant may be faster than a person. It is never faster than a person's
ability to stop it.

## Hard limits

| Limit | Reason |
| --- | --- |
| **Headed browser only.** No `--headless`, no off-screen window, no hidden tab. | If the operator cannot see it, they cannot consent to it. |
| **No CAPTCHA solving services.** No 2Captcha, Capsolver, YesCaptcha, NopeCHA, Anti-Captcha, or token injection. | A challenge is the platform asking for a human. Paying someone else to answer is a bypass, not a feature. |
| **No bulk creation.** One run, one account, one operator. | Bulk is the difference between an assistant and a farm. |
| **No proxy rotation for ban evasion.** A single user-configured proxy is allowed for network reasons; rotating pools are not. | Rotation exists to defeat a block. There is no other reason to rotate. |
| **No phone-number providers.** A number the operator owns may be typed in; it may not be rented. | Rented numbers exist to defeat verification. |
| **No credential exfiltration.** Logs, checkpoints, exports and error reports are redacted. | Committing a credential turns a bug into an incident. |
| **No operating someone else's account.** | Consent is per person, not per account. |

## What the assistant may do

- Read the page, find fields by semantic attributes, and report what it found.
- Type into a field **after** the operator activates that step.
- Poll an inbox the operator connected, for a bounded time, for a code.
- Pause, hand over control, and resume where it stopped.
- Refuse to continue when it is unsure, and say why.

## Terms of service

Automating a signup flow may violate a platform's terms. That is a decision for the operator, made
with their eyes open, about their own account. This project does not hide the risk and does not
claim that "it works" means "it is allowed".

If a platform asks the operator to stop, the assistant stops. There is no retry-until-allowed path
in the code, and adding one is a `priority/p0` defect.

## Reporting a safety problem

A way to make the assistant act without a consent gate, hide its browser, or send a credential
anywhere is a security report. See [SECURITY.md](../SECURITY.md). Do not open a public issue.
