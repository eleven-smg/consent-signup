# xray - read-only account research

`xray` answers one question: **what is this growing account actually doing?** You point it at one
public account, it records the public facts, and everything after that is local arithmetic and an
optional brief for a model you choose.

It is the mirror image of the signup assistant. It never opens a browser on its own, never posts,
follows, likes or messages, and **never downloads media**. A profile picture, a video or a carousel
is recorded as a shape (`kind`, width, height, duration), never as a file.

## What it stores

```
data/research/<handle>/
  profile.json          newest public profile
  posts.jsonl           every post ever sampled, de-duplicated by id
  samples/<stamp>.json  a small growth snapshot (counts and post ids)
```

Captions and public counts only. No media bytes, no avatars, no cookies, no page HTML. Re-sampling
appends a snapshot, so growth can be measured later without losing the first one.

## Commands

```console
$ xray sample --from fixture.json        # import a capture; live mode needs the browser layer
$ xray show HANDLE                       # the profile and the last three posts, redacted
$ xray list                              # handles in the store
$ xray report HANDLE [--json]            # engagement, cadence, formats, hooks, outliers
$ xray compare A B [--json]              # two reports side by side
$ xray brief HANDLE [--out brief.md]     # the redacted prompt, ready for your model
```

`xray sample HANDLE` (live) refuses with a clear message until the visible browser layer exists
(#6/#14). Everything above works offline from a fixture.

## About this account, honestly

X shows **About this account** only for some accounts. `based_in_source` records where a place came
from:

| Value | Meaning |
| --- | --- |
| `about-panel` | read from the About this account panel |
| `profile-field` | read from the free-text location field |
| `unknown` | nowhere; local time stays unknown |

A country is never inferred from a language, a name or a flag emoji. The country-to-zone table in
`report.py` is deliberately small and explicit; an unrecognised place prints `unknown` instead of
guessing UTC.

## A real report

```console
$ xray report growthdemo
@growthdemo
followers  2400   posts sampled  6
zone       Australia/Sydney  (source: about-panel)
window     2026-11-02T23:40:00Z .. 2026-11-15T10:00:00Z

engagement (per follower)
  median 0.0721  p10 0.0267  p90 0.17  n 5  missing 1
  views median 3.1667  n 4

cadence
  posts/week 3.3788  median gap h 59.75  longest gap h 85.75
  top local slots: none (need at least two posts per hour)

formats
  carousel n 1   share 0.17  median eng 0.0267  median caption 33
  image    n 1   share 0.17  median eng 0.0467  median caption 41
  text     n 3   share 0.50  median eng 0.1358  median caption 22
  video    n 1   share 0.17  median eng 0.0721  median caption 36

hooks
  question    1
  number      1
  list        0
  how-to      1
  cta         0
  bold-claim  2
  story       0
  other       1

outliers (top decile)
  n 1  threshold 0.17
  formats: text=1
  hooks: question=1
  caption_buckets: 1-80=1
  local_hours: 8=1

growth
  single sample: no growth signal
```

Every block prints `n`. A median over four posts is not a trend, and the report says so by showing
the count next to the number. A missing metric is `None` and is counted as `missing`; it is never
treated as zero.

### Times

Each post stores UTC. The report converts to the account's local zone when it is known, and the
brief can be read against West Africa Time (UTC+1). A post at `23:40Z` is `00:40` the next day in
WAT and `10:40` the next day in Sydney. The report prints the window in UTC so there is one
unambiguous source.

### Hooks

The first line is bucketed by a small, printed rule: question, number, list, how-to, CTA,
bold-claim, story, other. The rule that fired is available in the code and in `hook_of()`. No model
is involved, so the same caption always gets the same bucket.

## The brief

```console
$ xray brief growthdemo --out brief.md
wrote brief.md  (5 caption(s), 3188 bytes)
review before sending: redaction is defence in depth, not a guarantee
```

The brief contains:

- the computed facts, not the raw sample;
- at most 30 representative captions, first line only, 200 characters each, handles and links
  replaced;
- six questions: pillars, hooks, cadence, formats, three things not to copy, and a seven-day plan;
- the rule **"describe the pattern, do not copy the posts"**.

The tool never calls a model. `analyse(brief, provider)` takes a function, so provider choice, cost
and keys stay with the operator. The written file is never uploaded.

## Limits

- Live sampling is not wired yet; the offline pipeline is complete and tested.
- The timezone table covers common countries only. An unknown place is `unknown`.
- Hook buckets are heuristics, not judgements. Read them as a first sort.
- Percentiles are nearest-rank, so every value is an observed value. With fewer than ten posts,
  treat them as anecdotes.
- Redaction is defence in depth, not a guarantee. Read the brief before sending it anywhere.

## Tests

```console
$ pytest tests/test_lab.py -q
25 passed
```

The suite covers parsing, store round-trips, no-media-bytes, missing counts, timezone mapping,
median/percentile arithmetic, the next-day WAT conversion, format and hook buckets, growth needing
two samples, brief bounds and redaction, and the CLI exit codes.
