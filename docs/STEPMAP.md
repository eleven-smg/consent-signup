# Terminal step map - the operator's control surface

The step map is the primary control surface, not a status display: the operator can see every step,
take one over, finish it by hand, and resume without the tool repeating or skipping work. This
version runs in the terminal and needs no browser, so the whole control loop is usable and tested
today. The visible email driver exists; the in-window map and its per-row buttons remain #6.

Open it with an optional checkpoint:

```console
$ consent-signup --map .runs/stepmap.json
consent-signup step map  run cf30  state idle
   #  step           status   note
   1  email          pending
   2  captcha        pending
   3  verify         pending
   4  birthday       pending
   5  signup         pending
   6  profile        pending
   7  notifications  pending
   8  review         pending
commands: start, done, takeover, handback, continue, resume, skip, enter <step>, stuck [code|reason], captcha [frame|container|page|timeout], solved, onboard [step [state]], unknown <prompt>, remember <state>, save, map, quit
```

If the checkpoint exists it resumes; otherwise it starts a fresh run. One command per line.

## A take-over, end to end

```console
started at email
email done; next captcha
take over captcha; the run will not move until you continue
continued past captcha; next verify
```

- `takeover` moves the run to `takeover` and leaves the row `waiting`. Automation does not move.
- `handback` returns to `running` at the **same** step, for when the operator only fixed part of it.
- `continue` marks the row done and resumes at the **next** step, for when the operator finished it.
  It never repeats the row the operator just completed and never skips one that has not run.
- `stuck <reason>` records the reason, shows the row as `stuck` and hands it to the operator. A
  stuck row never retries in a loop. `stuck E-CHALLENGE-PRESENT` takes the plain sentence from
  the failure taxonomy in [FAILURES.md](FAILURES.md).

## A CAPTCHA pause survives a restart (#5)

At the `captcha` row, `captcha frame`, `captcha container`, `captcha page` or `captcha timeout`
records the detector's signal and moves the run to `paused`. A timeout adds a reminder to confirm
the visible page by eye. The map shows the reason, a link explaining CAPTCHA, and the persistent
control:

```console
captcha paused: the wait ended without a known clear page; look for a challenge and confirm by eye
What is a CAPTCHA? https://en.wikipedia.org/wiki/CAPTCHA
`solved` = I've solved it — continue
the last signal was a timeout; confirm the page is clear by eye
```

Type `solved` only after the visible page is clear. It marks `captcha` done and resumes at
`signup`. Plain `resume` and `enter <step>` both refuse to bypass this control.

The reason lives in `<checkpoint>.captcha.json`. It is written before the pausing checkpoint and
removed after the resuming one, so a hard stop cannot turn a detected challenge into a clear page.
`consent-signup --report CHECKPOINT` prints the saved reason and source; `--json` includes a
`captcha` object. The checkpoint schema itself is unchanged.

## Commands

| Command | Effect |
| --- | --- |
| `start` | `idle -> running` at the first step |
| `done` | complete the active step and move on |
| `takeover` | hand the active row to the operator |
| `handback` | return to `running` at the same step |
| `continue` | after a take-over: mark the row done and resume at the next step |
| `resume` | leave `paused` at the same step |
| `skip` | move on without marking the step done; the row shows `skipped` |
| `enter <step>` | begin at any step; earlier rows show `skipped`, the entry is in the history |
| `stuck [code|reason]` | mark the row `stuck` with a reason or a failure code, and take over |
| `captcha [source]` | pause at `captcha` with a `frame`, `container`, `page` or `timeout` reason |
| `solved` | the **I've solved it — continue** control: complete `captcha` and resume at `signup` |
| `save [path]` | write the checkpoint now |
| `map` | reprint the table |
| `quit` | pause a live run, save, exit |

`help` prints the same list. An unknown command changes nothing.

## Rows

Rows are derived from `Run`, never kept in a second copy:

| Row | Meaning |
| --- | --- |
| `pending` | not reached |
| `active` | the current step, and the run is moving |
| `waiting` | the current step, and the operator has it (take-over or paused) |
| `done` | in `Run.completed` |
| `skipped` | before the current step but not completed |
| `stuck` | the operator marked it, with the reason shown |

Because a skip is derived from position and `completed`, a reloaded checkpoint shows the same
skipped rows without storing a second list.

## Closing and resuming

`quit` and end-of-input both pause a live run and write the checkpoint:

```console
paused at signup; saved .runs/stepmap.json
```

Reopening with the same path resumes at that step. A finished run reloads as `done` and prints
`finished`. Closing the terminal never kills a run silently.

## The same map in a window

```console
$ consent-signup --map-window
```

A small Tk window shows the same eight rows from `STEPS`, the buttons the selected row offers, and a
transcript of what happened. It is a shell over `stepview.StepView`, which is a shell over `StepMap`:
no rule is implemented twice.

- **Only the selected row is actionable.** A click cannot act on a row you were not looking at. The
  selection follows the run, so after `continue` the next row's buttons are the ones on screen.
- **Buttons match the state.** An active row offers **Take over** and **Skip**; after a take-over it
  offers **Hand back** and **Continue** (not `skip`, which the map would refuse); a paused row offers
  **Resume**; a CAPTCHA pause offers **I've solved it — continue**; a pending row offers **Go to
  step**. Global buttons are **Start**, **Save checkpoint** and **Close and pause**.
- **Keyboard alone is enough.** Arrows, Tab and Shift-Tab move the selection, Home and End jump,
  Enter presses the row's first button, `t`/`h`/`c`/`s` are the terminal words, Escape closes.
- **Closing pauses and saves**, through the same `finish()` the terminal's `quit` calls. It never
  kills a run silently.
- **No display, no problem.** Asking for a window where Tk or a display is missing exits `3` with
  `E-UI-NO-TOOLKIT` and points at `--map`. Tkinter is imported only inside `open_window`, which a
  test proves by importing the module in a subprocess and checking `tkinter` is absent.

A real transcript of the window being driven (open, Start, Take over, Enter to hand back, close) is
in [tour/window-transcript.txt](tour/window-transcript.txt).

### Minimise, restore and the live view

**Minimise** iconifies the window and the run keeps going; **Restore** brings the same window back.
Neither creates a browser or a run, and neither pauses anything: minimised is not hidden.

`attach_live_view(provider)` adds a thumbnail that updates once a second. The provider returns a
`Frame` (PNG bytes and the input rectangles); `liveview.redact_frame` paints those rectangles solid
**before** downscaling, so the window never holds an unredacted picture of a password or a code. The
poll runs on the shared clock, a broken provider shows "live view unavailable" instead of stopping
the run, and closing the window stops the feed. Missing Pillow is `E-LIVEVIEW-NO-IMAGING`.

The browser feed that will supply real frames is not wired yet, so nothing is claimed about a live
page. The component is tested against fixture images, including a pixel read of the image the window
is actually holding.

## What it does not do

- No browser, no page, no selector. It moves the run state machine only.
- No credentials, codes or cookies. The checkpoint holds the run id, state, step, completed list
  and history.
- No automatic retry through a take-over or a stuck row.
- No screen recording. The window keeps a transcript; capturing video is not built.
- The window is not yet wired to the live browser driver, so it drives the run state, not a page.

## Tests

```console
$ pytest tests/test_stepmap.py -q
19 passed
$ pytest tests/test_stepview.py tests/test_stepwindow.py -q
42 passed
$ pytest tests/test_liveview.py -q
14 passed
```

The suite covers rows from `STEPS`, start, a full walk, take-over/handback, `continue` at a middle
and the last step, skip, enter and its guards, stuck, save/reload with derived skips, EOF and `quit`
pausing, a finished run reloading as done, unknown commands, and the console transcript.
`tests/test_stepview.py` covers the window's decisions without a display: which buttons a row offers
in each state, that only the selected row is actionable, that the selection follows the run, keyboard
navigation, and close pausing exactly once. `tests/test_stepwindow.py` builds the **real Tk widgets**
(withdrawn, so nothing flashes on screen) and clicks them: all eight steps drawn, a take-over click, the
buttons following the run, keyboard events, the transcript, and the close handler saving a `paused`
checkpoint before the widgets are destroyed. Those tests skip where there is no Tk or no display.
`tests/test_captcha.py` adds the CAPTCHA pause, the reason surviving restart, the hard-stop sidecar
case, the `solved` transition, the `resume` refusal and `--report` output.
