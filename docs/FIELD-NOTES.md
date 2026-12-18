# Field notes — what eleven public "X account creator" repos get wrong

These notes are the evidence base for our backlog. Each row was read from source, not from READMEs.
Every issue in [issues/backlog.md](../issues/backlog.md) cites at least one row.

| Repo | What it is | What it got right | What broke | Issue here |
| --- | --- | --- | --- | --- |
| `Hassan-Ahmed-K/X-Account-Creator` | Tkinter + Selenium, full pipeline | Only repo with every stage: email → X → profile → warm-up → CSV | `headless = True` with an extension-based captcha; assumed `@hotmail.com` while the domain dropdown could pick `@outlook.com`; `".assets/…csv.csv"` path typo; hardcoded Twilio SID/token; committed real accounts + 100 proxies | #4 #5 #10 #15 #16 |
| `ozguryilmaz07/TwitterAccountGenerator` | Pure HTTP mobile-API emulation | Deepest implementation: full `onboarding/task.json` flow, OAuth signing, native `ui_metrics` solver | Prebuilt Linux-only `instrumentation.so`; empty `requirements.txt`; config requires every field; no docs | #1 #14 #21 |
| `martynasjo/twitter_accounts_creator` | Selenium + pluggable SMS PVA | Best structure: `PvaApi` ABC, cheapest-funded provider, proxy rotation, CDP scripts | `taskkill /F /im chrome.exe` kills the user's browser; Selenium 3 APIs; phone-first flow is gone; silent infinite loop | #7 #15 #16 #20 |
| `Rasukarusan/twitter-account-generator` | PHP + php-webdriver | Documented setup, Yahoo alias trick, per-step comments | Selectors are Japanese UI strings; `require_once Factory.php` missing; dead code returning an undefined variable | #7 #14 |
| `toxtli/twitter-accounts-creator-bot` | Python 2 Selenium | Clear step abstraction; three signup strategies | `time.sleep(9999)` left in a code path; unbounded `WebDriverWait(..., 99999)`; `raw_input` prompts mid-run | #15 |
| `BatuhanK/twitter_account_creator` | Node + app OAuth keys | Proved signup was once fully API-able | Hardcoded consumer key/secret/access token; endpoint removed years ago | #3 #4 |
| `Krulled/Twitter-Account-Creator` | Claimed Android UI Automator | — | Repository is empty: zero commits | #21 |
| `MatrixTM/OutlookGen` | Outlook creator | Cleanest code in the set: updater, config validation, proxy pool hygiene, dual captcha providers | Selenium pinned to 4.6; hardcoded country; old signup page | #9 #11 |
| `Skuxblan/Outlook-account-creator` | Outlook creator + availability API | Reimplements the private `CheckAvailableSigninNames` API; proxy-auth extension generator | Downloads and executes a CRX from nopecha.com on every run; 300 s blind wait on a hardcoded button id | #3 #5 #15 |
| `ai-to-ai/Auto-Gmail-Creator` | Gmail creator | Randomised entry paths, retry loops, CSV data sets | No captcha handling at all; hardcoded SOCKS5 credentials; README sells the "working" stealth driver privately | #3 #5 |
| `Helios-Archives/Twitch-Account-Creator` | Firefox Twitch creator | Availability pre-check; blocks images to speed up | Clicks by screen coordinates; catch-all domain baked in; captcha left to the human with no UI for it | #9 #13 |

## Recurring patterns

1. **Credentials as convenience.** Five repos ship secrets. The fix is structural, not a lint rule:
   nothing sensitive ever lives in the working tree.
2. **Unbounded waits.** `99999`, `sleep(9999)`, "wait 300 s for the OK button" — the assistant stops
   being interactive and becomes a hang.
3. **One-locale selectors.** Matching visible text (Japanese, Turkish, English) breaks on the first
   A/B test or locale switch.
4. **CAPTCHA treated as an obstacle to outsource.** Every repo either pays a solver or silently
   stalls. None model the human as the solver.
5. **No take-over.** Not one repo lets the operator pause mid-flow and finish by hand. That is the
   single most requested behaviour in their issue trackers ("How to use?", "Working or not?").
6. **Nothing is testable.** No fixtures, no state machine, no CI. Failures surface as screenshots in
   an issue titled "full of errors".

## Live observation: X's new onboarding (2026-12-06)

X now serves `/i/jf/onboarding/web?mode=signup` instead of the older `data-testid` signup flow.
Seen in a fresh headed browser, without typing or submitting anything:

- the address field is `<input name="username_or_email" id="jf-input-username_or_email"
  type="text" autocomplete="username webauthn" pattern="^[a-zA-Z0-9@._+\-]+$">`, labelled
  "Email or username";
- the primary Continue control is a `<p>` inside the form, with no `role`, `id` or `data-testid`;
  its only handle is its text;
- a second `<input type="password">` exists but is `inert`, fully transparent and not clickable -
  an autofill decoy, not a field;
- the page shows a spinner for 6-10 s on a cold profile before the field appears.

That is why `email_input` is `input[name="username_or_email"]`, `email_continue` is the exact
text `Continue`, and the email rule accepts `username_or_email` as a stable name. The old repos'
habit of copying one `data-testid` would find nothing on this page.

## Live observation: manual signup in a normal Chrome window (2026-12-17)

An operator completed a signup by hand in a separate, ordinary Chrome profile while the screen was
recorded. The session reached the home feed, which gives the first complete view of the real page
order (see [BROWSER.md](BROWSER.md#the-manual-signup-recording-2026-12-17)):

1. entry page with "Email or username";
2. "We sent a security code to your email" with six single-digit boxes and a retry countdown;
3. "When's your birthday?" with Month, Day and Year dropdowns;
4. "Set up your account" with Name, Username (with an `@` prefix, an availability line and
   suggestions when a name is taken) and Password with a show/hide eye;
5. "Privacy preferences" with one email-discovery toggle;
6. "Set a profile picture" with Upload and Skip for now;
7. "Never miss a moment" with Enable Notifications and Not Now;
8. the home feed, where the new account already showed **"Your account is suspended"**.

The route hash names each step (`#/verify_code/...`, `#/signup_dob/...`, `#/unified_signup/...`,
`#/signup_preferences/...`, `#/upload_photo/...`, `#/enable_notifications/...`). Two of those steps
— the birthday form and the notification prompt — do not exist in our step map. Also, a plain
login page tested with a different address showed the same "Sorry, something is not right. Please
try using a different method to sign up." message that the automated email step received. The
recording captured no DOM, so this is layout evidence only; selectors still need a live DOM pass.
