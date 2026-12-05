# Visibility check

"Shadowban" is the popular word, not a status the platform exposes. This tool does not store a
verdict called "shadowbanned". It runs a small set of checks, records what each one returned, and
computes a score from the checks that could actually be measured.

The live half is the driver (#6). What exists today is the decision layer:
`src/consent_signup/visibility.py`. It takes observations and never produces them.

## Vocabulary

| Word | Meaning |
| --- | --- |
| `clear` | the check ran and the account passed it |
| `restricted` | the check ran twice and the restriction reproduced |
| `unknown` | the check could not answer: no eligible post, an unreadable thread, a rate limit, sensitive media |
| `not-measurable` | nothing could be measured, so there is no score |

`restricted` is not `banned`. It describes one logged-out vantage point, not the platform's
internal state.

## Account status

The profile page maps to exactly one status before any check runs:

| Page | Status | Checks run? |
| --- | --- | --- |
| a normal profile | `active` | yes |
| "account suspended" | `suspended` | no |
| "this account does not exist" | `deleted` | no |
| "these posts are protected" | `protected` | no |
| signed out | `logged-out` | no |
| anything unrecognised | `unknown` | no |

An unrecognised page is `unknown`, never `active`: an unreadable profile must not pass the warm-up
gate by accident.

`deleted` is its own status. The issue's list of five statuses omitted it, but the acceptance
item asks suspended, deleted and protected to map separately, so it is a sixth value.

## The checks

| Check | Evidence | `clear` | `restricted` | `unknown` | Confidence |
| --- | --- | --- | --- | --- | --- |
| `search-ban` | up to 10 original posts older than 15 minutes, looked up with `from:<handle>` | at least one eligible post came back | none came back | no eligible post | high |
| `suggestion-ban` | the exact handle in People search | in the top 10 | absent or past 10 | never `unknown` | medium |
| `ghost-ban` | up to 2 replies from the last 7 days, each thread paged to the end | every reply was found | a reply is missing from a thread read to the end | a thread could not be read to the end, or restricts replies | high |
| `deboosting` | the same replies | every reply was in the default view | a reply is present chronologically but absent from the default view, or only behind "Show more replies" | an unreadable thread | high |

Why 15 minutes: the search index lags, so a fresh post proves nothing about searchability. A post
exactly 15 minutes old counts.

Why medium confidence for People: People search only approximates the typeahead, so the top 10 is a
proxy, not the real suggestion list.

Replies are read-only evidence. Nothing is posted, replied to, followed, liked or messaged to test a
check; a test reads the source and fails on any write verb or HTTP method.

## Sensitive media

A media-sensitive setting hides posts from some searches and looks exactly like a search ban.
When it is on:

- it is recorded as its own flag (`sensitive_media: true`);
- `search-ban` is reported as `unknown`, with the reason;
- every other check still runs and still counts.

The flag is never counted as a search ban, and it never becomes a fifth scored check.

## Confirmation

A single bad response must not flip an account.

- A `restricted` result is measured a second time. It is published only when the re-test also says
  `restricted`; otherwise it becomes `unknown` with both answers in the evidence.
- A `clear` that follows a stored `restricted` is measured a second time too. If the clear does not
  reproduce, the restriction stands.
- `unknown` is never re-tested and never published as a pass or a fail.

## Score and health

- The score is the share of **measured** checks that passed: `round(100 * clear / measured)`.
- `unknown` is excluded. It is not a pass and not a fail.
- If nothing was measured, the score is blank and health is `not-measurable`.
- Bands: `good` 80+, `ok` 50-79, `poor` below 50.
- `suspended`, `deleted`, `protected` and `logged-out` override the band: health is the status.

With four checks the possible scores are 0, 25, 50, 75 and 100, so 75 is `ok` and 100 is `good`.
The warm-up gate (#48) starts on `good` or `ok`, requires an override on `poor`, and refuses
`suspended` and `logged-out`.

## The cache

One check per account per 24 hours, plus a deterministic jitter of 0-120 minutes derived from the
account id, so checks do not all fall at the same minute. The cache is a local JSON file:

```json
{
  "accounts": {
    "acc-1": {
      "at": "2026-05-01T12:00:00Z",
      "visibility": {
        "status": "active",
        "score": 75,
        "health": "ok",
        "sensitive_media": false,
        "checks": [
          {"check": "search-ban", "result": "clear", "confidence": "high", "evidence": "3 of 3 eligible post(s) found"}
        ]
      }
    }
  }
}
```

A forced check (`--health <id>`) ignores the cache once and records a new timestamp. The cache stores
the account id, the timestamp and the checks; never a post body, a screenshot or a cookie.

## What cannot be detected

- **Ranking.** Search-visible is not the same as reachable. A post can pass every check and still be
  ranked down. Measuring ranking needs data this tool does not have.
- **Reply deboosting outside the two sampled replies.** Two replies are a sample, not a census.
- **A restriction that only affects logged-in users.** Every check runs from one logged-out
  vantage point.
- **A brand-new account with no eligible posts or replies.** That is `unknown`, by design.
- **Anything the page does not show.** A login wall, a rate limit or a partial page is `unknown`.

## Commands

There is no CLI yet. `--health` needs the account record and the visible driver, so it lands with
the run layer. The library entry points are:

```python
from consent_signup.visibility import Status, assess, search_ban

visibility = assess(
    Status.ACTIVE,
    checks={"search-ban": lambda: search_ban(posts, found_ids, now=now)},
    at=now,
)
print(visibility.health, visibility.score)
```

## Tests

```console
$ pytest tests/test_visibility.py -q
65 passed
```

The suite covers every status mapping, the 15-minute boundary, original-post filtering, the
ten-post and two-reply limits, the 7-day reply window, every `clear`/`restricted`/`unknown` path for
the four checks, the confirmation rule in both directions, sensitive media, the score excluding
`unknown`, the band edges, the status overrides, the cache window and jitter, the serialised record,
and the absence of any write action.
