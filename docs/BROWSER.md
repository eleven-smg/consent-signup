# Browser layer - the offline half

The product's job is to drive a **visible** browser while a human watches. That layer is not
built yet (#6). What is built is the part that can be tested without a page: naming the state of
a page from what it says, keeping one checklist of selectors, and rehearsing the step map so the
take-over rule is proven before any click exists.

The rule behind all of it: **state is never inferred from a screenshot or a sleep.** A page
reports a URL, a title and some visible text. Those three signals are classified into one named
state. If nothing matches, the state is `unknown` and the walk stops; it never guesses.

## What works today

```console
$ consent-browser steps
step     selectors verified  action
email            2        0  fill the address field and continue
captcha          2        0  hand the page to the operator, then confirm it is clear
signup           4        0  fill the reviewed fields and submit on request
verify           2        0  retrieve the code and let the operator paste it
profile          4        0  apply the optional photo, name and bio
review           1        0  summarise what was created

selectors: 0 of 15 verified
  unverified  email    email_input      the address field the operator's inbox feeds
  ...
a live drive is refused until every selector is recorded on a real page (#14)
```

Add `--require-ready` when a script needs a yes-or-no answer instead of a map. It prints the same
map, then refuses on stderr with the step and the selector names and exits `3`:

```console
$ consent-browser steps --require-ready
...
E-BROWSER-SELECTOR: step 'email' still has unverified selector(s): email_input, email_continue;
record them on a live page before driving (#14)
```

`consent-browser` never opens a browser. It has four working commands and one that refuses:

| Command | What it does | Exit |
| --- | --- | --- |
| `steps [--json] [--require-ready]` | the step map, the selector checklist and how many are verified; `--require-ready` refuses while any is unverified | `0`, or `3` with `E-BROWSER-SELECTOR` |
| `classify FILE` | name the state of one page signal (`-` reads stdin) | `0` known, `3` take-over or unknown |
| `rehearse FILE [--json]` | walk a scripted page sequence, including a take-over | `0` complete, `3` stopped |
| `fields FILE [--locale L] [--require a,b] [--json]` | resolve the fields on a page description without reading their labels | `0` resolved, `3` `E-SELECTOR-MOVED` |
| `drive` | refuses with `E-BROWSER-NO-DRIVER`; there is no live driver yet | `3` |

## The states

| State | Example marker | Take-over? |
| --- | --- | --- |
| `challenge` | "verify you are human", "unusual activity", "captcha" | yes |
| `checkpoint` | "verify your identity", "enter your phone number to continue" | yes |
| `rate-limited` | "too many requests", "try again later" | yes |
| `email-in-use` | "this email is already in use", "already registered" | no |
| `verify-code` | "enter the code", "check your email" | no |
| `signup-form` | "create your account", "phone, email, or username" | no |
| `profile-form` | "edit profile", "add your bio" | no |
| `login-form` | "sign in to", "forgot password" | no |
| `logged-in` | the URL is `/home`, `/explore`, `/notifications` or `/messages` | no |
| `logged-out` | "sign in", "create account", "happening now" | no |
| `unknown` | nothing matched | stop |

The take-over rules are checked **first**, so a challenge drawn over a logged-in page is still a
challenge. A take-over is a pause, not an error: the operator finishes the page, then resumes.

## The selector checklist (#14)

`src/consent_signup/browser/selectors.py` is the single list of elements the step map needs: 15 of
them, from the email field to the signed-in marker that ends the run. Every one starts **unset and
unverified**. The value is recorded from a real, visible page during the #14 live pass, and only
then does `verified` become true.

A selector cannot claim verification without a value. A live driver calls `require_ready(step)`
and is refused if any selector for that step is still unverified. That is why a guess can never
quietly become automation.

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
- `unknown` stops the walk;
- a normal state marks the step done and moves on;
- the walk only succeeds when every step was reached and the last page is `logged-in`.

`docs/tour/page-script.json` is a complete example with a challenge at the CAPTCHA step:

```console
$ consent-browser rehearse docs/tour/page-script.json
ok    email    logged-out    a public landing page is on screen
pause captcha  challenge     a human challenge is on screen
      take over: hand the page to the operator, then confirm it is clear; the tool will not solve it
ok    captcha  logged-out    a public landing page is on screen
ok    signup   signup-form   the account creation form is on screen
ok    verify   verify-code   a code is being requested or checked
ok    profile  profile-form  the profile editor is on screen
ok    review   logged-in     the session is inside the signed-in app
walk complete: 6 steps, final state logged-in
selectors: 0 of 15 verified; a live drive is refused until #14 (rehearsal uses names only)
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

`step` must be one of `email`, `captcha`, `signup`, `verify`, `profile`, `review`, and the order
may only move forward. `url`, `title` and `text` are optional, but at least one is required.

## What it does not do

- No browser is launched, no page is loaded, no element is clicked.
- No selector is verified, so `drive` refuses. The visible Playwright driver is #6.
- No landmark rule exists yet: it needs page geometry, which arrives with the driver.
- No CAPTCHA is detected on a live page or solved, ever.
- No credentials, codes or cookies are read or stored.

## Tests

```console
$ pytest tests/test_browser.py tests/test_fields.py -q
71 passed
```

The suite covers every state and the ordering that makes a challenge win over a logged-in URL,
the `unknown` result, signal validation, the selector checklist and its refusal, the verified-
without-a-value guard, a clean walk, a pause and resume, a repeated challenge, an unknown page, a
script that ends outside the app, a missing step, a backwards script, JSON round-tripping and the
CLI exit codes. `tests/test_fields.py` adds two locales for the same signup page, the
stable-over-text precedence, an untested locale, ambiguous pages, the registry guards and the
`fields` CLI exit codes.
