# One-time codes

A code is not a string. It is a value with a receipt time, a lifetime, a source and one use. Most
of the bugs in this area come from treating it as a string: sleep a fixed number of seconds, read
whatever is newest, retype it, and hope. That works until a code arrives late, or an old message is
still the newest, or the form accepts it and a retry sends it again.

This page describes `consent_signup.otp`, which is shipped and tested offline. The IMAP reader that
feeds it is [#17](https://github.com/eleven-smg/consent-signup/issues/17); the live form fill that
consumes it is part of the browser layer ([#6](https://github.com/eleven-smg/consent-signup/issues/6),
[#14](https://github.com/eleven-smg/consent-signup/issues/14)).

## What a code carries

| Field | Meaning |
| --- | --- |
| `value` | 4 to 8 digits. Never appears in `repr`, `str`, a log line or an event |
| `received_at` | when the message arrived, timezone-aware UTC |
| `expires_at` | `received_at` plus a lifetime; ten minutes by default |
| `source` | which reader found it, for the record, never the address |
| `consumed` | true after the one read the form is allowed |

`Code.fresh(now)` is true only while the code is unused **and** inside its window.
`Code.mask` is the fixed string `••••••`; the length of a code is not leaked either.

## Reading it exactly once

```python
value = code.consume()  # the only way to get the digits
value = code.consume()  # raises CodeConsumed, code E-OTP-CONSUMED
```

The second read is refused on purpose. A retry loop that re-sends a code the form already accepted
looks like a wrong code to the site and is a common way to get an account flagged.

## Four different problems, four different codes

| Situation | Code | What the operator is told |
| --- | --- | --- |
| The code arrived after its window closed | `E-OTP-EXPIRED` | ask the site for a new code |
| The site rejected a code that was still fresh | `E-OTP-INVALID` | check the newest message and try again |
| No code arrived inside the bounds | `E-OTP-TIMEOUT` | ask the site to send one again |
| The same code was read twice | `E-OTP-CONSUMED` | wait for a new one; an old one cannot be reused |

Expired and invalid are deliberately separate. "Wrong code" sends the operator to the wrong place:
the code was right, it was late. The generated table is in [FAILURES.md](FAILURES.md).

## The three bounds

`wait_for_code` takes all three and stops at whichever comes first:

```python
from consent_signup.clock import SystemClock
from consent_signup.otp import wait_for_code

code = wait_for_code(
    mailbox.codes_since,  # fetch(since) -> sequence of Code
    since=step_started_at,  # codes older than the step are ignored
    clock=SystemClock(),
    interval=2.0,  # seconds between looks
    timeout=120.0,  # total seconds
    attempts=60,  # total looks
)
```

- The first look is immediate. A code that is already waiting is returned with no sleep at all.
- `since` is the step's start time. A code from the previous step cannot be mistaken for this one.
- The bound that ends the wait is named in the error, with the number of looks it made.

Every test uses `FakeClock`, so "gives up after 120 seconds" is asserted in milliseconds and no test
sleeps. `FakeClock` lives in the package (`consent_signup.clock`) because the mailbox and the browser
layer need the same one.

## Finding the code in a message

`extract_code(subject_or_body)` strips HTML tags and looks for 4–8 digit runs that are not part of a
longer number. A bare four-digit number is ambiguous — a year, a price and a code look the same — so
the candidate **closest to a hint word** wins:

- hints: `code`, `otp`, `passcode`, `verification`, `verify`, `confirm`, `sign in`, `log in`,
  `security`;
- a bare year (`1900`–`2099`) is never chosen as a fallback;
- no number at all returns `None`, which is a normal answer.

## Resending is an operator action

`wait_for_code` never asks the site to resend. A resend is a separate, visible decision: the
operator clicks it, or the run pauses and says the code never came. Automatic resends are how a
signup turns into a rate-limit block.

## What is not built yet

- The IMAP reader that lists messages and turns them into `Code` objects (#17).
- The alias-aware reader that matches a code to the exact plus-alias used (#27).
- Filling the form and handling the site's rejection of a code (#6, #14).

The offline half is real: `extract_code`, the lifetime model, the single read and the bounded poll
are tested today. See [TESTING.md](TESTING.md) for how they are tested without a mailbox.
