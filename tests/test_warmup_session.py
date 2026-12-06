from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from consent_signup.warmup.session import (
    E_WARMUP_APPROVAL,
    E_WARMUP_CAP,
    E_WARMUP_HEALTH,
    E_WARMUP_REFERENCE_PRIVATE,
    FOLLOW_SOURCES,
    LIKE_SURFACES,
    MAX_ACTIONS,
    MAX_FOLLOWS,
    MAX_LIKES,
    Count,
    FeedItem,
    FeedSnapshot,
    FollowSources,
    Progress,
    ReferenceList,
    SessionError,
    SessionPlan,
    Target,
    approve,
    check_health,
    is_approved,
    like_pool,
    pick,
    require_approval,
    resolve,
)


def counts(plan: SessionPlan, *, follows: int = 3, likes: int = 5) -> SessionPlan:
    return plan


def plan_with(
    *,
    mode: str = "ask",
    follows: int = 3,
    likes: int = 5,
    follow_sources: tuple[str, ...] = ("saved_pool",),
    like_surfaces: tuple[str, ...] = ("home_first",),
    pick_mode: str = "first_n",
    positions: tuple[int, ...] = (),
    allow_sensitive: bool = False,
) -> SessionPlan:
    return SessionPlan(
        mode=mode,
        follows_count=Count(mode="fixed", value=follows),
        likes_count=Count(mode="fixed", value=likes),
        follow_sources=follow_sources,
        like_surfaces=like_surfaces,
        pick_mode=pick_mode,
        positions=positions,
        allow_sensitive=allow_sensitive,
    )


def sources(**kwargs) -> FollowSources:
    kwargs.setdefault("saved_pool", ("@alpha", "@beta", "@gamma", "@delta"))
    return FollowSources(**kwargs)


def feed(*items: FeedItem, surface: str = "home_first") -> FeedSnapshot:
    return FeedSnapshot(surface=surface, items=tuple(items))


# ------------------------------------------------------------------ counts


def test_fixed_is_exact() -> None:
    count = Count(mode="fixed", value=5)
    assert count.resolve(random.Random(1)) == 5
    assert count.maximum() == 5


def test_choices_only_returns_listed_values() -> None:
    choices = (1, 3, 5, 7)
    count = Count(mode="choices", choices=choices)
    rng = random.Random(42)
    assert {count.resolve(rng) for _ in range(200)} <= set(choices)
    assert {count.resolve(rng) for _ in range(200)} == set(choices)
    assert count.maximum() == 7


def test_range_is_uniform_inside_min_and_max() -> None:
    count = Count(mode="range", min=1, max=5)
    rng = random.Random(7)
    draws = [count.resolve(rng) for _ in range(5000)]

    assert set(draws) == {1, 2, 3, 4, 5}
    for value in range(1, 6):
        share = draws.count(value) / len(draws)
        assert 0.15 < share < 0.25, f"{value} appeared {share:.2%}"
    assert count.maximum() == 5


def test_a_zero_count_is_a_skip_not_a_failure() -> None:
    assert Count(mode="fixed", value=0).is_zero() is True
    assert Count(mode="range", min=0, max=0).is_zero() is True
    assert Count(mode="fixed", value=1).is_zero() is False


@pytest.mark.parametrize(
    "count",
    [
        Count(mode="range", min=1, max=5),
        Count(mode="choices", choices=(1, 3, 5)),
        Count(mode="fixed", value=5),
    ],
)
def test_the_count_object_is_reproducible(count: Count) -> None:
    assert count.resolve(random.Random(9)) == count.resolve(random.Random(9))


def test_a_range_with_a_negative_min_is_refused() -> None:
    with pytest.raises(ValueError, match="0 <= min <= max"):
        Count(mode="range", min=-1, max=5)


def test_an_empty_choice_list_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one choice"):
        Count(mode="choices", choices=())


# ------------------------------------------------------------------ pick modes


def test_first_n_takes_the_load_order() -> None:
    items = ["a", "b", "c", "d"]
    assert pick(items, 3, mode="first_n", rng=random.Random(1)) == ("a", "b", "c")


def test_random_n_takes_distinct_items() -> None:
    items = ["a", "b", "c", "d", "e"]
    chosen = pick(items, 3, mode="random_n", rng=random.Random(1))

    assert len(chosen) == 3
    assert len(set(chosen)) == 3
    assert set(chosen) <= set(items)


def test_random_n_is_seeded() -> None:
    items = [str(index) for index in range(20)]
    first = pick(items, 5, mode="random_n", rng=random.Random(11))
    second = pick(items, 5, mode="random_n", rng=random.Random(11))

    assert first == second


def test_positions_take_the_1_based_positions() -> None:
    items = ["a", "b", "c", "d", "e", "f", "g"]
    assert pick(items, 4, mode="positions", positions=(1, 3, 5, 7), rng=random.Random(1)) == (
        "a",
        "c",
        "e",
        "g",
    )


def test_positions_outside_the_list_are_ignored() -> None:
    assert pick(["a", "b"], 3, mode="positions", positions=(1, 3, 5), rng=random.Random(1)) == (
        "a",
    )


def test_a_zero_pick_returns_nothing() -> None:
    assert pick(["a", "b"], 0, mode="first_n", rng=random.Random(1)) == ()


# ------------------------------------------------------------------ the source fence


def test_a_follow_cannot_come_from_outside_the_enabled_sources() -> None:
    plan = plan_with(follows=2, follow_sources=("saved_pool",))
    pool = sources(saved_pool=("@alpha", "@beta"), signup_suggestions=("@decoy",))

    targets = pool.enabled_targets(plan.follow_sources)

    assert "decoy" not in targets
    assert set(targets) == {"alpha", "beta"}
    assert "signup_suggestions" not in targets["alpha"]


def test_every_enabled_source_is_a_union_with_provenance() -> None:
    pool = FollowSources(
        saved_pool=("@alpha",),
        signup_suggestions=("@alpha", "@beta"),
        previous_accounts=("@gamma",),
        manual=("@delta",),
    )

    targets = pool.enabled_targets(("saved_pool", "signup_suggestions", "previous_accounts"))

    assert targets["alpha"] == ("saved_pool", "signup_suggestions")
    assert set(targets) == {"alpha", "beta", "gamma"}


def test_an_unknown_source_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown follow source"):
        sources().enabled_targets(("keyword_search",))


def test_a_private_reference_following_list_is_refused() -> None:
    pool = FollowSources(references=(ReferenceList("@model", following=("@alpha",), private=True),))

    with pytest.raises(SessionError) as caught:
        pool.enabled_targets(("reference_accounts",))

    assert caught.value.code == E_WARMUP_REFERENCE_PRIVATE
    assert "@model" in str(caught.value)


def test_the_reference_account_itself_is_never_followed() -> None:
    pool = FollowSources(
        references=(ReferenceList("@model", following=("@model", "@alpha")),),
        saved_pool=("@model", "@beta"),
    )

    targets = pool.enabled_targets(("reference_accounts", "saved_pool"))

    assert "model" not in targets
    assert set(targets) == {"alpha", "beta"}


def test_a_disabled_private_reference_does_not_block_the_other_sources() -> None:
    pool = FollowSources(
        saved_pool=("@alpha",),
        references=(ReferenceList("@model", following=(), private=True),),
    )

    assert pool.enabled_targets(("saved_pool",)) == {"alpha": ("saved_pool",)}


def test_an_empty_source_set_resolves_nothing() -> None:
    plan = plan_with(follows=3)
    result = resolve(
        plan,
        account_id="acc-1",
        day=1,
        nonce="n1",
        sources=FollowSources(),
    )

    assert result.follows == ()
    assert result.follows_drawn == 0
    assert plan.skipped_reason() == ""


# ------------------------------------------------------------------ likes


def test_a_like_cannot_come_from_an_unenabled_surface() -> None:
    snapshots = [
        feed(FeedItem("p1"), surface="home_first"),
        feed(FeedItem("p2"), surface="search_keywords"),
    ]

    pool = like_pool(snapshots, enabled=("home_first",))

    assert "p2" not in pool
    assert pool["p1"] == ("home_first",)


@pytest.mark.parametrize(
    "flags",
    [
        {"is_reply": True},
        {"is_repost": True},
        {"is_quote": True},
        {"is_ad": True},
        {"is_promoted": True},
        {"is_own": True},
        {"liked": True},
    ],
)
def test_ineligible_posts_are_excluded(flags: dict[str, bool]) -> None:
    pool = like_pool([feed(FeedItem("p1", **flags))], enabled=("home_first",))

    assert pool == {}


def test_sensitive_media_is_excluded_by_default() -> None:
    item = FeedItem("p1", sensitive=True)

    assert like_pool([feed(item)], enabled=("home_first",)) == {}
    assert like_pool([feed(item)], enabled=("home_first",), allow_sensitive=True) == {
        "p1": ("home_first",)
    }


def test_a_like_is_deduplicated_across_surfaces_and_records_both() -> None:
    snapshots = [
        feed(FeedItem("p1"), surface="home_first"),
        feed(FeedItem("p1"), surface="home_refresh"),
    ]

    assert like_pool(snapshots, enabled=("home_first", "home_refresh")) == {
        "p1": ("home_first", "home_refresh")
    }


def test_an_unknown_surface_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown like surface"):
        like_pool([], enabled=("recommended_strangers",))


# ------------------------------------------------------------------ the plan and its caps


def test_an_oversized_follow_count_is_refused_before_anything_runs() -> None:
    with pytest.raises(SessionError) as caught:
        plan_with(follows=MAX_FOLLOWS + 1)

    assert caught.value.code == E_WARMUP_CAP
    assert str(MAX_FOLLOWS) in str(caught.value)


def test_an_oversized_like_count_is_refused() -> None:
    with pytest.raises(SessionError) as caught:
        plan_with(likes=MAX_LIKES + 1)

    assert caught.value.code == E_WARMUP_CAP


def test_the_two_caps_bound_the_daily_total_by_construction() -> None:
    # 20 follows plus 50 likes is 70 actions, so the 75-action ceiling cannot be crossed
    # by any plan that passes the two per-kind caps.
    assert MAX_FOLLOWS + MAX_LIKES <= MAX_ACTIONS
    plan = plan_with(follows=MAX_FOLLOWS, likes=MAX_LIKES)
    assert plan.follows_count.maximum() + plan.likes_count.maximum() == 70


def test_a_plan_exactly_at_the_ceiling_is_allowed() -> None:
    plan = plan_with(follows=20, likes=50)
    assert plan.follows_count.maximum() == 20


def test_a_range_whose_max_is_over_the_ceiling_is_refused() -> None:
    with pytest.raises(SessionError, match="follows can be at most"):
        SessionPlan(
            follows_count=Count(mode="range", min=1, max=25),
            likes_count=Count(mode="fixed", value=5),
        )


def test_off_and_zero_counts_are_skips() -> None:
    assert SessionPlan(mode="off").skipped_reason() != ""
    assert plan_with(follows=0, likes=0).skipped_reason() == "both stages are disabled or zero"


def test_off_resolves_no_actions_even_with_full_sources() -> None:
    plan = plan_with(mode="off", follows=5, likes=5)

    result = resolve(plan, account_id="acc-1", day=1, nonce="n1", sources=sources())

    assert result.follows == ()
    assert result.likes == ()
    assert result.follows_drawn == 0
    assert result.likes_drawn == 0


def test_there_is_no_per_account_override() -> None:
    from dataclasses import fields

    names = {item.name for item in fields(SessionPlan)}
    assert not any("account" in name for name in names)
    assert "follows_count" in names


def test_one_plan_drives_two_accounts_with_different_seeds() -> None:
    plan = plan_with(follows=3, pick_mode="random_n")
    pool = FollowSources(saved_pool=tuple(f"@user{n}" for n in range(20)))

    first = resolve(plan, account_id="acc-1", day=1, nonce="n1", sources=pool)
    second = resolve(plan, account_id="acc-2", day=1, nonce="n1", sources=pool)

    assert first.account_id == "acc-1"
    assert second.account_id == "acc-2"
    assert plan.follows_count.value == 3
    assert len(first.follows) == 3
    assert len(second.follows) == 3


# ------------------------------------------------------------------ determinism


def test_the_same_seed_produces_the_same_resolved_list() -> None:
    plan = plan_with(follows=3, likes=3, pick_mode="random_n")
    pool = FollowSources(saved_pool=tuple(f"@user{n}" for n in range(20)))
    snapshots = [feed(*(FeedItem(f"p{n}") for n in range(20)))]

    first = resolve(plan, account_id="acc-1", day=1, nonce="n1", sources=pool, snapshots=snapshots)
    second = resolve(plan, account_id="acc-1", day=1, nonce="n1", sources=pool, snapshots=snapshots)

    assert first == second


def test_a_different_nonce_changes_the_draw() -> None:
    plan = plan_with(follows=3, pick_mode="random_n")
    pool = FollowSources(saved_pool=tuple(f"@user{n}" for n in range(30)))

    first = resolve(plan, account_id="acc-1", day=1, nonce="n1", sources=pool)
    second = resolve(plan, account_id="acc-1", day=1, nonce="n2", sources=pool)

    assert first.follows != second.follows


def test_a_resolved_target_records_its_source() -> None:
    plan = plan_with(follows=2, likes=1, like_surfaces=("home_refresh",))
    snapshots = [feed(FeedItem("p1"), surface="home_refresh")]

    result = resolve(
        plan,
        account_id="acc-1",
        day=1,
        nonce="n1",
        sources=sources(),
        snapshots=[snapshots[0]],
    )

    assert all(target.kind == "follow" for target in result.follows)
    assert result.follows[0].sources == ("saved_pool",)
    assert result.likes[0].value == "p1"
    assert result.likes[0].sources == ("home_refresh",)


def test_the_resolved_list_serialises_with_the_seed() -> None:
    plan = plan_with(follows=1)
    result = resolve(plan, account_id="acc-1", day=2, nonce="n1", sources=sources())
    payload = result.to_dict()

    assert payload["account_id"] == "acc-1"
    assert payload["day"] == 2
    assert payload["nonce"] == "n1"
    assert payload["follows"][0]["kind"] == "follow"


# ------------------------------------------------------------------ approval


def test_no_action_without_an_approval_record() -> None:
    plan = plan_with()

    with pytest.raises(SessionError) as caught:
        require_approval(plan, None)

    assert caught.value.code == E_WARMUP_APPROVAL


def test_an_approval_of_the_current_plan_is_accepted() -> None:
    plan = plan_with()
    approval = approve(plan, at="2026-12-06T10:00:00Z")

    require_approval(plan, approval)
    assert is_approved(plan, approval) is True
    assert approval.mode == "batch"
    assert approval.fingerprint == plan.fingerprint()


def test_a_changed_count_invalidates_the_auto_approval() -> None:
    plan = plan_with(mode="auto", follows=3)
    approval = approve(plan, at="2026-12-06T10:00:00Z")

    changed = plan_with(mode="auto", follows=4)

    assert is_approved(changed, approval) is False
    with pytest.raises(SessionError, match="changed since the approval"):
        require_approval(changed, approval)


def test_a_changed_source_invalidates_the_approval() -> None:
    plan = plan_with(follow_sources=("saved_pool",))
    approval = approve(plan, at="2026-12-06T10:00:00Z")

    changed = plan_with(follow_sources=("signup_suggestions",))

    assert is_approved(changed, approval) is False


def test_an_identical_plan_keeps_its_fingerprint() -> None:
    assert plan_with().fingerprint() == plan_with().fingerprint()


# ------------------------------------------------------------------ the health gate


@pytest.mark.parametrize("health", ["good", "ok"])
def test_good_and_ok_start(health: str) -> None:
    check_health(health)


@pytest.mark.parametrize("health", ["poor", "unknown", "not-measurable"])
def test_a_weak_result_needs_an_override(health: str) -> None:
    with pytest.raises(SessionError) as caught:
        check_health(health)

    assert caught.value.code == E_WARMUP_HEALTH
    check_health(health, override=True)


@pytest.mark.parametrize("health", ["suspended", "deleted", "protected", "logged-out"])
def test_a_dead_account_refuses_even_with_an_override(health: str) -> None:
    with pytest.raises(SessionError, match="cannot start"):
        check_health(health, override=True)


def test_an_unrecognised_health_value_is_refused() -> None:
    with pytest.raises(SessionError, match="unknown visibility result"):
        check_health("banned")


# ------------------------------------------------------------------ progress


def target(kind: str = "follow", value: str = "alpha") -> Target:
    return Target(kind, value, ("saved_pool",))


def test_progress_skips_what_was_already_spent() -> None:
    plan = plan_with(follows=2)
    resolved = resolve(plan, account_id="acc-1", day=1, nonce="n1", sources=sources())
    progress = Progress(account_id="acc-1", day=1)

    assert len(progress.remaining(resolved)) == 2
    after = progress.complete(resolved.follows[0])
    assert [item.value for item in after.remaining(resolved)] == [resolved.follows[1].value]


def test_a_repeated_action_is_refused() -> None:
    progress = Progress(account_id="acc-1", day=1).complete(target())

    with pytest.raises(SessionError, match="already spent"):
        progress.complete(target())


def test_progress_survives_a_restart(tmp_path: Path) -> None:
    path = tmp_path / "progress.json"
    progress = Progress(account_id="acc-1", day=1).complete(target())

    progress.save(path)
    loaded = Progress.load(path, account_id="acc-1", day=1)

    assert loaded == progress
    assert loaded.spent == ("follow:alpha",)


def test_a_restart_does_not_replay_an_action(tmp_path: Path) -> None:
    plan = plan_with(follows=2)
    resolved = resolve(plan, account_id="acc-1", day=1, nonce="n1", sources=sources())
    path = tmp_path / "progress.json"

    progress = Progress.load(path, account_id="acc-1", day=1)
    progress.complete(resolved.follows[0]).save(path)

    resumed = Progress.load(path, account_id="acc-1", day=1)
    remaining = resumed.remaining(resolved)

    assert len(remaining) == 1
    assert remaining[0].value == resolved.follows[1].value


def test_a_missing_progress_file_starts_empty(tmp_path: Path) -> None:
    progress = Progress.load(tmp_path / "none.json", account_id="acc-1", day=3)

    assert progress.spent == ()
    assert progress.day == 3


def test_a_progress_file_for_another_account_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "progress.json"
    path.write_text(json.dumps({"account_id": "acc-2", "day": 1, "spent": []}), encoding="utf-8")

    with pytest.raises(ValueError, match="another account or day"):
        Progress.load(path, account_id="acc-1", day=1)


# ------------------------------------------------------------------ no write path


def test_the_module_has_no_post_or_message_path() -> None:
    repo = Path(__file__).resolve().parents[1]
    text = (repo / "src" / "consent_signup" / "warmup" / "session.py").read_text(encoding="utf-8")

    for word in ("requests.", "urlopen", "http://", "https://"):
        assert word not in text
    for verb in (
        "def post",
        "def dm",
        "def repost",
        "def quote",
        "def follow_account",
        "def like_post",
    ):
        assert verb not in text


def test_the_only_sources_and_surfaces_are_the_operators() -> None:
    assert "keyword_to_follow" not in FOLLOW_SOURCES
    assert "similar_accounts" not in FOLLOW_SOURCES
    assert set(LIKE_SURFACES) == {
        "home_first",
        "home_refresh",
        "home_after_follow",
        "search_keywords",
        "approved_profiles",
    }
