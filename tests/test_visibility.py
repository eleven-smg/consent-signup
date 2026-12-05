from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from consent_signup.visibility import (
    CACHE_HOURS,
    CHECK_NAMES,
    MIN_POST_AGE,
    REPLY_LIMIT,
    SEARCH_LIMIT,
    Band,
    CheckResult,
    Confidence,
    Post,
    Reply,
    Result,
    Status,
    ThreadRead,
    Visibility,
    VisibilityCache,
    account_status,
    assess,
    deboosting,
    eligible_posts,
    ghost_ban,
    jitter_for,
    render_visibility,
    search_ban,
    suggestion_ban,
)

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)


def post(post_id: str, *, minutes: int = 60, **flags: bool) -> Post:
    return Post(post_id=post_id, created_at=NOW - timedelta(minutes=minutes), **flags)


def reply(reply_id: str, thread_id: str = "t1", *, days: int = 1, **flags: bool) -> Reply:
    return Reply(
        reply_id=reply_id,
        thread_id=thread_id,
        created_at=NOW - timedelta(days=days),
        **flags,
    )


def thread(thread_id: str = "t1", *, complete: bool = True, restricts: bool = False) -> ThreadRead:
    return ThreadRead(thread_id=thread_id, complete=complete, restricts_replies=restricts)


def stub(*results: CheckResult):
    """A measurement that returns the next prepared result on each call."""
    queue = list(results)

    def measure() -> CheckResult:
        return queue.pop(0)

    return measure


# ------------------------------------------------------------------ status


@pytest.mark.parametrize(
    ("page", "expected"),
    [
        ("active", Status.ACTIVE),
        ("Suspended", Status.SUSPENDED),
        ("deleted", Status.DELETED),
        ("protected", Status.PROTECTED),
        ("logged-out", Status.LOGGED_OUT),
        ("logged out", Status.LOGGED_OUT),
        ("Account not found", Status.UNKNOWN),
        ("", Status.UNKNOWN),
    ],
)
def test_the_profile_page_maps_to_one_status(page: str, expected: Status) -> None:
    assert account_status(page) is expected


def test_an_unreadable_page_is_unknown_not_active() -> None:
    assert account_status("something new") is Status.UNKNOWN


# ------------------------------------------------------------------ search ban


def test_a_post_that_never_comes_back_from_search_is_restricted() -> None:
    result = search_ban([post("p1")], [], now=NOW)

    assert result.check == "search-ban"
    assert result.result is Result.RESTRICTED
    assert "none of 1" in result.evidence


def test_a_post_that_comes_back_from_search_is_clear() -> None:
    result = search_ban([post("p1"), post("p2")], ["p2"], now=NOW)

    assert result.result is Result.CLEAR
    assert "1 of 2" in result.evidence


def test_a_post_younger_than_fifteen_minutes_is_not_evidence() -> None:
    young = post("p1", minutes=14)

    result = search_ban([young], [], now=NOW)

    assert result.result is Result.UNKNOWN
    assert "older than 15 minutes" in result.evidence


def test_a_post_exactly_fifteen_minutes_old_is_evidence() -> None:
    boundary = Post(post_id="p1", created_at=NOW - MIN_POST_AGE)

    assert search_ban([boundary], [], now=NOW).result is Result.RESTRICTED


def test_only_original_posts_are_evidence() -> None:
    posts = [
        post("reply", is_reply=True),
        post("repost", is_repost=True),
        post("quote", is_quote=True),
        post("ad", is_ad=True),
    ]

    result = search_ban(posts, [], now=NOW)

    assert result.result is Result.UNKNOWN


def test_at_most_ten_posts_are_used_newest_first() -> None:
    posts = [post(f"p{n}", minutes=60 + n) for n in range(15)]

    evidence = eligible_posts(posts, now=NOW)

    assert len(evidence) == SEARCH_LIMIT
    assert [item.post_id for item in evidence] == [f"p{n}" for n in range(10)]


# ------------------------------------------------------------------ suggestion ban


def test_an_absent_people_result_is_restricted_with_medium_confidence() -> None:
    result = suggestion_ban(None)

    assert result.result is Result.RESTRICTED
    assert result.confidence is Confidence.MEDIUM
    assert "absent" in result.evidence


def test_a_handle_at_position_eleven_is_restricted() -> None:
    assert suggestion_ban(11).result is Result.RESTRICTED


def test_a_handle_in_the_top_ten_is_clear() -> None:
    result = suggestion_ban(3)

    assert result.result is Result.CLEAR
    assert result.confidence is Confidence.MEDIUM


def test_a_people_result_cannot_claim_high_confidence() -> None:
    with pytest.raises(ValueError, match="medium confidence"):
        CheckResult("suggestion-ban", Result.CLEAR, Confidence.HIGH)


# ------------------------------------------------------------------ ghost ban


def test_a_reply_missing_from_a_thread_read_to_the_end_is_restricted() -> None:
    result = ghost_ban([reply("r1")], [thread()], now=NOW)

    assert result.result is Result.RESTRICTED
    assert "r1" in result.evidence


def test_a_reply_behind_show_more_is_not_a_ghost_ban() -> None:
    hidden = reply("r1", behind_show_more=True)

    result = ghost_ban([hidden], [thread()], now=NOW)

    assert result.result is Result.CLEAR


def test_a_thread_that_cannot_be_read_to_the_end_is_unknown() -> None:
    result = ghost_ban([reply("r1")], [thread(complete=False)], now=NOW)

    assert result.result is Result.UNKNOWN


def test_a_thread_that_restricts_replies_is_unknown() -> None:
    result = ghost_ban([reply("r1")], [thread(restricts=True)], now=NOW)

    assert result.result is Result.UNKNOWN


def test_a_missing_thread_read_is_unknown() -> None:
    assert ghost_ban([reply("r1")], [], now=NOW).result is Result.UNKNOWN


def test_only_two_recent_replies_are_checked() -> None:
    replies = [reply(f"r{n}", days=1) for n in range(5)]

    assert len(replies) == 5
    result = ghost_ban(replies, [thread()], now=NOW)
    assert result.result is Result.RESTRICTED
    assert REPLY_LIMIT == 2


def test_a_reply_older_than_seven_days_is_not_checked() -> None:
    old = reply("r1", days=8)

    assert ghost_ban([old], [thread()], now=NOW).result is Result.UNKNOWN


def test_a_visible_reply_is_clear() -> None:
    assert (
        ghost_ban([reply("r1", in_default_view=True)], [thread()], now=NOW).result is Result.CLEAR
    )


# ------------------------------------------------------------------ deboosting


def test_a_reply_in_chronological_order_but_absent_from_default_is_restricted() -> None:
    hidden = reply("r1", in_chronological_view=True)

    result = deboosting([hidden], [thread()], now=NOW)

    assert result.result is Result.RESTRICTED
    assert "absent from the default view" in result.evidence


def test_a_reply_only_behind_show_more_is_restricted() -> None:
    hidden = reply("r1", in_chronological_view=True, behind_show_more=True)

    result = deboosting([hidden], [thread()], now=NOW)

    assert result.result is Result.RESTRICTED
    assert "Show more replies" in result.evidence


def test_a_reply_in_the_default_view_is_not_deboosted() -> None:
    visible = reply("r1", in_default_view=True, in_chronological_view=True)

    assert deboosting([visible], [thread()], now=NOW).result is Result.CLEAR


def test_deboosting_on_an_unreadable_thread_is_unknown() -> None:
    hidden = reply("r1", in_chronological_view=True)

    assert deboosting([hidden], [thread(complete=False)], now=NOW).result is Result.UNKNOWN


# ------------------------------------------------------------------ confirmation


def test_a_restriction_reproduced_by_the_re_test_is_published() -> None:
    restricted = CheckResult("search-ban", Result.RESTRICTED, evidence="none found")
    visibility = assess(
        Status.ACTIVE,
        checks={"search-ban": stub(restricted, restricted)},
        at=NOW,
    )

    assert visibility.checks[0].result is Result.RESTRICTED


def test_a_restriction_that_does_not_reproduce_is_unknown() -> None:
    restricted = CheckResult("search-ban", Result.RESTRICTED, evidence="none found")
    clear = CheckResult("search-ban", Result.CLEAR, evidence="found on re-test")
    visibility = assess(
        Status.ACTIVE,
        checks={"search-ban": stub(restricted, clear)},
        at=NOW,
    )

    assert visibility.checks[0].result is Result.UNKNOWN
    assert "not published" in visibility.checks[0].evidence


def test_a_clear_with_no_prior_restriction_is_not_re_tested() -> None:
    clear = CheckResult("search-ban", Result.CLEAR)
    measure = stub(clear)
    visibility = assess(Status.ACTIVE, checks={"search-ban": measure}, at=NOW)

    assert visibility.checks[0].result is Result.CLEAR


def test_a_clearing_restriction_is_re_tested_and_stays_restricted_if_it_fails() -> None:
    clear = CheckResult("search-ban", Result.CLEAR, evidence="found")
    restricted = CheckResult("search-ban", Result.RESTRICTED, evidence="gone again")
    visibility = assess(
        Status.ACTIVE,
        checks={"search-ban": stub(clear, restricted)},
        previous={"search-ban": Result.RESTRICTED},
        at=NOW,
    )

    assert visibility.checks[0].result is Result.RESTRICTED
    assert "did not reproduce" in visibility.checks[0].evidence


def test_a_clearing_restriction_that_reproduces_is_published_as_clear() -> None:
    clear = CheckResult("search-ban", Result.CLEAR, evidence="found")
    visibility = assess(
        Status.ACTIVE,
        checks={"search-ban": stub(clear, clear)},
        previous={"search-ban": Result.RESTRICTED},
        at=NOW,
    )

    assert visibility.checks[0].result is Result.CLEAR


def test_a_measurement_must_answer_its_own_check() -> None:
    wrong = CheckResult("ghost-ban", Result.CLEAR)

    with pytest.raises(ValueError, match="returned a result for"):
        assess(Status.ACTIVE, checks={"search-ban": stub(wrong)}, at=NOW)


# ------------------------------------------------------------------ sensitive media


def test_sensitive_media_is_a_flag_and_search_ban_becomes_unknown() -> None:
    visibility = assess(
        Status.ACTIVE,
        checks={"search-ban": stub(CheckResult("search-ban", Result.RESTRICTED))},
        sensitive_media=True,
        at=NOW,
    )

    assert visibility.sensitive_media is True
    assert visibility.checks[0].result is Result.UNKNOWN
    assert "sensitive media" in visibility.checks[0].evidence


def test_sensitive_media_does_not_hide_a_ghost_ban() -> None:
    visibility = assess(
        Status.ACTIVE,
        checks={
            "ghost-ban": stub(
                CheckResult("ghost-ban", Result.RESTRICTED),
                CheckResult("ghost-ban", Result.RESTRICTED),
            )
        },
        sensitive_media=True,
        at=NOW,
    )

    assert visibility.checks[0].result is Result.RESTRICTED


# ------------------------------------------------------------------ score and band


def test_unknown_is_excluded_from_the_score() -> None:
    visibility = Visibility(
        status=Status.ACTIVE,
        checks=(
            CheckResult("search-ban", Result.CLEAR),
            CheckResult("suggestion-ban", Result.UNKNOWN, Confidence.MEDIUM),
            CheckResult("ghost-ban", Result.RESTRICTED),
        ),
        sensitive_media=False,
        at=NOW,
    )

    assert len(visibility.measured) == 2
    assert visibility.score == 50
    assert visibility.band is Band.OK


def test_nothing_measured_is_a_blank_score() -> None:
    visibility = Visibility(
        status=Status.ACTIVE,
        checks=(CheckResult("search-ban", Result.UNKNOWN),),
        sensitive_media=False,
        at=NOW,
    )

    assert visibility.score is None
    assert visibility.band is None
    assert visibility.health == "not-measurable"


def test_a_full_pass_is_good_and_three_of_four_is_ok() -> None:
    clear = tuple(
        CheckResult(
            name,
            Result.CLEAR,
            Confidence.MEDIUM if name == "suggestion-ban" else Confidence.HIGH,
        )
        for name in CHECK_NAMES
    )
    one_restricted = clear[:-1] + (CheckResult("deboosting", Result.RESTRICTED),)

    assert Visibility(Status.ACTIVE, clear, False, NOW).score == 100
    assert Visibility(Status.ACTIVE, clear, False, NOW).band is Band.GOOD
    assert Visibility(Status.ACTIVE, one_restricted, False, NOW).score == 75
    assert Visibility(Status.ACTIVE, one_restricted, False, NOW).band is Band.OK


def test_fifty_percent_is_ok_and_below_it_is_poor() -> None:
    ok = Visibility(
        Status.ACTIVE,
        (CheckResult("search-ban", Result.CLEAR), CheckResult("ghost-ban", Result.RESTRICTED)),
        False,
        NOW,
    )
    poor = Visibility(
        Status.ACTIVE,
        (
            CheckResult("search-ban", Result.CLEAR),
            CheckResult("ghost-ban", Result.RESTRICTED),
            CheckResult("deboosting", Result.RESTRICTED),
        ),
        False,
        NOW,
    )

    assert ok.band is Band.OK
    assert poor.score == 33
    assert poor.band is Band.POOR


@pytest.mark.parametrize(
    "status",
    [Status.SUSPENDED, Status.DELETED, Status.PROTECTED, Status.LOGGED_OUT],
)
def test_a_non_active_status_overrides_the_band(status: Status) -> None:
    visibility = Visibility(status=status, checks=(), sensitive_media=False, at=NOW)

    assert visibility.band is None
    assert visibility.health == status.value


def test_a_non_active_status_runs_no_checks() -> None:
    def explode() -> CheckResult:
        raise AssertionError("no check should run")

    visibility = assess(Status.SUSPENDED, checks={"search-ban": explode}, at=NOW)

    assert visibility.checks == ()


def test_a_non_active_status_cannot_carry_checks() -> None:
    with pytest.raises(ValueError, match="does not run the checks"):
        Visibility(Status.PROTECTED, (CheckResult("search-ban", Result.CLEAR),), False, NOW)


# ------------------------------------------------------------------ serialisation


def test_the_record_stores_the_checks_not_a_boolean() -> None:
    visibility = assess(
        Status.ACTIVE,
        checks={"search-ban": stub(CheckResult("search-ban", Result.CLEAR))},
        at=NOW,
    )

    payload = visibility.to_dict()

    assert "shadowbanned" not in payload
    assert payload["status"] == "active"
    assert payload["checks"][0]["check"] == "search-ban"
    assert payload["checks"][0]["confidence"] == "high"
    assert payload["at"] == "2026-05-01T12:00:00Z"


def test_a_record_round_trips() -> None:
    visibility = assess(
        Status.ACTIVE,
        checks={
            "search-ban": stub(CheckResult("search-ban", Result.CLEAR)),
            "suggestion-ban": stub(
                CheckResult("suggestion-ban", Result.RESTRICTED, Confidence.MEDIUM),
                CheckResult("suggestion-ban", Result.RESTRICTED, Confidence.MEDIUM),
            ),
        },
        at=NOW,
    )

    assert Visibility.from_dict(visibility.to_dict()) == visibility


def test_a_naive_timestamp_is_refused() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        Visibility(Status.ACTIVE, (), False, datetime(2026, 5, 1, 12, 0))


def test_a_post_needs_an_id_and_a_timezone() -> None:
    with pytest.raises(ValueError, match="needs an id"):
        Post(post_id=" ", created_at=NOW)
    with pytest.raises(ValueError, match="timezone-aware"):
        Post(post_id="p1", created_at=datetime(2026, 5, 1, 12, 0))


def test_an_unknown_check_name_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown check"):
        CheckResult("ranking", Result.CLEAR)


# ------------------------------------------------------------------ the cache


def test_a_fresh_account_is_due(tmp_path: Path) -> None:
    cache = VisibilityCache(tmp_path / "visibility.json")

    assert cache.due("acc-1", now=NOW) is True


def test_a_second_check_within_the_window_is_not_due(tmp_path: Path) -> None:
    cache = VisibilityCache(tmp_path / "visibility.json")
    visibility = Visibility(Status.ACTIVE, (), False, NOW)
    cache.record("acc-1", visibility)

    assert cache.due("acc-1", now=NOW + timedelta(hours=1)) is False


def test_the_window_is_one_day_plus_a_deterministic_jitter(tmp_path: Path) -> None:
    cache = VisibilityCache(tmp_path / "visibility.json")
    cache.record("acc-1", Visibility(Status.ACTIVE, (), False, NOW))
    jitter = jitter_for("acc-1")

    assert timedelta(hours=CACHE_HOURS) <= timedelta(hours=CACHE_HOURS) + jitter
    assert cache.due("acc-1", now=NOW + timedelta(hours=CACHE_HOURS) + jitter) is True
    assert cache.due("acc-1", now=NOW + timedelta(hours=CACHE_HOURS)) is False


def test_the_jitter_is_stable_and_differs_between_accounts() -> None:
    assert jitter_for("acc-1") == jitter_for("acc-1")
    assert jitter_for("acc-1") != jitter_for("acc-2")
    assert timedelta(0) <= jitter_for("acc-1") <= timedelta(minutes=120)


def test_force_ignores_the_cache_once(tmp_path: Path) -> None:
    cache = VisibilityCache(tmp_path / "visibility.json")
    cache.record("acc-1", Visibility(Status.ACTIVE, (), False, NOW))

    assert cache.due("acc-1", now=NOW, force=True) is True
    assert cache.due("acc-1", now=NOW) is False


def test_a_recorded_check_survives_a_reload(tmp_path: Path) -> None:
    path = tmp_path / "visibility.json"
    visibility = assess(
        Status.ACTIVE,
        checks={"search-ban": stub(CheckResult("search-ban", Result.CLEAR))},
        at=NOW,
    )
    VisibilityCache(path).record("acc-1", visibility)

    entry = VisibilityCache(path).get("acc-1")

    assert entry is not None
    assert entry.account_id == "acc-1"
    assert entry.visibility == visibility


def test_the_cache_file_holds_no_boolean_verdict(tmp_path: Path) -> None:
    path = tmp_path / "visibility.json"
    VisibilityCache(path).record("acc-1", Visibility(Status.ACTIVE, (), False, NOW))

    payload = json.loads(path.read_text(encoding="utf-8"))

    assert "shadowbanned" not in json.dumps(payload)
    assert payload["accounts"]["acc-1"]["visibility"]["checks"] == []


def test_an_empty_account_id_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="account id"):
        VisibilityCache(tmp_path / "v.json").record("  ", Visibility(Status.ACTIVE, (), False, NOW))


def test_a_cache_file_that_is_not_an_object_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "visibility.json"
    path.write_text("[]", encoding="utf-8")

    with pytest.raises(ValueError, match="must be an object"):
        VisibilityCache(path).due("acc-1", now=NOW)


# ------------------------------------------------------------------ no write path


def test_the_module_has_no_write_action() -> None:
    repo = Path(__file__).resolve().parents[1]
    text = (repo / "src" / "consent_signup" / "visibility.py").read_text(encoding="utf-8")

    for word in ('"POST"', '"PUT"', '"DELETE"', "requests.", "urlopen", "http://", "https://"):
        assert word not in text
    for verb in ("def follow", "def like", "def reply", "def post_status", "def message"):
        assert verb not in text


# ------------------------------------------------------------------ the report


def test_the_report_never_prints_a_verdict_word() -> None:
    visibility = Visibility(
        Status.ACTIVE,
        (
            CheckResult("search-ban", Result.RESTRICTED, evidence="none found"),
            CheckResult("suggestion-ban", Result.UNKNOWN, Confidence.MEDIUM),
        ),
        True,
        NOW,
    )

    text = render_visibility(visibility)

    assert "status active" in text
    assert "health poor" in text
    assert "search-ban" in text and "restricted" in text
    assert "sensitive media is on" in text
    assert "banned" not in text.replace("search-ban", "").replace("ghost-ban", "")
