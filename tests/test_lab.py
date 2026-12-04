"""Tests for xray: models, parsing, store, report and brief (#61-#63)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from consent_signup.lab.brief import MAX_CAPTION_CHARS, MAX_CAPTIONS, analyse, build_brief
from consent_signup.lab.cli import main as xray_main
from consent_signup.lab.models import LabError, Media, Post, Profile, Sample
from consent_signup.lab.parse import parse_sample
from consent_signup.lab.report import build_report, format_of, hook_of, render_report, zone_for
from consent_signup.lab.store import ResearchStore

UTC = timezone.utc


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def sample(**profile_kwargs: object) -> Sample:
    profile_values: dict[str, object] = {
        "handle": "devine",
        "display_name": "Devine",
        "followers": 1000,
        "following": 200,
        "posts": 40,
        "based_in": "Australia",
        "based_in_source": "about-panel",
    }
    profile_values.update(profile_kwargs)
    posts = (
        Post(
            id="p1",
            posted_at=at(1, 23, 40),
            caption="How I grew 10k followers in 30 days",
            counts={"like": 100, "reply": 10, "repost": 5, "quote": 5, "view": 5000},
        ),
        Post(
            id="p2",
            posted_at=at(2, 10),
            caption="Three things nobody tells you about hooks",
            counts={"like": 50, "reply": 5, "repost": 2, "quote": 1},
        ),
        Post(
            id="p3",
            posted_at=at(3, 10),
            caption="Why does this work?",
            counts={"like": 200, "reply": 20, "repost": 10, "quote": 10},
        ),
        Post(id="p4", posted_at=at(4, 10), caption="No metrics here"),
        Post(
            id="p5",
            posted_at=at(5, 10),
            caption="Stop posting without a hook",
            counts={"like": 30, "reply": 1, "repost": 1, "quote": 1},
        ),
    )
    return Sample(profile=Profile(**profile_values), posts=posts)  # type: ignore[arg-type]


# ------------------------------------------------------------------------ models


def test_handle_accepts_at_and_url() -> None:
    assert Profile(handle="@devine").handle == "devine"
    assert Profile(handle="https://x.com/devine/").handle == "devine"


def test_bad_handle_is_refused() -> None:
    with pytest.raises(LabError):
        Profile(handle="not a handle!")


def test_naive_timestamps_are_treated_as_utc() -> None:
    post = Post(id="p", posted_at=datetime(2026, 12, 1, 10, 0))
    assert post.posted_at.tzinfo == UTC


def test_media_aspect_ratio_reduces() -> None:
    assert Media(position=1, width=1080, height=1350, aspect_source="natural").aspect_ratio == "4:5"
    assert Media(position=1, width=1920, height=1080).aspect_ratio == "16:9"
    assert Media(position=1).aspect_ratio == "unknown"


def test_media_positions_are_sorted() -> None:
    post = Post(
        id="p",
        posted_at=at(1, 10),
        media=(Media(2, width=1, height=1), Media(1, width=1, height=1)),
    )
    assert [item.position for item in post.media] == [1, 2]


def test_a_missing_count_stays_none() -> None:
    post = Post(id="p", posted_at=at(1, 10), counts={"like": None})
    assert post.counts["like"] is None
    assert post.engagement(1000) is None


def test_negative_count_is_refused() -> None:
    with pytest.raises(LabError):
        Post(id="p", posted_at=at(1, 10), counts={"like": -1})


# ------------------------------------------------------------------------- parse


def test_parse_round_trips_a_fixture() -> None:
    payload = sample().to_dict()

    parsed = parse_sample(payload)

    assert parsed.profile.handle == "devine"
    assert len(parsed.posts) == 5
    assert parsed.posts[0].id == "p1"
    assert parsed.posts[0].counts["like"] == 100


def test_parse_treats_missing_counts_as_none() -> None:
    parsed = parse_sample(
        {
            "profile": {"handle": "devine", "followers": 10},
            "posts": [{"id": "p", "posted_at": "2026-12-01T10:00:00Z", "counts": {}}],
        }
    )
    assert parsed.posts[0].counts == {}
    assert parsed.posts[0].engagement(10) is None


def test_parse_refuses_a_post_without_an_id() -> None:
    with pytest.raises(LabError):
        parse_sample(
            {
                "profile": {"handle": "devine"},
                "posts": [{"posted_at": "2026-12-01T10:00:00Z"}],
            }
        )


# ------------------------------------------------------------------------- store


def test_store_round_trips_and_keeps_one_copy_of_each_post(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path)
    store.save(sample())

    loaded = store.load("devine")
    assert len(loaded.posts) == 5
    assert (tmp_path / "devine" / "posts.jsonl").exists()

    store.save(sample(followers=1200))
    assert len(store.load("devine").posts) == 5
    assert len(store.snapshots("devine")) == 2


def test_store_writes_no_media_bytes(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path)
    store.save(sample())

    names = {path.name for path in (tmp_path / "devine").rglob("*") if path.is_file()}
    assert names == {"profile.json", "posts.jsonl", "20261204T000000Z.json"} or (
        "profile.json" in names and "posts.jsonl" in names
    )
    assert not any(name.endswith((".png", ".jpg", ".mp4", ".html")) for name in names)


def test_store_refuses_an_unknown_handle(tmp_path: Path) -> None:
    with pytest.raises(LabError):
        ResearchStore(tmp_path).load("nobody")


# ------------------------------------------------------------------------ report


def test_zone_lookup_is_explicit_and_small() -> None:
    assert zone_for("Australia") == "Australia/Sydney"
    assert zone_for("Sydney, Australia") == "Australia/Sydney"
    assert zone_for("United Kingdom") == "Europe/London"
    assert zone_for("Atlantis") is None
    assert zone_for(None) is None


def test_engagement_median_and_percentiles() -> None:
    report = build_report(sample())

    assert report.engagement["n"] == 4
    assert report.engagement["missing"] == 1
    assert report.engagement["median"] == pytest.approx(0.089)
    assert report.engagement["p10"] == pytest.approx(0.033)
    assert report.engagement["p90"] == pytest.approx(0.24)
    assert report.engagement["views_median"] == pytest.approx(5.0)


def test_local_and_wat_times_are_both_reported() -> None:
    report = build_report(sample())
    post = sample().posts[0]

    wat = post.posted_at.astimezone(timezone(timedelta(hours=1)))
    local = post.local_time(report.zone)

    assert (wat.day, wat.hour, wat.minute) == (2, 0, 40)
    assert local is not None
    assert (local.day, local.hour, local.minute) == (2, 10, 40)


def test_an_unknown_place_leaves_local_time_unknown() -> None:
    report = build_report(sample(based_in="Atlantis", based_in_source="about-panel"))

    assert report.zone is None
    assert (
        sample(based_in="Atlantis", based_in_source="about-panel").posts[0].local_time(None) is None
    )


def test_format_mix_and_hooks() -> None:
    carousel = Post(
        id="c",
        posted_at=at(6, 10),
        caption="- one\n- two",
        media=(Media(1, width=1, height=1), Media(2, width=1, height=1)),
    )
    video = Post(
        id="v",
        posted_at=at(7, 10),
        caption="Watch this",
        media=(Media(1, kind="video", width=1920, height=1080, duration_s=12.0),),
    )

    assert format_of(carousel) == "carousel"
    assert format_of(video) == "video"
    assert format_of(Post(id="t", posted_at=at(1, 1))) == "text"
    assert hook_of("Why does this work?")[0] == "question"
    assert hook_of("- one\n- two")[0] == "list"
    assert hook_of("How to grow")[0] == "how-to"
    assert hook_of("10 ways to grow")[0] == "number"
    assert hook_of("Follow me for more")[0] == "cta"
    assert hook_of("Nobody talks about this")[0] == "bold-claim"
    assert hook_of("I failed for a year")[0] == "story"


def test_growth_needs_two_samples() -> None:
    report = build_report(sample())
    assert report.growth["note"] == "single sample: no growth signal"

    history = [
        {"captured_at": "2026-12-01T00:00:00Z", "followers": 1000, "posts": 40},
        {"captured_at": "2026-12-03T00:00:00Z", "followers": 1200, "posts": 50},
    ]
    grown = build_report(sample(), snapshots=history)
    assert grown.growth["followers_per_day"] == pytest.approx(100.0)
    assert grown.growth["posts_per_day"] == pytest.approx(5.0)


def test_render_report_prints_counts() -> None:
    text = render_report(build_report(sample()))

    assert "@devine" in text
    assert "median" in text
    assert "top local slots" in text
    assert "single sample: no growth signal" in text


# ------------------------------------------------------------------------- brief


def test_brief_is_bounded_redacted_and_offline() -> None:
    rich = sample()
    extra = tuple(
        Post(
            id=f"x{index}",
            posted_at=at(8, 10),
            caption=f"Post {index} to devine@example.com with @friend and https://t.co/abc",
            counts={"like": index},
        )
        for index in range(40)
    )
    rich = Sample(profile=rich.profile, posts=rich.posts + extra)
    report = build_report(rich)

    brief = build_brief(rich, report)

    assert len(brief.captions) <= MAX_CAPTIONS
    assert all(len(caption) <= MAX_CAPTION_CHARS for caption in brief.captions)
    assert all("@" not in caption for caption in brief.captions)
    assert "http" not in " ".join(brief.captions)
    assert "devine@example.com" not in brief.prompt
    assert "[redacted]" in brief.prompt
    assert "do not copy" in brief.prompt.lower()
    assert brief.facts["engagement"]["median"] is not None


def test_analyse_calls_only_the_injected_provider() -> None:
    brief = build_brief(sample(), build_report(sample()))
    seen: list[str] = []

    def provider(prompt: str) -> str:
        seen.append(prompt)
        return "analysis"

    assert analyse(brief, provider) == "analysis"
    assert seen == [brief.prompt]


# --------------------------------------------------------------------------- cli


def write_fixture(path: Path) -> None:
    path.write_text(json.dumps(sample().to_dict()), encoding="utf-8")


def test_cli_sample_show_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    fixture = tmp_path / "fixture.json"
    write_fixture(fixture)
    store = tmp_path / "store"

    assert xray_main(["--data", str(store), "sample", "--from", str(fixture)]) == 0
    assert "saved @devine" in capsys.readouterr().out

    assert xray_main(["--data", str(store), "show", "devine"]) == 0
    assert "@devine" in capsys.readouterr().out

    assert xray_main(["--data", str(store), "report", "devine", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["handle"] == "devine"
    assert payload["posts"] == 5

    assert xray_main(["--data", str(store), "list"]) == 0
    assert "@devine" in capsys.readouterr().out


def test_cli_live_sample_is_refused_with_a_reason(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert xray_main(["--data", str(tmp_path), "sample", "devine"]) == 3
    assert "#6/#14" in capsys.readouterr().err


def test_cli_brief_writes_a_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    fixture = tmp_path / "fixture.json"
    write_fixture(fixture)
    store = tmp_path / "store"
    xray_main(["--data", str(store), "sample", "--from", str(fixture)])
    capsys.readouterr()

    destination = tmp_path / "brief.md"
    assert xray_main(["--data", str(store), "brief", "devine", "--out", str(destination)]) == 0
    text = destination.read_text(encoding="utf-8")
    assert "You are a social growth analyst" in text
    assert "devine@example.com" not in text
