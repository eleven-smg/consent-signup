# Onboarding

What happens **after** the code is verified. Every platform walks the new account through a
different set of optional screens, in a different order, with different wording. Skipping blindly
leaves a broken profile; clicking `Next` blindly can follow strangers or switch on notifications
the operator never wanted. Both are wrong, so each screen gets its own recorded decision.

The model lives in `consent_signup.onboarding`. It is offline: it decides what to do with a page,
it never opens one. The visible driver applies these decisions later (#6, #14).

## The sub-steps and their defaults

The order below is a **reading order**, not a click order. A prompt is recognised by its visible
words, never by its position.

| # | Sub-step | Default | What the tool does | Note |
| --- | --- | --- | --- | --- |
| 1 | `avatar` | `auto` | `fill` | filled from the profile; skipped when there is no picture |
| 2 | `bio` | `auto` | `fill` | filled from the profile; skipped when there is no bio |
| 3 | `topics` | `skip` | `skip` | the operator may choose interests; the tool never does |
| 4 | `follow` | `skip` | `nothing` | the operator selects; the tool never follows |
| 5 | `notifications` | `skip` | `decline` | declined with an explicit 'not now' |
| 6 | `app-download` | `skip` | `decline` | declined; always |
| 7 | `contact-sync` | `skip` | `decline` | declined; always |

`auto` is only ever available for `avatar` and `bio`, because they come from the operator's own
profile fields (#39). Asking for `auto` on any other sub-step is refused with
`E-ONBOARD-OPERATOR`. Asking for `auto` on a declined sub-step is refused with
`E-ONBOARD-DECLINED`.

## States and actions

Each sub-step has a **state** and, derived from it, an **action**:

| State | Meaning | Action |
| --- | --- | --- |
| `pending` | not decided yet | `nothing` |
| `auto` | the tool fills it from the profile | `fill`, or `skip` when there is nothing to fill |
| `skip` | the operator chose not to do it | `skip`, `decline` or `nothing` |
| `manual` | the operator does it by hand | `hand-over` |
| `done` | finished | `nothing` |

A **skip is a successful outcome**, not a failure. Marking a skipped sub-step done leaves it
skipped, because that is what happened.

Three invariants are enforced in code, not in prose:

- `follow` performs **no action** when the operator has not selected anyone. The tool never
  follows, likes, reposts or opts in on its own.
- `notifications`, `app-download` and `contact-sync` are **always declined**. No setting turns
  them into anything else.
- A `pending` sub-step cannot be marked `done`; decide it first.

## An unknown prompt is a pause

A page that matches no known marker raises `E-ONBOARD-UNKNOWN` and the run **pauses**. The tool
does not click the first button, does not guess, and does not retry. A page that matches two
different sub-steps raises `E-ONBOARD-AMBIGUOUS` and pauses for the same reason.

In the step map:

```console
> unknown Pick a username style for this account
The page is asking something this tool does not recognise. Paused; look at the page, then `remember skip`, `remember manual` or `remember done`.
> remember skip
remembered skip for 'pick a username style for this account' on x/en
```

`remember` stores a reusable rule for that **platform and locale**. The next time the same words
appear, the rule answers before the marker table is consulted. A rule is never `auto` and never
`pending`: an unknown prompt is decided by a person, once, and then remembered.

A rule keeps a short label, not a page. Text that looks like an address or a code is refused with
`E-ONBOARD-PRIVATE`, because a saved rule must never become a place a secret lives.

## Where the decisions are saved

Next to the run checkpoint, as `<checkpoint>.onboarding.json`:

```console
$ ls .runs
stepmap.json
stepmap.onboarding.json
```

The checkpoint keeps its own strict schema and never grows a second meaning. The decisions file
has its own schema (`1`), is written atomically and owner-readable only, and is loaded by
`StepMap.load_or_new`, so **a resumed run does not re-ask a decision already made**.

## Using it

From the terminal step map (`consent-signup --map`):

| Command | What it does |
| --- | --- |
| `onboard` | list the seven sub-steps, their states and their actions |
| `onboard defaults` | apply the defaults in the table above |
| `onboard avatar` | show one sub-step |
| `onboard avatar done` | record a decision |
| `onboard bio manual` | hand the bio to the operator |
| `unknown <prompt text>` | name the prompt, or pause with `E-ONBOARD-UNKNOWN` |
| `remember skip` | remember the answer for this platform and locale |
| `save` | write the checkpoint **and** the decisions |

The report lists what was completed and what was skipped:

```console
$ consent-signup --report .runs/stepmap.json
run        4e605ac6ff1b4dc491aee3218e04b290
state      paused
step       email
completed  -
history    2 transition(s)
  2026-12-06T18:53:38+00:00  idle -> running
  2026-12-06T18:53:38+00:00  running -> paused
onboarding 1 done, 5 skipped, 0 pending
  avatar         done     nothing   filled from the profile; skipped when there is no picture
  bio            manual   hand-over filled from the profile; skipped when there is no bio
  topics         skip     skip      the operator may choose interests; the tool never does
  follow         skip     nothing   the operator selects; the tool never follows
  notifications  skip     decline   declined with an explicit 'not now'
  app-download   skip     decline   declined; always
  contact-sync   skip     decline   declined; always
```

`--report --json` adds an `onboarding` object with the counts and the plan. `--onboarding PATH`
reads the decisions from somewhere other than the checkpoint's sibling. A corrupt decisions file
is refused, never half-read.

From Python:

```python
from consent_signup.onboarding import Onboarding

record = Onboarding(platform="x", locale="en")
record.apply_defaults()
print(record.action("follow"))  # Action.NOTHING
print(record.action("app-download"))  # Action.DECLINE
print(record.action("avatar", available=False))  # Action.SKIP
```

## What is not built yet

Recognising a prompt and deciding it are done and tested with fake pages. **Clicking** the decline
control on a real page is not: that needs the visible driver and the remaining selectors, tracked
in #6 and #14. Until then the operator presses the buttons and the tool keeps the record.

See [STEPMAP.md](STEPMAP.md) for the step-by-step run, [FAILURES.md](FAILURES.md) for
`E-ONBOARD-UNKNOWN`, and [TESTING.md](TESTING.md) for how the fake pages work.
