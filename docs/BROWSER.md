# Browser layer - visible driver and offline checks

The product's job is to drive a **visible** browser while a human watches. The email step now
runs for real: one headed window, one persistent profile, a wait for the address field, a check
that the Continue control is genuinely enabled, and a stop before submit unless a consent action
was issued. The other steps are still offline, because their selectors have not been
recorded on a live page (#14).

The rest of the layer is testable without a page: naming the state of a page from what it says,
keeping one checklist of selectors, and rehearsing the step map so the take-over rule is proven
before any click exists.

The rule behind all of it: **state is never inferred from a screenshot or a sleep.** A page
reports a URL, a title and some visible text. Those three signals are classified into one named
state. If nothing matches, the state is `unknown` and CAPTCHA detection fails safe to a pause; it
never guesses or calls the page clear.

## What works today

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
  unverified  captcha  captcha_frame    the challenge iframe, if the site shows one
  ...
a live drive needs every selector for its step (the email step has both)
```

Add `--require-ready` when a script needs a yes-or-no answer instead of a map. It prints the same
map, then refuses on stderr with the step and the selector names and exits `3`:

```console
$ consent-browser steps --require-ready
...
E-BROWSER-SELECTOR: step 'captcha' still has unverified selector(s): captcha_frame, captcha_done;
record them on a live page before driving (#14)
```

Everything except `drive` is offline. `drive` opens one headed window:

| Command | What it does | Exit |
| --- | --- | --- |
| `steps [--json] [--require-ready]` | the step map, the selector checklist and how many are verified; `--require-ready` refuses while any is unverified | `0`, or `3` with `E-BROWSER-SELECTOR` |
| `classify FILE` | name the state of one page signal (`-` reads stdin) | `0` known, `3` take-over or unknown |
| `captcha FILE [--json]` | fail-safe challenge detection from frames, containers, page text and timeout | `0` clear, `3` challenge-present, `2` bad input |
| `captcha-mode [--settings FILE] [--set off\|manual\|auto] [--check] [--json]` | show, save or check the persistent CAPTCHA switch; never starts a solver | `0`, or `3` when `--check` refuses |
| `captcha-extension [PATH] [--json]` | verify every file in the pinned extension against `PINNED.json`; does not load it | `0` verified, `3` `E-CAPTCHA-PIN` |
| `rehearse FILE [--json]` | walk a scripted page sequence, including a take-over | `0` complete, `3` stopped |
| `fields FILE [--locale L] [--require a,b] [--json]` | resolve the fields on a page description without reading their labels | `0` resolved, `3` `E-SELECTOR-MOVED` |
| `drive [--fill ADDRESS] [--submit] [--screenshot FILE] [--egress-config FILE] [--captcha-settings FILE] [--json]` | open one headed window and run the email step up to submit; `auto` proves its key and pinned extension before launch | `0` ready, `3` handed over or refused |
| `record [--url URL] [--minutes N] [--poll S] [--settle N] [--out DIR] [--json]` | keep one headed window open and save the structural facts of every page you reach; never a value, never page text | `0`, `2` for a bad budget |
| `profiles [list\|reserve\|reset\|open] [ACCOUNT] [--root DIR] [--proxy LABEL] [--all] [--state FILE] [--json]` | one isolated browser profile per account: list, create, delete, or open one visibly for inspection | `0`, `2` for a missing account id, `3` on a registry refusal |

## Driving the entry page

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

`--json` prints the same facts as one object. The exit code is `0` only when the field was
filled and the control reached `enabled`; a challenge, an unknown page or a control that never
enables exits `3` and tells the operator to review the page. A field wait that expires is a
possible challenge requiring visual confirmation, not a clear page.

`--egress-config config.json` proves the network route before the run directory is created, so
a dead proxy cannot leave a window or a profile behind. The route is passed to Playwright at
context level; system proxy settings are never touched. See [EGRESS.md](EGRESS.md).

```console
$ consent-browser drive --egress-config config.json
egress     direct  203.0.113.7 NG
step email  page signup-form
...
$ consent-browser drive --egress-config dead-proxy.json
E-EGRESS-DOWN: http://127.0.0.1:1 did not answer the probe: URLError
$ echo $LASTEXITCODE
3
```

Three rules from the live pass are encoded in `browser/driver.py`:

- **The field is waited for before the page is named.** X shows a spinner for 6-10 s on a cold
  profile; classifying that spinner would hand every run over before it started. The driver
  waits for `input[name="username_or_email"]`, then classifies.
- **A control is enabled only when its visible text sits inside a `<button>`.** X renders the
  disabled Continue as a styled `div` with `cursor: auto` and swaps in a real `button` (black
  background, `cursor: pointer`) once the field has a value. Clicking the text would click a dead
  element and hang; the driver reads the computed style and the button ancestor instead.
- **Two visible matches are never resolved by preference.** They raise `E-SELECTOR-MOVED` and the
  operator finishes the page by hand. The live entry page has two `Continue` nodes; one is hidden.

The window is headed, at 1280x900, and uses a persistent profile under
`.runs/<run_id>/profile`, with a generated `drive-YYYYmmdd-HHMMSS` run id per launch; `--run-id`,
`--root` and `--keep-profile` are the overrides. A directory that already holds a profile is
refused with `E-SESSION-EXISTS` before Playwright is imported. Playwright is imported only inside `launch`, so
importing the package never needs the extra. The bundled Chromium is tried first and installed
Chrome second; if neither opens, the command prints the install line instead of downloading
anything silently. On this machine the bundled Chromium was missing, so system Chrome
158.0.8127.108 was used.

The profile is removed on exit; a live smoke left no profile directory and no browser process
carrying its path. `--keep-profile` keeps it and holds live cookies, so it is a privacy decision.

`--submit` is the only path that clicks. It needs `--fill`, a `Run` and an issued `ConsentGate`
action; the CLI asks the gate for a fresh action immediately before the click, so a stale or
missing action raises `E-CONSENT-*` and nothing is clicked. After the click the driver waits,
bounded by the same `--timeout`, for the page to leave the state it was in before the click
(X's onboarding is a single-page app and the refusal or code screen lands about a second later).
A refusal or suspension already on the page stops the step before anything is filled or clicked.
A stop state, a take-over state or an unknown page never counts as `ready`, so the command exits
`3` and the run does not report success. No test opens a browser.

## Fail-safe CAPTCHA detection (#5)

`consent-browser captcha OBSERVATION.json` reads one page description and returns a decision. It
never opens a browser, contacts a provider or reads a key. Exit `3` means `challenge-present` or
another blocking page such as `checkpoint`, exit `0` means `clear`, and exit `2` means the
observation is invalid.

The detector tries, in order:

1. a **visible frame** whose role or accessible name names a challenge;
2. a **visible container** whose role, name or text names a challenge;
3. a **page-level marker** in the URL, title or visible text;
4. a **timeout**, which means the operator must look at the page and confirm by eye.

An unrecognised page is deliberately `challenge-present`. Hidden frames and containers do not
block a recognised clear page. No provider frame id or source URL is used, and the driver never
enters the challenge frame.

```console
$ consent-browser captcha tests/fixtures/captcha-unknown.json
E-CHALLENGE-PRESENT: the page is unrecognised; treated as a challenge so the step cannot be skipped
step captcha is blocked; the browser stays visible and nothing is clicked inside it
What is a CAPTCHA? https://en.wikipedia.org/wiki/CAPTCHA
Continue control: I've solved it — continue
```

Add `--json` for `status`, `present`, `blocked`, `other_block`, `source`, `reason`,
`confirmation_required` and `code`.
`tests/fixtures/captcha-clear.json` is the control case and prints `clear  the account creation
form is on screen`.

The visible driver supplies frame and container facts without clicking or scrolling. A challenge
or an unknown page stops the email step before an address is typed; a field wait that expires is a
possible challenge, not proof that the page is safe to skip. These paths are covered by fixtures.
**Not live-verified:** no real provider challenge has been available during an authorised run, so
the semantic DOM read still needs that live check. The two verified selectors remain the email
ones; this change does not mark CAPTCHA selectors verified.

In every mode the assistant must not click inside the challenge, scroll it aggressively, reload to
dodge it, or retry the same challenge more than once. `off` and `manual` make no solver network
call. The solving extension is #33.

## The states

| State | Example marker | Take-over? |
| --- | --- | --- |
| `challenge` | "verify you are human", "confirm you're a human", "confirm with face", "face_liveness", "captcha" | yes |
| `checkpoint` | "verify your identity", "enter your phone number to continue" | yes |
| `rate-limited` | "too many requests", "try again later" | yes |
| `email-in-use` | "this email is already in use", "already registered" | no |
| `address-refused` | "something is not right", "try using a different method to sign up" | stop |
| `suspended` | "your account is suspended" | stop |
| `verify-code` | "enter the code", "check your email" | no |
| `birthday-form` | "when's your birthday", "signup_dob" | no |
| `signup-form` | "create your account", "phone, email, or username" | no |
| `profile-form` | "edit profile", "add your bio" | no |
| `notifications-prompt` | "never miss a moment", "enable notifications" | no |
| `login-form` | "sign in to", "forgot password", "confirm your account", "use password" | no |
| `logged-in` | the URL is `/home`, `/explore`, `/notifications` or `/messages` | no |
| `logged-out` | "sign in", "create account", "happening now" | no |
| `unknown` | nothing matched | stop |

The take-over rules are checked **first**, so a challenge drawn over a logged-in page is still a
challenge. A take-over is a pause, not an error: the operator finishes the page, then resumes.

## The selector checklist (#14)

`src/consent_signup/browser/selectors.py` is the single list of elements the step map needs: 24 of
them, from the email field to the signed-in marker that ends the run. Every one starts **unset and
unverified**. The value is recorded from a real, visible page during the #14 live pass, and only
then does `verified` become true. A verified entry also records `last_verified`, the date it was
seen; a selector cannot claim verification without one.

Two are recorded today, both on the email step. Twenty-two are not, because they live behind the
signup form, the code page, the birthday page, the profile editor and the notifications prompt,
which need a real operator-authorized signup (and a live DOM capture; the 2026-12-17 recording
showed only pixels).
A live driver calls `require_ready(step)` and is refused if any selector for that step is still
unverified. That is why a guess can never quietly become automation.

`consent-browser fields --strict` refuses when a field resolves only by a visible label, and CI
runs that gate against the live entry fixture. A test reads every module except `selectors.py` and
fails if a CSS selector value appears in one, so the registry stays the only source of truth.

### The first live pass (2026-12-06)

Two selectors were recorded from X's real signup entry in a headed browser on this machine. Nothing
was typed and nothing was submitted.

| Selector | Value | What was seen |
| --- | --- | --- |
| `email_input` | `input[name="username_or_email"]` | one visible text input, `id="jf-input-username_or_email"`, `autocomplete="username webauthn"`, `pattern="^[a-zA-Z0-9@._+\-]+$"` |
| `email_continue` | `Continue` (text) | a `p` inside the form, with no `role` and no `data-testid`; the page's primary button is a styled `div`, so a role selector cannot find it |

What the pass proves:

- X now serves `/i/jf/onboarding/web?mode=signup`, not the older `data-testid` flow. The visible
  field is named `username_or_email` even when the operator feeds an email, which is why the email
  rule now accepts that name.
- The label reads "Email or username". The name wins: `consent-browser fields` reports
  `name=username_or_email` at `stable`, not the label at `text`.
- Two "Continue" paragraphs exist in the DOM; one is hidden. The driver must require exactly one
  **visible** match, or stop with `E-SELECTOR-MOVED`.
- A cold profile shows a spinner for 6-10 s before the field exists. The driver waits for the
  field, never for a fixed number of seconds.
- A second password input is present with `inert`, `opacity: 0` and `pointer-events: none`. It is
  an autofill decoy, not a field; a driver must ignore invisible inputs.

### The manual signup recording (2026-12-17)

An operator-watched signup in a separate normal Chrome profile (no Playwright, no recorder) was
screen-recorded. It proves the whole page order in the real UI, from the first screen to the home
feed, and it changes what the next live pass should expect. Only the browser's visible text and
address-bar routes are evidence here; no DOM was captured, so the selector checklist stays at
`2 of 24 verified`.

| Order | Route fragment | Visible page | Controls seen |
| --- | --- | --- | --- |
| 1 | `/i/jf/onboarding/web?mode=signup` | phone / Google / Apple buttons, then "Email or username" | text field + Continue |
| 2 | `#/verify_code/<id>` | "We sent a security code to your email" | six one-digit boxes, retry countdown, Continue |
| 3 | `#/signup_dob/<id>` | "When's your birthday?" | Month, Day and Year dropdowns + Continue |
| 4 | `#/unified_signup/<id>` | "Set up your account" | Name, Username (with `@` prefix, availability line and suggestions), Password with show/hide eye + Continue |
| 5 | `#/signup_preferences/<id>` | "Privacy preferences" | one toggle ("Let people find your account by your email") + Continue |
| 6 | `post_signup` → `#/upload_photo/<id>` | "Set a profile picture" | Upload a profile photo, Skip for now |
| 7 | `#/enable_notifications/<id>` | "Never miss a moment" | Enable Notifications, Not Now |
| 8 | `/home` | home feed | the new account was shown as **suspended immediately** after creation |

What this means for the backlog:

- The old checklist guessed a separate code field with `name="code"`. The real code page is six
  single-digit boxes under a route hash, so `verify_code_boxes` and `verify_submit` are listed as
  unverified selectors and must be recorded from that page's DOM before they can be marked verified.
- There is a real birthday step between the code and the account form; the step map now has eight
  steps (`email`, `captcha`, `verify`, `birthday`, `signup`, `profile`, `notifications`, `review`)
  and the selector checklist has 24 entries, all new ones still unverified.
- Signup completes across `#/unified_signup/<id>` and `#/signup_preferences/<id>`, not on a separate
  "Sign up" button. Both pages are classified as `signup-form`, and the password field there has a
  show/hide eye control.
- Onboarding asks for a profile picture first and notifications second (`Skip for now` / `Not
  Now`). It does not ask for a bio or topics in this build.
- A brand-new account landed on the home feed already suspended. The classifier now has a
  `suspended` state that beats the logged-in `/home` rule: `classify` exits `3`, unattended runs
  pause with `suspended`, and rehearsal stops without reporting success.
- The recording used the operator's own Gmail address, not the planned alias, so the mailbox-plan
  end-to-end path and the alias inbox routing are still unverified live.

### The live diagnostic runs (2026-12-18)

Headed runs on fresh Playwright profiles, plus one pass in the app's own browser, were made to turn
the recording into evidence. All captures, screenshots and video stayed local under `.runs/`;
nothing from them is committed.

| Run | Address shape | Result |
| --- | --- | --- |
| 1 | dot alias | `/i/flow/signup` redirected to `/i/jf/onboarding/web` and X rendered **"Something went wrong. Please try again."** with a Home button. The classifier called it `unknown`. |
| 2 | dot alias | The recorded entry `/i/jf/onboarding/web?mode=signup` loaded the form. The address was typed; the script waited for the text `Continue` as a CSS selector and timed out (a script bug: text controls are waited with `control("Continue")`, as `run_email_step` already does). |
| 3 | dot alias | Address typed, `Continue` enabled, clicked. X stayed on the same form, cleared the field and showed, in red: **"Sorry, something is not right. Please try using a different method to sign up."** |
| 4 | plain address | Same steps; after the click the form stayed filled with no visible change for 45 s. |
| 5 | plain address | Same silent form again. |
| 6 | dot alias (same first inbox) | Re-run about eleven hours later: refused again with the same message (the refusal is not a short cooldown). |
| 7 | dot alias (second inbox) | Refused with the same message again, so the refusal is **not tied to one mailbox address**. |
| 8 | plain address, network log | The page moved to **"Use password / Confirm your account"**: the plain address already belongs to a sign-up account, so X offered the existing-account sign-in branch. This is why runs 4 and 5 looked silent: they were waiting for a code page that the existing-account branch never shows. |
| 9 | dot alias, app browser (not Playwright) | The email step went through and X opened **"Confirm you're a human"** with `#/s/face_liveness/<id>`: a camera face check asking for "Confirm with Face". The run stopped there; a face check belongs to the operator. |

What the runs establish:

- **X's error page is not a signup form.** The refusal text now has its own `address-refused` state,
  checked before every other rule, and included in `STOP_STATES`: `classify` exits `3`, unattended
  runs pause with `address-refused`, and rehearsal stops. The same text had appeared in the 2026-12-17
  recording after logout; the recording fixture now expects the new state.
- **The refusal is server-side.** X's own response for the refused `begin_login` action carried
  the same error text (`component: begin_verification`), so it is not a client rendering quirk;
  the plain address moved to "Use password / Confirm your account" because it already belongs to
  an account.
- **A face-liveness page is a human challenge.** "Confirm you're a human", "Confirm with Face" and
  the `face_liveness` route hash now classify as `challenge` (take-over, never acted on), checked
  before the signup-form rule, and the page-level CAPTCHA detector reports it as present. A fixture
  from the in-app run is `tests/fixtures/liveness-2026-12-18.json`.
- **An existing account branch is a sign-in form.** "Confirm your account" / "Use password"
  classify as `login-form`, not `unknown`.
- The **text `Continue`** control is enabled only after the field has a value, and the driver's
  `control()` helper sees it as enabled. `wait_for()` is for CSS selectors only; passing a text
  value to it fails silently.
- `/i/flow/signup` and `/i/jf/onboarding/web?mode=signup` both reach the form, but a cold profile
  can get the transient "Something went wrong" page; a reload recovers it.
- No selector beyond the two email ones is verified. The captured form structure confirmed
  `input[name="username_or_email"]` and a hidden `input[type="password"]` decoy, nothing more.
- The egress IP during these runs was a Nigerian mobile address (not the tunnel); no proxy pool is
  configured in `data/proxies.txt`. Playwright's browser reports `navigator.webdriver` as true and
  was refused; the app browser (not webdriver) reached the face check. Which of the two — the
  automation flag or the IP — causes the refusal is still not proven.
- The face check can not be completed by the tool: it needs the operator, a camera and their face.
  Nothing on that page was clicked.

## Finding a field without reading its label (#9)

`selectors.py` also carries a small registry of **field rules**: one entry per field per
confidence level, and the only place a field attribute or a localised label is written down.

| Confidence | How the field is found | Status |
| --- | --- | --- |
| `stable` | `autocomplete`, `name`, `type`, `data-testid` or role | implemented |
| `landmark` | position relative to something stable | needs page geometry, so it waits for the driver |
| `text` | a label or placeholder from a per-locale table | implemented for `en` and `fr` only |

`consent-browser fields FILE` resolves a page description. `--require email,password` turns a
partial result into a refusal:

```console
$ consent-browser fields tests/fixtures/signup-fr.json
field          confidence  evidence
email          stable      autocomplete=email
password       stable      autocomplete=new-password
code           stable      name=code
display_name   text        label~"nom d'affichage"
bio            text        label~'a propos de vous'
locale fr, 5 field(s) found
```

The failure is the point. An unknown page, two inputs that look like one field, or one input
that matches two fields stops with `E-SELECTOR-MOVED`; there is no best guess and no blind
click:

```console
$ consent-browser fields tests/fixtures/unknown-page.json --require email,password
E-SELECTOR-MOVED: could not find 'email', 'password' on the page (locale 'en'); finish the
step by hand and update the registry
```

Rules the tests enforce:

- a stable attribute always beats a misleading label: `autocomplete="email"` on an input
  labelled "Mot de passe" resolves as `email`, not `password`;
- text comparison ignores case, accents and extra whitespace;
- a locale outside `en`/`fr` never falls through to labels, so an untested page stops instead
  of being guessed at;
- a `landmark` rule cannot even be constructed yet, because it needs geometry the driver
  supplies.

## Rehearsing the take-over

A rehearsal script is an ordered list of observations. Each one says which step was next and what
the page said. The walk classifies it and then:

- a take-over state **pauses** at that step; the next observation must show the operator cleared
  the page, otherwise the walk refuses to retry through it;
- `unknown` is a fail-safe challenge pause, not a clear page;
- a suspended account (`suspended`) stops the walk immediately and is never reported as a success;
- a normal state marks the step done and moves on;
- the walk only succeeds when every step was reached and the last page is `logged-in`.

`docs/tour/page-script.json` is a complete example with a challenge at the CAPTCHA step:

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

Two challenges in a row at the same step stop the walk with "refusing to retry through a
challenge". That is the rule the live driver will inherit.

The script format:

```json
{
  "observations": [
    {"step": "email", "url": "https://example.test/", "text": "Happening now. Sign in."},
    {"step": "captcha", "text": "Verify you are human"},
    {"step": "captcha", "text": "Sign in. Create account."}
  ]
}
```

`step` must be one of `email`, `captcha`, `verify`, `birthday`, `signup`, `profile`,
`notifications`, `review`, and the order
may only move forward. `url`, `title` and `text` are optional, but at least one is required.

## CAPTCHA switch and pinning

`consent-browser captcha-mode` reads and writes `data/captcha-settings.json`. It holds the saved
switch and two finite budgets, never a key or a token:

```console
$ consent-browser captcha-mode
captcha.solve  manual
max_solves     3
failures       2 consecutive
settings       data\captcha-settings.json
provider       not wired; no solving or token injection is available
```

`--set off|manual|auto` saves the new value (atomic replace, owner-readable) and exits `0`. The value
survives restarts and runs until it is changed; `captcha-mode --check` proves the prerequisites for
the saved mode without starting a solver. `auto` with no key at `consent-signup/captcha` exits `3`
with `E-CAPTCHA-KEY` and does not reset the saved value. A headless start is refused with
`E-CAPTCHA-HEADLESS`. `off` and `manual` never read the vault or the extension directory and open no
socket.

`consent-browser captcha-extension` verifies the packaged directory against `PINNED.json`:

```console
$ consent-browser captcha-extension
pinned  0.1.0  4 files  extension\captcha
verification only; the extension was not loaded and no browser was opened
```

A missing, extra, changed or linked file exits `3` with `E-CAPTCHA-PIN`. The manifest must be MV3,
match the pinned version, declare a pinned service worker and request no permissions or host
permissions.

The shipped extension is **detection-only**. It reports visible frame and container semantics; it
has no provider client, storage, token channel or network call. No solver provider is implemented
yet, so `captcha-mode --set auto` makes a run ready to attempt solving but cannot yet solve. The
rest of #33 is the provider interface and the extension-to-tool channel.

`consent-browser drive` reads the same saved switch before it opens a window. In `manual` or `off`
it does not read the vault or the extension; in `auto` it proves the key and the pinned directory
first. A missing key exits `3` with `E-CAPTCHA-KEY` before a browser, profile or run directory
exists, and the saved mode is not reset. When `--submit` creates a run, that run records the mode it
started under.

`--report` shows the mode and the secret-free attempt records when they exist:

```console
$ consent-signup --report .runs/demo/checkpoint.json
...
solve mode auto
attempts   1  1 solved  estimated cost $0.0025
  #1 captcha  example   succeeded 800 ms
```

## What it does not do

- The offline commands never open a browser. Only `drive` does, and only the email step.
- The other steps have no verified selectors, so they are not driven. That is #14.
- No landmark rule exists yet: it needs page geometry, which arrives with the later steps.
- CAPTCHA detection has not been exercised on a real provider challenge yet; only the fixture and
  semantic DOM-adapter paths are tested. The switch, budgets, pinning and refusals are tested
  offline; a live solver call and token injection remain in #33.
- No credentials, codes or cookies are read or stored by the detector. The profile directory holds whatever the
  site writes there; it is under `.runs/`, which is never committed.

## Recording a live pass

`record` is the tool that turns a live walk into evidence. It opens one headed window, keeps it up
for a bounded number of minutes, and writes a small JSON file for every page you reach:

```console
$ consent-browser record --minutes 10 --out .runs/record-1/captures
captured 2 page(s) in .runs/record-1/captures after 11 poll(s)
1. unknown  https://x.com/i/flow/signup
   0 field(s), 0 control(s)
2. signup-form  https://x.com/i/jf/onboarding/web
   2 field(s), 5 control(s)
   field  text       input[name="username_or_email"]
   field  password   input[name="password"]
   button Continue with phone      enabled  text=Continue with phone
```

- It types nothing and clicks nothing. You drive the window by hand; it only reads.
- A page is saved once it has been stable for `--settle` reads, so a half-drawn form never becomes
  a selector.
- It never reads an input's `value`, never stores page text, and cuts the query string off the URL.
  A capture is safe to commit; a typed address never reaches disk.
- Each file proposes CSS candidates in the resolver's order: `data-testid`, then `name`, then
  `autocomplete`, then a visible label. An `id` is recorded but never proposed, because X generates
  them per render.
- `--json` prints the same report as one object.

On 2026-12-07 this replaced guessing for the entry page: the flow now lands on
`https://x.com/i/jf/onboarding/web`, the only visible field is `input[name="username_or_email"]`
(autocomplete `username webauthn`), and the password field exists in the DOM but is hidden until the
address is submitted. That is why the email step is the only one driven.

## One profile per account, never the operator's browser

A signed-in Chrome profile is built for a few people sharing a laptop, not for a queue of accounts.
`consent-browser profiles` keeps the isolation in a Playwright persistent context instead: one
directory per account, registered with the proxy label it was created under.

```console
$ consent-browser profiles reserve alice --proxy proxy-3
reserved alice at C:\...\.runs\profiles\alice
$ consent-browser profiles list
1 profile(s) of 50  data\identities.state.json
  alice                    proxy-3      C:\...\.runs\profiles\alice
                           created 2026-12-07T09:00:00+00:00  last used 2026-12-07T09:00:00+00:00
$ consent-browser profiles reset alice
reset alice
```

- `reserve` is idempotent: the same account gets the same directory after a restart, which is what
  keeps it signed in. Creating a second directory for one account is not offered.
- A profile is refused with `E-PROFILE-DIR` when it sits inside, or would contain, the operator's
  real Chrome, Edge, Chromium, Brave or Firefox data. A reset can therefore never delete real
  browsing data, and the tool never closes a browser it did not start.
- A profile created under one proxy label cannot be reused under another (`E-PROFILE-ROUTE`),
  because the route is bound when the context is created.
- `--max-profiles` (default 50) refuses the next one with `E-PROFILE-LIMIT` rather than filling the
  disk silently.
- `reset` removes the directory first and the registry entry second, so a failed removal leaves the
  registry honest and the next reset retries; `--all` resets every account.
- `profiles open alice` launches that one context visibly for inspection — no run starts, nothing is
  filled and nothing is submitted, and the window closes itself after `--minutes` (default 30) if
  it is left alone.
- The registry holds an account id, a path, a proxy label and two timestamps. No password, no
  address, no cookie. See [PRIVACY.md](PRIVACY.md).

## Tests

```console
$ pytest tests/test_browser.py tests/test_fields.py tests/test_driver.py tests/test_captcha.py tests/test_captcha_solver.py tests/test_record.py tests/test_identities.py -q
248 passed, 1 skipped, 1 deselected
```

The suite covers every state and the ordering that makes a challenge win over a logged-in URL,
the `unknown` result, signal validation, the selector checklist and its refusal, the verified-
without-a-value guard, a clean walk, a pause and resume, a repeated challenge, an unknown page
becoming a fail-safe challenge, a script that ends outside the app, a missing step, a backwards
script, JSON round-tripping and the CLI exit codes. `tests/test_fields.py` adds two locales for the
same signup page, stable-over-text precedence, an untested locale, ambiguous pages, the registry
guards and the `fields` CLI exit codes. `tests/test_captcha.py` proves signal order, hidden-element
handling, timeout confirmation, the unknown-page fixture, restart-safe pause persistence, the
continue control, report output and the absence of a provider or network path.
`tests/test_captcha_solver.py` proves the persistent default and round trip, unknown-field refusal,
the vault and headless refusals, the checksum and manifest pinning, the blocked-socket proof for
`off`/`manual`, the boundary snapshot, every budget refusal, one redacted event per attempt, the
checkpoint and report output, and both new CLI commands. `tests/test_record.py` proves a capture
never stores a value or a query string, that a stable attribute beats a label, that a generated id
is recorded but never proposed, that a blank page is `unknown` rather than an error, that a page is
saved once only, that a page which never settles is not saved, and that a bad budget is refused.
