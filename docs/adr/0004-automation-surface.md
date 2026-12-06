# ADR-0004 — Automation surface: headed Playwright, one profile per run

- **Status:** accepted — 2026-12-06 (proposed 2026-12-03)
- **Date:** 2026-12-06
- **Deciders:** maintainers, reviewers
- **Issue:** #8

## Context

Three approaches appear in the audited code:

1. **Selenium + chromedriver.** Nine of eleven repositories. Breaks on every driver/Chrome version
   mismatch, and `navigator.webdriver` is the first thing a challenge checks.
2. **Attach to a user-launched Chrome over CDP.** One repository
   (`martynasjo/twitter_accounts_creator`) does this with `--remote-debugging-port=9222`, then
   injects five scripts via `Page.addScriptToEvaluateOnNewDocument`. Best anti-detection result in
   the set — but it also runs `taskkill /F /im chrome.exe`, which terminates the operator's browser.
3. **No browser at all.** `ozguryilmaz07` reimplements the mobile app API, including a native
   `ui_metrics` solver. Deepest implementation, and it only works on Linux because of a prebuilt
   `.so`.

## Spike results (2026-12-06)

Both candidates were run headed on Windows against the same page, X's public signup entry
(`https://x.com/i/flow/signup`, which redirects to `/i/jf/onboarding/web?mode=signup`). The script
only navigated, waited for the address field, read its attributes and took a screenshot. Nothing
was typed, clicked or submitted.

| | Playwright 1.62.0 | Selenium 4.54.0 |
| --- | --- | --- |
| Browser | system Chrome 158.0.8127.108 (`channel="chrome"`) | system Chrome 158.0.8127.108, chromedriver 158.0.8127.107 |
| Launch to a usable window | 0.58 s | 21.65 s on the first run (Selenium Manager resolved and downloaded the matching driver); later runs reuse it |
| Navigation to `domcontentloaded` | 6.64 s | 7.56 s |
| Address field found | after 10.26 s (cold profile, spinner first) | after 7.56 s |
| Field facts | `id=jf-input-username_or_email`, `pattern=^[a-zA-Z0-9@._+\-]+$`, visible | identical |
| "Continue" nodes | 2, first hidden | 2, first hidden |
| Auto-waiting | built into locators: visible, enabled and stable before an action | explicit `WebDriverWait` plus expected conditions; a bare `find_element` is immediate |
| Visible window | yes | yes |
| Hand control to the operator | stop issuing commands; the page stays live and clickable | stop issuing commands; the page stays live and clickable |
| Dependency weight | `playwright` 1.62.0 wheel plus one browser download (~150 MB) | `selenium` 4.54.0 plus a driver binary per browser version |
| Telemetry | none observed | sends an anonymous stats event to `plausible.io` on start (an error appeared when the network blocked it) |
| Failure message | typed `Error` naming the locator, with the call log | `NoSuchElementException` or `TimeoutException` with a Python stack |

Two facts mattered more than the timings:

1. **The bundled browser was not installed.** Playwright 1.62.0 expected
   `ms-playwright/chromium-1234`, while the machine had `chromium-1255`. `channel="chrome"` launched
   the installed Chrome in 0.58 s; `playwright install chromium` remains the reproducible path.
2. **Selenium's first launch is a download.** Selenium Manager fetched chromedriver 158.0.8127.107,
   so the first launch took 21.65 s. That is a one-time cost, but it is a network dependency on the
   first run, and the driver must match the browser again after every Chrome update.

The deciding requirement is not speed: it is handing the page to a human cleanly. Both tools can do
that by simply not issuing a command. Playwright wins because it is already the declared extra, its
auto-waiting removes the `sleep()`-shaped defect this project exists to avoid, and it has no
telemetry. Selenium is not rejected on capability; it is rejected on churn (driver/browser
matching) and because it would add a second automation dependency for no gain.

## Decision

Use **headed Playwright with a persistent context per run**:

- `playwright` is the only automation dependency, and stays an optional extra;
- a dedicated user-data directory under `.runs/<run_id>/profile`, deleted on reset;
- a visible window at a normal size, never off-screen, never `--headless`;
- no `navigator.webdriver` patching, no CDP script injection, no user-agent spoofing;
- one browser, one context, one page at a time;
- the driver waits for a condition (field present and visible, button enabled), never a fixed sleep;
- the driver tries the bundled Chromium first and falls back to the installed Chrome; if neither is
  available it stops with the install command instead of downloading anything silently.

The operator is watching. There is nothing to hide from them, so there is no reason to look like a
different browser.

## Alternatives considered

- **Attach to the operator's own Chrome.** Rejected: a bug can close or modify their real profile.
  If this is ever offered it must be opt-in, must not kill the process, and must use a separate
  profile directory.
- **API reimplementation.** Rejected for v1: unreviewable binary, platform-specific, and it removes
  the operator from the flow entirely, which contradicts ADR-0003.
- **Selenium 4.** Not rejected on capability, only on churn. Playwright's auto-waiting removes a
  class of `sleep()`-shaped bugs, which is the specific defect this project exists to avoid. The
  spike also showed a first-run driver download and a telemetry call that Playwright does not make.

## Consequences

- `playwright` stays an optional extra; the base package remains dependency-free.
- Setup is `pip install -e ".[browser]"` plus `playwright install chromium`; the system-Chrome
  fallback is documented for machines that already have Chrome.
- No test launches a browser: the driver is tested against a fake page (see `docs/TESTING.md`), so
  the `browser` extra is not a CI dependency.
- If Playwright proves unusable on a target platform, this ADR is superseded rather than silently
  ignored.
