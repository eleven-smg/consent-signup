# Fixtures

Every file here is a **description of a page**, never a captured session. The rule from
`docs/TESTING.md` is simple: a fixture that could log in as somebody is a leak, and a fixture
nobody can read is a puzzle. These files are small, hand-trimmed and safe to commit.

## What is here

| File | What it describes | Source |
| --- | --- | --- |
| `signup-x-entry.json` | the visible input on X's 2026 signup entry page | captured 2026-12-06 in a headed browser, attributes only |
| `signup-en.json` | a hand-written English signup form | written by hand, not captured |
| `signup-fr.json` | the same form in French | written by hand, not captured |
| `unknown-page.json` | text that matches no known field marker | written by hand |
| `captcha-unknown.json` | an unrecognised page that must be `challenge-present` | written by hand for #5 |
| `captcha-clear.json` | a recognised signup page that must be `clear` | written by hand for #5 |
| `verify-code-boxes.json` | the six single-digit email code boxes | written by hand from the 2026-12-17 manual signup recording (no DOM captured, no values) |
| `recording-2026-12-17-pages.json` | visible text and route fragments for verify, birthday, signup, privacy preferences, profile picture, notifications, suspended home and the login error | written by hand from the 2026-12-17 recording; pixels only, no DOM, no account data |

`signup-x-entry.json` has **no `title` and no `text`**: it was trimmed to the fields, so it is not a
page signal and `classify` cannot read it. That is deliberate. A page signal is built in the test,
from the text a person can see.

## The size rule

A fixture must be **smaller than 200 KB**. `tests/test_fixtures.py` fails the build above that. The
entry page is 481 bytes; a real page is megabytes because of inline scripts, and none of that
belongs in a test.

## Trimming a real page

1. Open the page in the browser you are authorised to use, at the step you want.
2. In devtools, select the container element (the form, not `<body>`), right-click, **Copy →
   Copy outerHTML**.
3. Paste into an editor and delete, in this order:
   - every `<script>`, `<style>`, `<link>` and `<iframe>`;
   - every `value="..."`, `checked`, `selected` and `autocomplete` value that came from a session;
   - every attribute whose name contains `token`, `csrf`, `nonce`, `session`, `cookie`, `auth` or
     `data-testid` that embeds an account id;
   - every comment, which often carries build ids and user ids.
4. Keep: `name`, `type`, `id`, `role`, `aria-*`, `placeholder`, `class` (trimmed to the two or three
   classes a selector needs), and the visible text.
5. Save as `tests/fixtures/<page>/<case>.html` (HTML) or as the JSON field descriptors used here.
6. Check before committing:

   ```console
   $ grep -iE "token|csrf|cookie|authorization|bearer|session" tests/fixtures/<page>/<case>.html
   $ python -c "from pathlib import Path; print(Path('tests/fixtures/<page>/<case>.html').stat().st_size)"
   ```

   The first command must print nothing. The second must be under 204800.

## What a fixture is not

- Not a recording. There is no HAR file, no cookie jar and no storage state here.
- Not a live page. A test that needs the real site is marked `live`, is **deselected** by a plain
  `pytest`, and is selected only by `pytest -m live` — which still needs both `CONSENT_LIVE_URL`
  and `CONSENT_LIVE_ACK=i-am-watching`; see `tests/conftest.py` and `tests/test_live_gate.py`.
- Not personal data. No address, handle, avatar or message belongs in a fixture, even one that is
  already public, because the next person to read the test cannot tell whether it was.

## Still missing

One real, hand-trimmed DOM page per step (`captcha`, `verify`, `birthday`, `signup`, `profile`,
`notifications`, `review`). The 2026-12-17 recording showed the page order and visible text but no
DOM; the remaining selectors still need an operator-authorized live capture, so they stay unverified
and are tracked in #12 and #14 rather than invented here.
