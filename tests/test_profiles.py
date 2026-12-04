"""Tests for local profile fields (#39)."""

from __future__ import annotations

import re
import socket
from datetime import date
from pathlib import Path

import pytest

from consent_signup.profiles import (
    E_PROFILE_AVATAR_INVALID,
    E_PROFILE_AVATAR_MISSING,
    E_PROFILE_NO_PILLOW,
    E_PROFILE_OUTSIDE_DATA,
    ProfileBuilder,
    ProfileConfig,
    ProfileError,
    age_on,
    seed_for,
    validate_avatar,
)

TODAY = date(2026, 12, 4)


def make_builder(tmp_path: Path, **kwargs: object) -> ProfileBuilder:
    return ProfileBuilder(tmp_path, today=TODAY, **kwargs)  # type: ignore[arg-type]


def png(path: Path, width: int = 240, height: int = 240) -> Path:
    from PIL import Image

    image = Image.new("RGB", (width, height), (30, 90, 160))
    image.save(path)
    return path


def test_same_account_and_nonce_produce_the_same_profile(tmp_path: Path) -> None:
    builder = make_builder(tmp_path)
    first = builder.build("account-1")
    second = builder.build("account-1")

    assert first == second
    assert first.seed == seed_for("account-1")


def test_a_different_nonce_changes_the_profile(tmp_path: Path) -> None:
    builder = make_builder(tmp_path)
    first = builder.build("account-1")
    second = builder.build("account-1", nonce="again")

    assert first.seed != second.seed
    assert first != second


def test_birthdate_is_inside_the_range_and_not_in_the_future(tmp_path: Path) -> None:
    builder = make_builder(tmp_path, config=ProfileConfig(age_min=21, age_max=35))
    for index in range(100):
        profile = builder.build(f"account-{index}")
        born = date.fromisoformat(profile.birthdate)
        assert born <= TODAY
        assert 21 <= age_on(profile.birthdate, today=TODAY) <= 35


def test_bio_respects_the_cap_and_removes_links_by_default(tmp_path: Path) -> None:
    (tmp_path / "bios.txt").write_text(
        "Read more at https://example.invalid/page and follow {hobby}",
        encoding="utf-8",
    )
    builder = make_builder(tmp_path, config=ProfileConfig(bio_max=40))

    bio = builder.build("account-1").bio

    assert len(bio) <= 40
    assert "http" not in bio
    assert "example.invalid" not in bio


def test_links_are_kept_when_explicitly_allowed(tmp_path: Path) -> None:
    (tmp_path / "bios.txt").write_text("Read https://example.invalid/page", encoding="utf-8")
    builder = make_builder(tmp_path, config=ProfileConfig(bio_links=True))

    assert "https://example.invalid/page" in builder.build("account-1").bio


def test_local_sources_override_the_built_in_lists(tmp_path: Path) -> None:
    (tmp_path / "names.txt").write_text("Example Person\n", encoding="utf-8")
    (tmp_path / "hobbies.txt").write_text("birdwatching\n", encoding="utf-8")
    (tmp_path / "bios.txt").write_text("{name} likes {hobby}.\n", encoding="utf-8")
    builder = make_builder(tmp_path)

    profile = builder.build("account-1")

    assert profile.display_name == "Example Person"
    assert "birdwatching" in profile.bio
    assert "Example" in profile.bio


def test_every_field_can_be_skipped(tmp_path: Path) -> None:
    builder = make_builder(tmp_path)
    profile = builder.build("account-1", skip={"display_name", "birthdate", "bio", "avatar"})

    assert profile.display_name == ""
    assert profile.birthdate == ""
    assert profile.bio == ""
    assert profile.avatar == ""
    assert profile.skipped == ("avatar", "bio", "birthdate", "display_name")


def test_unknown_field_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ProfileError, match="unknown profile field"):
        make_builder(tmp_path).build("account-1", skip={"location"})


def test_regenerating_one_field_leaves_the_others_alone(tmp_path: Path) -> None:
    builder = make_builder(tmp_path)
    base = builder.build("account-1")

    fresh = builder.regenerate("account-1", "bio", round_number=1)

    assert fresh.bio != base.bio
    assert fresh.display_name == base.display_name
    assert fresh.birthdate == base.birthdate
    assert fresh.avatar == base.avatar


def test_a_valid_avatar_is_selected(tmp_path: Path) -> None:
    avatars = tmp_path / "avatars"
    avatars.mkdir()
    png(avatars / "ok.png", 240, 240)
    builder = make_builder(tmp_path)

    profile = builder.build("account-1")

    assert profile.avatar.endswith("ok.png")


def test_a_missing_avatars_directory_means_no_avatar(tmp_path: Path) -> None:
    assert make_builder(tmp_path).build("account-1").avatar == ""


def test_small_avatar_is_refused(tmp_path: Path) -> None:
    path = png(tmp_path / "small.png", 100, 100)
    with pytest.raises(ProfileError) as exc:
        validate_avatar(path)
    assert exc.value.code == E_PROFILE_AVATAR_INVALID
    assert "100x100" in str(exc.value)


def test_svg_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "vector.svg"
    path.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    with pytest.raises(ProfileError) as exc:
        validate_avatar(path)
    assert exc.value.code == E_PROFILE_AVATAR_INVALID


def test_oversized_avatar_is_refused(tmp_path: Path) -> None:
    path = png(tmp_path / "big.png", 240, 240)
    with pytest.raises(ProfileError) as exc:
        validate_avatar(path, config=ProfileConfig(avatar_max_bytes=10))
    assert exc.value.code == E_PROFILE_AVATAR_INVALID


def test_missing_avatar_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ProfileError) as exc:
        validate_avatar(tmp_path / "none.png")
    assert exc.value.code == E_PROFILE_AVATAR_MISSING


def test_missing_pillow_is_a_typed_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import consent_signup.profiles as module

    path = png(tmp_path / "ok.png")

    def unavailable(name: str) -> object:
        raise ModuleNotFoundError(name)

    monkeypatch.setattr(module.importlib, "import_module", unavailable)
    with pytest.raises(ProfileError) as exc:
        module.validate_avatar(path)
    assert exc.value.code == E_PROFILE_NO_PILLOW


def test_profile_source_cannot_escape_the_data_directory(tmp_path: Path) -> None:
    builder = make_builder(tmp_path)
    with pytest.raises(ProfileError) as exc:
        builder._source("../outside.txt")
    assert exc.value.code == E_PROFILE_OUTSIDE_DATA


def test_the_module_makes_no_network_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*args: object, **kwargs: object) -> object:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "socket", blocked)

    profile = make_builder(tmp_path).build("account-1")

    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", profile.birthdate)
