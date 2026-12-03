# ADR-0004 — Automation surface: headed Playwright, one profile per run

- **Status:** proposed — open for comment in issue #8
- **Date:** 2026-12-03
- **Deciders:** maintainers, reviewers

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

## Decision (proposed)

Use **headed Playwright with a persistent context per run**:

- a dedicated user-data directory under `.runs/<run_id>/profile`, deleted on reset;
- a visible window at a normal size, never off-screen, never `--headless`;
- no `navigator.webdriver` patching, no CDP script injection, no user-agent spoofing;
- one browser, one context, one page at a time.

The operator is watching. There is nothing to hide from them, so there is no reason to look like a
different browser.

## Alternatives considered

- **Attach to the operator's own Chrome.** Rejected: a bug can close or modify their real profile.
  If this is ever offered it must be opt-in, must not kill the process, and must use a separate
  profile directory.
- **API reimplementation.** Rejected for v1: unreviewable binary, platform-specific, and it removes
  the operator from the flow entirely, which contradicts ADR-0003.
- **Selenium 4.** Not rejected on capability, only on churn. Playwright's auto-waiting removes a
  class of `sleep()`-shaped bugs, which is the specific defect this project exists to avoid.

## Consequences

- `playwright` stays an optional extra; the base package remains dependency-free.
- Browser installation (`playwright install chromium`) becomes a documented setup step and a
  troubleshooting entry.
- If Playwright proves unusable on a target platform, this ADR is superseded rather than silently
  ignored.
