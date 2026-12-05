# Consent

`SPEC.md` section 4 says a step may only run when the operator pressed its action in the last 120
seconds, the run is `running`, and the step map shows the step as active. This page makes the first
condition precise. The code is `src/consent_signup/consent.py`; the tests are
`tests/test_consent.py` and two cases in `tests/test_state.py`.

## One action, one step, one use

An **action** is a single, short-lived, single-use permission to make one move on one step of one
run. It is not a mode, a setting or a session. It cannot be reused, copied to the next step or
carried into another run.

| Question | Answer |
| --- | --- |
| What produces an action? | A pointer press on the row's own button in the window, a typed command in the terminal map, or a local call to the run's own process. Nothing else. |
| What does **not** produce one? | A page event, a keystroke in the page, a scroll, a screenshot, a timer, a retry, an email, a webhook, or the presence of a challenge. |
| What identifies it? | A random token, bound to the run id, the step id and the kind of move, issued when the prompt appears. |
| How long is it valid? | 120 seconds from issue, and only until it is used once. |
| Why 120 and not 30 or 600? | Long enough to read the page and decide, short enough that walking away for a coffee invalidates it. It is the number `SPEC.md` already names, so code and spec agree. |
| When is it spent? | On the first settlement, whether allowed or declined. A second settlement is `E-CONSENT-REPLAYED`. |
| Where is it recorded? | In the gate's history as a redacted row: granted, code, step, kind, time. No token, no page text, no address. |

The kinds are fixed: `continue`, `takeover`, `submit`, `skip`. A confirmation for `skip` never
authorises a `submit`, because the kind is part of what the operator agreed to.

## The five rules, with a reason each

1. **The prompt issues the action, not the click.** The token exists before the operator reaches for
   the mouse, so a click cannot be invented by anything that is not the gate.
   *Reason: an action that can be created after the fact is not a gate.*
2. **An action is bound to one run, one step and one kind.** Using it anywhere else is
   `E-CONSENT-MISMATCH`.
   *Reason: this is what stops "Continue" on the email step from submitting the signup form.*
3. **An action is spent on first use.** A second attempt is `E-CONSENT-REPLAYED`.
   *Reason: a replayable confirmation is a free pass for every later step.*
4. **A stale action never grants.** After 120 seconds the answer is `E-CONSENT-STALE`, and the run
   does not move.
   *Reason: consent to a page you are no longer looking at is not consent.*
5. **Losing focus invalidates everything outstanding.** A blur bumps an epoch; an action from before
   the blur is `E-CONSENT-UNFOCUSED` even after the window regains focus.
   *Reason: a click already in flight when the operator looked away must not land on their behalf.*

## What happens when the operator walks away

Nothing moves. The action expires, the run stays on the same step, and the map shows the row as
`waiting` with the sentence "The confirmation you were asked for has timed out." When the operator
comes back, they confirm again and the run resumes at the same step, not the next one.

There is no retry loop and no background attempt. The gate returns a refusal to its caller; it never
tries again by itself.

## Declined and timed out are different rows

A refusal is stored, not inferred from silence.

| What happened | Code | Recorded as |
| --- | --- | --- |
| The operator pressed "No" | `E-CONSENT-DECLINED` | a decline, with a timestamp |
| The operator was not there | `E-CONSENT-STALE` | an expiry, with how late the attempt was |
| No action was ever issued | `E-CONSENT-REQUIRED` | a missing action |
| The window had no focus | `E-CONSENT-UNFOCUSED` | an ignored action |
| The token was never issued | `E-CONSENT-UNKNOWN` | a forged or foreign action |
| The action belonged elsewhere | `E-CONSENT-MISMATCH` | a step or run mismatch |
| The action was already used | `E-CONSENT-REPLAYED` | a replay |

`gate.declined()` and `gate.expired()` read the two buckets separately, so a report can say "the
operator declined twice" instead of "two timeouts". Every code is in
[FAILURES.md](FAILURES.md) with one plain sentence and exactly one run state.

## What the assistant refuses to do

Three behaviours are not configurable, not a setting, and not a future feature:

1. **Treat an event as consent.** A page load, a challenge appearing, a form becoming valid or a
   timer running out never authorises a step.
2. **Reuse one confirmation for two moves.** Not for the next step, not after a pause, not after a
   restart.
3. **Keep going while nobody is watching.** No headless run, no hidden tab, no "confirm all" button
   that settles several steps at once.

Two more follow from the same rules: it will not accept an action issued by another run, and it will
not resume a declined step without a fresh action.

## Worked example

```python
from consent_signup.consent import ActionKind, ConsentGate
from consent_signup.state import Run

run = Run()
run.start()  # running, step "email"

gate = ConsentGate()
action = gate.ask(run=run, step="email", kind=ActionKind.CONTINUE)

outcome = gate.confirm(action, run=run, step="email", kind=ActionKind.CONTINUE)
print(outcome.granted)  # True
print(outcome.message)  # Confirmed.

again = gate.confirm(action, run=run, step="email", kind=ActionKind.CONTINUE)
print(again.code)  # E-CONSENT-REPLAYED
```

A caller that wants an exception instead of an outcome uses `gate.require(...)`, which raises
`ConsentError` carrying the same `Outcome`.

## Why this is not in the window yet

The gate is the primitive; the window that draws the button and calls `ask()` needs the browser
driver from #6/#14. The terminal step map already asks the same question in words, and the gate is
tested against the same refusal paths, so the visible surface plugs into a settled contract rather
than inventing one.
