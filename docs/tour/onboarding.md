# Five-minute tour

A guided walkthrough of everything that runs today. No browser opens, no account is created, and no
file outside the paths you make is touched.

Run the commands from the repository root.

---

## 1. Install

```console
$ python -m pip install -e ".[dev]"
```

Expected: pip finishes with `Successfully installed consent-signup-0.1.0`.

No Python on the machine? Use the container instead; it has the package, the dev tools and
Chromium already installed:

```console
$ docker build -f .devcontainer/Dockerfile -t consent-signup:dev .
$ docker run --rm consent-signup:dev
```

Expected: the image builds, then the suite runs inside it and ends with a green `pytest` summary and
no failures. In GitHub Codespaces, **Code -> Codespaces -> Create codespace on main** does the same
build for you, and every later step in this tour works in its terminal. The image is pinned by
digest and a CI job builds and tests it on every pull request.

Check it:

```console
$ consent-signup --version
consent-signup 0.1.0
```

---

## 2. See the step map without touching anything

```console
$ consent-signup --dry-run
```

Expected: the eight steps `email -> captcha -> verify -> birthday -> signup -> profile -> notifications -> review`, a synthetic walk
that ends in `done`, and the line `no browser will be launched`.

This is the contract the future UI renders. If a step is renamed, this output and the tests change
together.

---

## 3. Make an email queue

`data/emails.txt` is yours. The tool reads it and never writes to it.

```console
$ python -c "from pathlib import Path; Path('data').mkdir(exist_ok=True); Path('data/emails.txt').write_text('devine+x01@gmail.com\ndevine+x02@gmail.com\n', encoding='utf-8')"
```

Look at the queue:

```console
$ consent-signup --vault data/emails.txt
vault      data/emails.txt
available  2
reserved   0
used       0
failed     0
  available d*********@gmail.com
  available d*********@gmail.com
```

Expected: two `available` rows, local parts masked. Nothing was reserved by looking.

---

## 4. Reserve an address and watch the state file

```console
$ python -c "from consent_signup.vault import EmailVault; v=EmailVault('data/emails.txt'); print(v.reserve('devine+x01@gmail.com', account='demo'))"
```

Expected: an `Entry` with `status='reserved'`. A `data/emails.state.json` file now exists, owner-only,
with a `reserved_until` ten minutes ahead.

Ask the queue again:

```console
$ consent-signup --vault data/emails.txt
available  1
reserved   1
```

The reservation expires on its own, so a crashed run does not burn the address.

---

## 5. Generate an alias when the list runs out

```console
$ python -c "from consent_signup.vault import EmailVault; v=EmailVault('data/emails.txt'); print(v.next_address_or_generate('devine@gmail.com'))"
```

Expected: a fresh spelling such as `d.evine+x0003@gmail.com`, added to the state file with
`"source": "generated"`. It is never a spelling the vault already knows.

---

## 6. Write and read a checkpoint

```console
$ python -c "from consent_signup.state import Run; r=Run(); r.start(); r.advance(); r.save('.runs/demo/checkpoint.json'); print(r.run_id)"
```

Expected: a UUID. The file is written atomically; a second save cannot corrupt the first.

```console
$ consent-signup --report .runs/demo/checkpoint.json
run        <the uuid>
state      running
step       captcha
completed  email
history    1 transition(s)
  2026-12-04T...  idle -> running
```

Try a stricter read:

```console
$ consent-signup --report .runs/demo/checkpoint.json --strict
```

Expected: the same output. Add a made-up field to the JSON and `--strict` refuses it with exit code
`3`; without `--strict` the field is ignored.

---

## 7. See redaction do its job

```console
$ python -c "from consent_signup.redact import redact; print(redact('code 483920 for devine+x01@gmail.com'))"
```

Expected:

```text
code [redacted] for [redacted]
```

The same filter is attached to every log sink, not just this call.

---

## 8. Record an account and reveal its password

The account record is append-only. The password itself goes to the OS keyring; the record stores a
reference.

```console
$ python -c "from consent_signup.accounts import AccountStore; s=AccountStore('data/accounts.jsonl'); a=s.append_create(platform='x', username='devine_x', email='devine@gmail.com', alias_used='devine+x01@gmail.com', password_ref='consent-signup/accounts/demo/password', password_source='generated'); print(a.account_id)"
```

Expected: a UUID. Now look at it:

```console
$ consent-signup --accounts
accounts   data/accounts.jsonl
count      1
  <id>  x        devine_x             d*********@gmail.com           confirmed  health - stage 0
```

The address is masked and no password is printed. Export without secrets:

```console
$ consent-signup --accounts --export "$HOME/accounts.csv"
exported 1 account(s) to /home/you/accounts.csv
```

`--with-secrets` would refuse to write inside the repository with `E-ACCOUNT-EXPORT-INSIDE-REPO`.

---

## 9. Fill a password pool

```console
$ python -c "from pathlib import Path; Path('data/passwords.txt').write_text('alpha-example-1\nbravo-example-2\ncharlie-example-3\n', encoding='utf-8')"
$ python -c "from consent_signup.passwords import PasswordPool; p=PasswordPool('data/passwords.txt'); print([p.next_password()[1] for _ in range(4)])"
```

Expected: four source labels. The first three are `pool:<index>`; the fourth starts a new round and
may be `pool:<index>` or `pool-reused:<index>`. The pool file is byte-identical afterwards; the state
file records indices and counts, never the passwords.

`--reveal <account_id>` prints one password only after you type the account's username. A missing
keyring refuses with `E-VAULT-NO-KEYRING`, as specified in `docs/VAULTS.md`.

---

## 10. Build a username queue

```console
$ python -c "from pathlib import Path; Path('data/usernames.txt').write_text('devine\ndevine_x\n', encoding='utf-8')"
$ python -c "from consent_signup.usernames import UsernameVault; v=UsernameVault('data/usernames.txt'); print(v.next_username()); v.mark_taken('devine'); print(v.next_username())"
```

Expected: `devine`, then `devine_x`. Look at the queue:

```console
$ consent-signup --usernames data/usernames.txt
vault      data/usernames.txt
cursor     devine
available  1
taken      1
used       0
failed     0
invalid    0
  taken     devine
  available devine_x
```

The cursor is the last attempted **name**, not a line number, so deleting a line cannot shift a
status onto the wrong entry. When the list is empty, `UsernameGenerator('devine')` builds candidates
in order and raises `E-VAULT-USERNAME-EXHAUSTED` after its attempt bound.

---

## 11. Preview a local profile

No image API, no real person. The same seed always produces the same profile:

```console
$ consent-signup --profile-preview account-1 --data-dir data
seed        9f1f3ad68a46400487ccc38709dbd978
display     Example Person
birthdate   1999-04-12  (age 27)
bio         Hiking most days. Learning in public.
avatar      data/avatars/me.png
skipped     -
```

With no `data/names.txt`, it still works from a small built-in list. `--json` prints the same object
plus `age`, and the command writes nothing. An avatar must be a local PNG, JPEG, WebP or GIF of at
least 200×200; SVG is refused. See `docs/PROFILES.md`.

---

## 12. Pin accounts to a proxy pool

```console
$ python -c "from pathlib import Path; Path('data/proxies.txt').write_text('http://127.0.0.1:8001\nhttp://127.0.0.1:8002\n', encoding='utf-8')"
$ python -c "from consent_signup.egress import plan; a=plan('proxy', ['a','b','c','d'], proxies_file='data/proxies.txt'); print(a.share, a.assignments)"
1 {'a': 'http://127.0.0.1:8001', 'b': 'http://127.0.0.1:8001', 'c': 'http://127.0.0.1:8002', 'd': 'http://127.0.0.1:8002'}
```

Four accounts over two proxies is two each, and the plan is saved to `data/egress.state.json`.
Look at it without credentials:

```console
$ consent-signup --egress
state      data/egress.state.json
mode       proxy
proxies    2
share      2
dropped    0
  a          http://127.0.0.1:8001
  ...
```

A dead proxy is dropped before allocation, and one that dies mid-account pauses with
`E-EGRESS-LOST` instead of hopping. `direct` mode never opens the file. See `docs/EGRESS.md`.

Before the first step, `consent_signup.egress_health` proves the route the operator chose: a
direct probe, a proxy probe compared with the direct exit IP, or a check that a VPN tunnel
interface is up. A proxy that silently falls back to the direct route is refused with
`E-EGRESS-DOWN`; no tunnel is `E-NETWORK-NO-TUNNEL`. The route is fixed for the run, and the
checkpoint keeps the mode, endpoint label, exit IP and country - never a password.

```console
$ consent-signup --egress-check config.json
mode       direct
endpoint   direct
exit_ip    203.0.113.7
country    NG
```

One request to a neutral endpoint, then the answer. Exit `0` proven, `3` refused, `2` config
error. The password comes from the keyring by its `password_ref`, never from the file.

A dead route is refused, not retried:

```console
$ consent-signup --egress-check dead-proxy.json
E-EGRESS-DOWN: http://127.0.0.1:1 did not answer the probe: URLError
```

`vpn` mode is the weakest: it proves a tunnel interface is up and traffic flows, prints the
matched interface, and says it cannot prove the traffic uses that interface.

---

## 12b. Pick the mailbox or mailboxes for this session

The operator lists every Gmail inbox they own in `data/mailboxes.txt` (`label=address` or just
`address`). At session start they pick which inboxes to use and which alias trick:

```console
$ consent-signup --mailboxes-file data/mailboxes.txt --mail-pick all --alias-trick dot
session mail plan: 4 inbox(es), trick dot
  1. erickeatontk@gmail.com  erickeatontk@gmail.com  (2047 dot aliases)
  2. winfreyroy30@gmail.com  winfreyroy30@gmail.com  (2047 dot aliases)
  3. breninsteve@gmail.com  breninsteve@gmail.com  (1023 dot aliases)
  4. russellwilsonson124@gmail.com  russellwilsonson124@gmail.com  (0 dot aliases)
saved data/mailplan.json
```

**Tricks:**
- `dot` (default): Gmail ignores dots; a dotted address looks ordinary.
- `plus`: Explicit tags like `+shop`; useful when dots run out.
- `both`: Dots first, then plus tags.

The plan is saved to `data/mailplan.json`. Each inbox has its own app password in the keyring
(`consent-signup/mailbox:<identity>`). The old shared entry `consent-signup/mailbox` is the
fallback.

```console
$ consent-signup --mail-plan
```

Shows the saved plan with alias capacities.

---

## 13. Check the two opt-in extras

2FA and notifications are both off until you turn them on, and both refuse rather than fall back to
plaintext.

```console
$ python -c "from consent_signup.totp import Enroller; print(Enroller('demo').record())"
{'twofa': 'off', 'totp_ref': ''}

$ python -c "from consent_signup.notify import Credentials, NotificationEvent, Notifier; print(Notifier(Credentials(mode='off')).deliver(NotificationEvent('started', 'demo', step='email')))"
Delivery(ok=True, status='off', attempts=0, detail='')

$ python -c "from consent_signup.notify import NotificationEvent, render_text; print(render_text(NotificationEvent('failed', 'demo', step='verify', status='E-STEP-FAILED', count=3, username='devine')))"
Run demo failed at verify (E-STEP-FAILED); 3 account(s) handled. Username d***e.
```

`off` opens no socket, and the message is masked and redacted before it would ever be sent. See
`docs/VAULTS.md` and `docs/NOTIFICATIONS.md`.

---

## 14. Export a run for review

Write a small run, then export it:

```console
$ python -c "from consent_signup.events import EventLog; log=EventLog('.runs/demo/events.jsonl'); log.write('started', step='email'); log.write('advanced', state='running')"
$ consent-signup export demo
exported 2 event(s) to .runs\demo\export.jsonl
read it before sharing: redaction is defence in depth, not a guarantee
```

Every line is redacted and then re-scanned; if anything credential-shaped survived, the command
exits `3` with `E-EXPORT-RESCAN` and writes no file. `--since` and `--step` filter the output.

---

## 15. Plan a warm-up budget

Warm-up is a budget, not a script. This command opens no browser:

```console
$ consent-warmup plan --days 3 --seed 2
warm-up plan: 3 day(s), 1 account(s), steady
timezone Africa/Lagos  active 09:00-22:00  seed 2
ceilings: 20 follows, 50 likes, 75 actions/day

day  follows  likes  total  browse  slots
  1        4     10     14    21m  09:13, 15:15
  2       12     30     42    60m  09:15, 11:33, 14:20, 16:29, 19:26
  3       20     50     70    60m  09:48, 11:23, 13:48, 15:12, 17:47, 19:20
```

Day 1 is 20% of the ceiling and no day goes above 20 follows, 50 likes or 75 actions. Ask for 21
follows and it refuses with `E-WARMUP-LIMIT` instead of clipping the plan. Save it with
`--out plan.json`, reprint it with `consent-warmup show plan.json`.

The runner core can show the next slot and the remaining budget without touching an account:

```console
$ consent-warmup plan --days 3 --seed 2 --out plan.json
wrote plan.json

$ consent-warmup run --plan plan.json --account demo --dry-run
account demo  day 1/3  next slot 09:13
remaining follows 4  likes 10  actions 14
```

`--dry-run` writes no state and opens no browser. A live `run` refuses until the visible browser
layer lands (#6/#14); `consent-warmup status` and `resume` manage a pause. See `docs/WARMUP.md`.

---

## 16. Name a page, then rehearse the take-over

The browser layer drives its first step for real. `drive` opens one headed Chrome window, waits
for the address field, types the address and stops before submit. Nothing is clicked without
`--submit`, and `--submit` needs a fresh consent action:

```console
$ consent-browser drive --fill preview@example.invalid --screenshot entry.png
step email  page signup-form
  the account creation form is on screen
  address filled: yes
  control: enabled
  submitted: no
  the address is in the field and the control is enabled; submit withheld
  screenshot: entry.png
```

That output is from the real X entry page on 2026-12-06 (system Chrome 158.0.8127.108). The
driver waited 6-10 s for the field on a cold profile, then found the enabled Continue inside a
`<button>`; the disabled one is a styled `div`. Add `--json` to get the same facts as one object.

A manual signup recorded on 2026-12-17 showed the full real page order (code, birthday, account
form, privacy toggle, profile picture, notifications) and that a new account landed on the home
feed already suspended. No DOM was captured from the recording, so the selector count stays at 2
of 24. See `docs/BROWSER.md`.

Live diagnostic runs on 2026-12-18 added three page rules, all evidence-backed and tested: an
address refusal ("Sorry, something is not right ... different method to sign up") is the
`address-refused` stop state; X's "Confirm you're a human" / `#/s/face_liveness` camera check is a
`challenge` (take-over, never acted on) and a page-level CAPTCHA marker; and the existing-account
prompt ("Confirm your account" / "Use password") is `login-form`. The selector count is still 2 of
24 because no live page past the email form has been captured.

The email step stops before filling anything when a refusal or suspension is already on the page,
waits (bounded) for the single-page app to change after a consented click, and never treats a
stop, take-over or unknown page as ready: `consent-browser drive --submit` exits `3` in those cases.

Add `--egress-config config.json` to prove the network route first. The check runs before the run
directory is created, so a dead proxy cannot leave a window or a profile behind:

```console
$ consent-browser drive --egress-config config.json
egress     direct  203.0.113.7 NG
step email  page signup-form
...
$ consent-browser drive --egress-config dead-proxy.json
E-EGRESS-DOWN: http://127.0.0.1:1 did not answer the probe: URLError
```

The part that decides "what page is this" reads a URL, a title and visible text and returns one
state:

```console
$ consent-browser steps
step          selectors verified  action
email                 2        2  fill the address field and continue
captcha               2        0  detect, show the blocked-step control, and continue only when clear
verify                2        0  retrieve the six-digit code and let the operator enter it in the six boxes
birthday              4        0  enter the reviewed birthday and continue
signup                5        0  fill name, username and password; choose the privacy toggle, then submit on request
profile               5        0  skip or apply the optional profile picture
notifications         2        0  enable notifications or choose not now, as reviewed
review                2        0  check the home feed for a suspension notice, then summarise

selectors: 2 of 24 verified
a live drive needs every selector for its step (the email step has both)
```

Two selectors are already recorded from X's real entry page on 2026-12-06; the other
twenty-two wait for a live signup. Before rehearsing a whole run, check the fail-safe CAPTCHA detector on the
unknown-page fixture. It must pause rather than call the page clear:

```console
$ consent-browser captcha tests/fixtures/captcha-unknown.json
E-CHALLENGE-PRESENT: the page is unrecognised; treated as a challenge so the step cannot be skipped
step captcha is blocked; the browser stays visible and nothing is clicked inside it
What is a CAPTCHA? https://en.wikipedia.org/wiki/CAPTCHA
Continue control: I've solved it — continue
```

Expected: exit `3`. `tests/fixtures/captcha-clear.json` prints `clear` and exits `0`. Add `--json`
for the source and reason. The detector makes no network call and uses no key.

`rehearse` walks a scripted page sequence with no browser. The sample has a challenge at the
CAPTCHA step, then shows the operator cleared it:

```console
$ consent-browser rehearse docs/tour/page-script.json
ok    email         logged-out           a public landing page is on screen
pause captcha       challenge            a human challenge is on screen
      take over: detect, show the blocked-step control, and continue only when clear; nothing inside the page is clicked
ok    captcha       logged-out           a public landing page is on screen
ok    verify        verify-code          a code is being requested or checked
ok    birthday      birthday-form        the birthday form is on screen
ok    signup        signup-form          the account creation form is on screen
ok    profile       profile-form         the profile editor is on screen
ok    notifications notifications-prompt the notifications prompt is on screen
ok    review        logged-in            the session is inside the signed-in app
walk complete: 8 steps, final state logged-in
selectors: 2 of 24 verified; a live drive needs every selector for its step (rehearsal uses names only)
```

Two challenges in a row at the same step stop the walk instead of retrying through it. The
rehearsal opens no browser; `drive` is the only command that does. See `docs/BROWSER.md`.

The same take-over rule has a working terminal control surface. One command per line:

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
started at email
email done; next captcha
take over captcha; the run will not move until you continue
continued past captcha; next verify
paused at verify; saved .runs/stepmap.json
```

`handback` returns to the same row; `continue` marks it done and resumes at the next one. `skip`,
`enter <step>` and `stuck [code|reason]` are recorded, and `quit` or end-of-input pauses into the
checkpoint. `stuck E-CHALLENGE-PRESENT` takes its sentence from the failure taxonomy; `consent-signup --failures`
prints the whole table.

Prefer clicking to typing? The same map opens in a window:

```console
$ consent-signup --map-window .runs/stepmap.json
```

Expected: a small window with the eight rows, **Take over** on the active row, **Start**, **Save
checkpoint** and **Close and pause** at the bottom, and a transcript. Click **Take over** and the row
offers **Hand back** and **Continue** instead; press Escape and the run is `paused` in the same
checkpoint file the terminal uses. Arrow keys and Tab move between rows, Enter presses the row's
first button. If this machine has no display, you get `E-UI-NO-TOOLKIT` and a pointer back to
`--map` instead of a traceback.

To see what that looks like without opening anything, read the recorded transcript at
`docs/tour/window-transcript.txt`, or run the widget tests:

```console
$ pytest tests/test_stepview.py tests/test_stepwindow.py -q
```

Expected: `42 passed` on a machine with Tk and a display; the window tests skip where there is
neither. They build the real widgets withdrawn, click **Take over**, check the buttons follow the
run, and close the window to prove the checkpoint says `paused`.

For a detected challenge, type `captcha timeout` at the CAPTCHA row. Expected: the run is `paused`,
the row shows the reason, and the map displays `solved = I've solved it — continue` plus a warning
to confirm the page by eye. The reason is in `.runs/stepmap.captcha.json`. Close and reopen the map:
the same reason and control are still there. Type `solved` only after the visible page is clear;
expected: `continued past captcha; next verify`, and the CAPTCHA sidecar is removed. Plain `resume`
and `enter <step>` cannot bypass the control. See `docs/STEPMAP.md` and `docs/FAILURES.md`.

---

## 17. Point the CAPTCHA switch and verify the pinned extension

The switch is a saved setting, not a per-run prompt. The default is `manual`, and checking it needs
no key, no extension and no network call. The commands here use a throwaway `demo-captcha.json`, so
your real setting is untouched:

```console
$ consent-browser captcha-mode --settings demo-captcha.json --set manual --check
captcha.solve  manual
max_solves     3
failures       2 consecutive
settings       demo-captcha.json (saved)
manual        no key, extension or network call needed
provider       not wired; no solving or token injection is available
```

Expected: exit `0`. The last line is deliberate: this build has no solver provider yet. Now ask for
`auto` with no solver key:

```console
$ consent-browser captcha-mode --settings demo-captcha.json --set auto --check
E-CAPTCHA-KEY: auto needs a solver key in the vault at consent-signup/captcha; the saved mode was not changed
```

Expected: exit `3`. The throwaway file now says `auto` and was **not** reset; add the key to the
system credential store when you want to use it. Verify the packaged extension on its own; it must
not open a browser:

```console
$ consent-browser captcha-extension
pinned  0.1.0  4 files  extension\captcha
verification only; the extension was not loaded and no browser was opened
```

Expected: exit `0`. Change one byte in a copy of that directory and the command exits `3` with
`E-CAPTCHA-PIN`. The shipped extension is detection-only; there is no provider client, token
channel or network call, so `auto` is allowed to start but cannot solve a challenge yet.

---

## 18. Sample a public account and read the brief

The sample below is fictional and lives in `docs/tour/sample.json`. Nothing is fetched from X.

```console
$ xray sample --from docs/tour/sample.json
saved @tourdemo  posts 4  data\research\tourdemo

$ xray report tourdemo
@tourdemo
followers  1200   posts sampled  4
zone       Africa/Lagos  (source: about-panel)
window     2026-11-02T23:40:00Z .. 2026-11-09T08:30:00Z

engagement (per follower)
  median 0.0804  p10 0.0283  p90 0.2  n 4  missing 0
  views median 5.8333  n 2

cadence
  posts/week 4.3969  median gap h 59.4167  longest gap h 59.9167
  top local slots: none (need at least two posts per hour)

formats
  image    n 1   share 0.25  median eng 0.0458  median caption 41
  text     n 3   share 0.75  median eng 0.115  median caption 33

hooks
  question    1
  number      0
  list        0
  how-to      1
  cta         0
  bold-claim  2
  story       0
  other       0

outliers (top decile)
  n 1  threshold 0.2
  formats: text=1
  hooks: question=1
  caption_buckets: 1-80=1
  local_hours: 22=1

growth
  single sample: no growth signal
```

The `23:40Z` post is `00:40` the next day in West Africa Time, and the same in Lagos because the
About panel said Nigeria. An unknown country would print `unknown`, not UTC.

```console
$ xray brief tourdemo --out brief.md
wrote brief.md  (4 caption(s), 2824 bytes)
review before sending: redaction is defence in depth, not a guarantee
```

The brief is the computed facts plus at most 30 short captions, with handles and links replaced. It
does not call a model. See `docs/XRAY.md`.

---

## 19. Prove a run directory is fresh and gone

```console
$ consent-signup --session-check demo
run      .runs/demo
profile  .runs/demo/profile
empty    yes
removed  the profile, and its absence was checked
```

Run the same command again: it succeeds, because the first one removed the profile instead of
leaving it for the next run to inherit. A directory that still holds a profile is refused with
`E-SESSION-EXISTS` rather than reused, which is what keeps one account's cookies out of the next
account's session. `--keep-profile` keeps it for debugging, and the docs say plainly that it then
holds live session cookies.

`consent-browser drive` uses the same rule: it generates a `drive-YYYYmmdd-HHMMSS` run id, opens the
window in `.runs/<run_id>/profile`, and removes the profile on exit. A live smoke left no profile
directory and no browser process carrying its path.

---

## 20. Check what parallel workers would cost

```console
$ consent-signup --worker-plan 4 --proxy-count 10 --available-mb 32768
concurrency  on, 4 worker(s)
proxies      10 live
memory       4 x 1200 MB = 4800 MB; 32768 MB available, 8192 MB reserved
fits         yes, up to 20 worker(s) on this machine
nothing was started
```

Nothing is launched. Four is not a policy limit: ten proxies allow ten workers. Ask for more
workers than proxies and the refusal names both numbers; ask for a count that would swap and it
names the largest count that fits. `--allow-memory-risk` drops the reserve only after the word
`risk` is typed, and still refuses above free RAM.

The arithmetic is the first half. The pool that runs that decision is the second, and its guarantees
are tests rather than claims:

```console
$ pytest tests/test_workers.py -q
```

Expected: `18 passed`. One job runs on the calling thread when the switch is off; ten workers get ten
distinct profiles, checkpoints and proxies; one worker failing leaves the other two ok; `stop_all()`
skips what has not started and lets a running step finish, so every checkpoint still loads; two
workers never take the same address or username from a shared vault; and the CAPTCHA gate's peak is
`1` across four workers.

---

## 21. Resolve a field without reading its label

Two pages, two locales, the same five fields:

```console
$ consent-browser fields tests/fixtures/signup-en.json
$ consent-browser fields tests/fixtures/signup-fr.json
```

Expected each time: a `field / confidence / evidence` table and
`locale en, 5 field(s) found` (then `fr`). The email, password and code fields resolve as
`stable` from their attributes; `display_name` and `bio` fall back to `text` in French.

Now a page the registry does not know, with two fields required:

```console
$ consent-browser fields tests/fixtures/unknown-page.json --require email,password
```

Expected: `E-SELECTOR-MOVED: could not find 'email', 'password' on the page (locale 'en');`
and exit `3`. Nothing was guessed and nothing was clicked.

---

## 22. Record a live page without guessing a selector

The recorder turns a walk through the real site into evidence. It types nothing and clicks
nothing, so the tour can show its rules without opening a window:

```console
$ consent-browser record --help
```

Expected: the usage line plus `--url`, `--out`, `--run-id`, `--root`, `--minutes`, `--poll`,
`--settle` and `--json`.

```console
$ pytest tests/test_record.py -q
```

Expected: `16 passed`. The tests prove a capture never stores an input's `value` or a query string,
that a stable attribute is proposed before a label, that a generated `id` is recorded but never
proposed, that a blank page is `unknown` rather than an error, that each page is saved once, that a
page which never settles is not saved, and that a bad budget is refused.

Real output from 2026-12-07, on the live entry page:

```text
captured 2 page(s) after 11 poll(s)
1. unknown  https://x.com/i/flow/signup
2. signup-form  https://x.com/i/jf/onboarding/web
   field  text       input[name="username_or_email"]
   field  password   input[name="password"]
   button Continue with phone      enabled  text=Continue with phone
```

Read it as three facts: the flow now lands on `/i/jf/onboarding/web`, the only visible field is the
one the registry already uses, and the password field exists but stays hidden until the address is
submitted. No selector was invented to get there.

---

## 23. Keep one browser profile per account

A signed-in Chrome profile is built for a few people sharing a laptop, not for a queue of accounts.
The tool keeps one isolated Playwright context per account instead, and a small registry that names
the directories.

```console
$ consent-browser profiles reserve demo-account --proxy proxy-3
$ consent-browser profiles list
```

Expected: `reserved demo-account at ...` and then a table with `1 profile(s) of 50`, the account, the
proxy label and the two timestamps. No browser window opens.

Now make the reset explicit:

```console
$ consent-browser profiles reset demo-account
```

Expected: `reset demo-account`. `profiles list` then prints `no profiles yet; the first account
creates one`. The directory under `.runs/profiles/` is gone, not just forgotten.

Two refusals worth seeing, as tests rather than as a path that depends on this machine:

```console
$ pytest tests/test_identities.py -q
```

Expected: `28 passed, 1 skipped` — 25 accounts each get their own directory, a marker written in one
profile is absent from the next, a profile inside your own Chrome data is refused with
`E-PROFILE-DIR`, a profile reused under another proxy is refused with `E-PROFILE-ROUTE`, and the cap
refuses the next one with `E-PROFILE-LIMIT`. The skip is the live two-context cookie test, which needs
a browser and both live variables.

---

## 24. Try to hide the window and be refused

Headless is the one thing this project will not do. The flag exists only so the refusal is an
answer instead of a typo:

```console
$ consent-browser drive --headless
E-HEADLESS: this tool never runs headless - the window must stay visible so you can see and stop
what is happening. Start it headed and minimise the window instead.
$ echo $LASTEXITCODE
2
```

`record` refuses it the same way. Nothing opened, nothing was typed, and no environment variable
turns it on: the code reads none.

The rule an unattended run will follow is a list of reasons, not a boolean:

```console
$ pytest tests/test_unattended.py -q
```

Expected: `28 passed`. A challenge pauses unless the saved mode is `auto`; a checkpoint, a rate limit
and an unknown page always pause; an ordinary step continues; a raw observation is detected first, so
"I did not look" is never reported as "no challenge". One test greps `src/` for `Xvfb`, `xvfb-run`,
`--window-position` and `window-position=-10000` and fails if any helper smuggles in a hidden window.

Walking away is allowed as long as the window is only minimised, and the map can show you what the
browser is doing without showing your secrets:

```console
$ pytest tests/test_liveview.py -q
```

Expected: `14 passed`. The input rectangles are painted solid **before** the picture is downscaled,
one frame is fetched per second on the shared clock, a broken provider says "live view unavailable"
instead of stopping the run, and a missing Pillow is `E-LIVEVIEW-NO-IMAGING` rather than an
unredacted fallback.

```console
$ pytest tests/test_stepwindow.py -q
```

Expected: `16 passed` where Tk and a display exist. Three of those cover this section: minimise and
restore leave the run `running`, the thumbnail the window is holding really has the input rectangle
painted out (the test reads its pixels), and closing the window stops the feed.

The `--unattended` flag and the browser feed that will supply real frames are still not built, so
nothing here claims a live page was shown.

---

## 25. Read a visibility check

The check is a library today; the driver supplies the observations. Run its tests to see
the rules in action:

```console
$ pytest tests/test_visibility.py -q
```

Expected: `65 passed`. The tests cover a post younger than 15 minutes being ignored, a
restriction that only publishes when it reproduces, `unknown` being excluded from the
score, sensitive media turning `search-ban` into `unknown`, and the jittered 24-hour
cache.

---

## 26. Resolve a warm-up target inside the fence

The session plan is a library today, so its rules are visible in the tests:

```console
$ pytest tests/test_warmup_session.py -q
```

Expected: `69 passed`. Read the names as the feature list: a decoy handle in a disabled
source can never be picked, a private reference following list is refused, the reference
account itself is never followed, replies/ads/own posts are not likeable, a changed count
invalidates the approval, an oversized plan is refused before anything runs, and a restart
never replays an action.

---

## 27. Run the suite

```console
$ pytest -q
```

Expected: `1120 passed, 4 skipped, 2 deselected` (1126 collected; the 2 live tests are
deselected on purpose). The four skips are platform-gated (POSIX permission bits and a link check
this Windows account cannot do). The two live tests are not collected at all by a plain `pytest`.

To see that gate working, rather than trusting it:

```console
$ pytest --collect-only
$ pytest --collect-only -m live
```

Expected: `2 deselected` in the first, and exactly the two live tests in the second. Selecting them
is still not enough to run one: `CONSENT_LIVE_URL` and `CONSENT_LIVE_ACK=i-am-watching` are both
required, because a browser should never open by accident.

```console
$ ruff check .
$ ruff format --check .
$ mypy
```

Expected: `All checks passed!`, `N files already formatted`, `Success: no issues found in 61 source
files`. The file count depends on what is in your checkout, so only the three verdicts matter.

---

## 28. Clean up

```console
$ python -c "from pathlib import Path; Path('data/emails.state.json').unlink(missing_ok=True); Path('data/passwords.state.json').unlink(missing_ok=True); Path('data/usernames.state.json').unlink(missing_ok=True); Path('data/egress.state.json').unlink(missing_ok=True); Path('data/identities.state.json').unlink(missing_ok=True); Path('plan.json').unlink(missing_ok=True); Path('brief.md').unlink(missing_ok=True); Path('.runs/stepmap.json').unlink(missing_ok=True); Path('demo-captcha.json').unlink(missing_ok=True); import shutil; shutil.rmtree('.runs/demo', ignore_errors=True); shutil.rmtree('data/research', ignore_errors=True); shutil.rmtree('data/warmup', ignore_errors=True)"
```

The demo state is disposable. `data/emails.txt`, `data/passwords.txt`, `data/usernames.txt`, `data/proxies.txt` and
`data/accounts.jsonl` are yours and were never modified.

---

## What you just verified

- the step map and its exit codes,
- an email queue that masks output and never rewrites your list,
- expiring reservations and generated aliases,
- an append-only account record with masked output and a safe export,
- a password pool assigned in rounds, with values kept out of every file,
- a username queue with a resumable cursor and a seeded generator,
- a deterministic local profile with no network call,
- a sticky proxy plan that survives a restart,
- optional 2FA and notifications that stay off until asked,
- a redacted run export that re-scans itself,
- a warm-up budget that cannot exceed its ceilings,
- a warm-up runner core that resumes without repeating a slot and refuses to overspend,
- a worker pool that honours the switch, the proxy and memory bounds, per-worker profiles,
  `Stop all` and one CAPTCHA solve at a time,
- a page state named from what the page says, and a take-over that pauses instead of retrying,
- fields found by attribute in two locales, with an unknown page stopping instead of guessing,
- a recorder that saves what a page offers without ever saving a value or a query string,
- one isolated browser profile per account, with a registry that refuses your own browser data,
- a headless request refused at both the CLI and the driver, with a pause matrix that names
  every reason a run must stop,
- a live view that blanks input values before it downscales, and minimise/restore that leaves the
  run alone,
- a visibility check that reports signals, confirms before publishing and keeps `unknown`
  distinct,
- a warm-up session plan whose targets cannot leave the operator's sources, with caps,
  approval, a health gate and restart-safe progress,
- a run profile that starts empty and is removed on exit, with no system-wide kill anywhere, and a
  browser process that dies with the tool even when the tool is killed,
- a worker plan bounded by live proxies and measured RAM, with no fixed cap,
- a terminal step map where take-over, handback, continue and skip move the run exactly once,
- the same map in a real Tk window, with per-row buttons, keyboard-only control and a close that
  pauses into a checkpoint,
- a consent gate where one confirmation covers one move, once, for two minutes,
- a saved CAPTCHA switch whose `auto` prerequisites refuse without a key, and a pinned
  detection-only extension that refuses a changed file,
- a failure taxonomy where every code has one plain sentence and exactly one run state,
- a read-only account report and a brief that never calls a model,
- atomic checkpoints and a redacted reader,
- redaction at the sink,
- a green suite on your machine.

Everything else in the repository is specified in an issue and is not running yet; see
[`docs/FEATURE-GUIDE.md`](../FEATURE-GUIDE.md#not-built-yet) for the exact list.
