"""Tests for the Gmail alias generator (issue #28)."""

from __future__ import annotations

import pytest

from consent_signup.aliases import (
    DOT_BASE_LIMIT,
    AddressError,
    AliasGenerator,
    GmailAddress,
    dot_variants,
)


@pytest.mark.parametrize(
    "raw", ["devine@gmail.com", "Devine@Gmail.com", " de.vine+x1@googlemail.com "]
)
def test_parse_accepts_gmail_and_googlemail(raw: str) -> None:
    parsed = GmailAddress.parse(raw)
    assert parsed.domain in {"gmail.com", "googlemail.com"}
    assert parsed.local == parsed.local.lower()


@pytest.mark.parametrize("raw", ["devine@example.com", "devine", "a@b@c.com", "", "@gmail.com"])
def test_parse_rejects_everything_else(raw: str) -> None:
    with pytest.raises(AddressError):
        GmailAddress.parse(raw)


def test_identity_ignores_dots_and_tag() -> None:
    assert GmailAddress.parse("d.e.v+i4@gmail.com").identity == "dev@gmail.com"
    assert GmailAddress.parse("dev@gmail.com").identity == "dev@gmail.com"


def test_bare_strips_dots_and_tag() -> None:
    assert GmailAddress.parse("d.e.v+i4@gmail.com").bare == "dev"


def test_with_tag_normalises() -> None:
    address = GmailAddress.parse("devine@gmail.com")
    assert address.with_tag("Shop-01") == "devine+shop01@gmail.com"
    assert address.with_tag("   ") == "devine+x@gmail.com"


def test_dot_variants_are_every_placement() -> None:
    assert set(dot_variants("abc")) == {"a.bc", "ab.c", "a.b.c"}
    assert dot_variants("a") == []


def test_generator_yields_distinct_addresses_in_one_inbox() -> None:
    generator = AliasGenerator("devine@gmail.com", tags=("a", "b"), max_aliases=10)
    produced = [next(generator) for _ in range(10)]

    assert len(set(produced)) == 10
    identities = {GmailAddress.parse(item).identity for item in produced}
    assert identities == {"devine@gmail.com"}


def test_generator_is_deterministic_for_a_seed() -> None:
    first = AliasGenerator("devine@gmail.com", seed=7).next_alias()
    second = AliasGenerator("devine@gmail.com", seed=7).next_alias()
    assert first == second

    other = AliasGenerator("devine@gmail.com", seed=8).next_alias()
    assert first != other or first is None


def test_generator_honours_exclude() -> None:
    known = AliasGenerator("devine@gmail.com", seed=1).next_alias()
    assert known is not None

    fresh = AliasGenerator("devine@gmail.com", seed=1, exclude={known})
    assert fresh.next_alias() != known


def test_generator_stops_at_max_aliases() -> None:
    generator = AliasGenerator("devine@gmail.com", max_aliases=3)
    produced = list(generator)
    assert len(produced) == 3
    assert generator.next_alias() is None


def test_generator_falls_back_to_tags_for_a_long_local_part() -> None:
    base = "a" * (DOT_BASE_LIMIT + 1)
    generator = AliasGenerator(f"{base}@gmail.com", max_aliases=5)
    produced = list(generator)

    assert produced, "should still produce plus tags"
    assert all("+" in item for item in produced)


def test_long_local_part_does_not_build_the_dot_list(monkeypatch) -> None:
    calls: list[str] = []

    def fake(_: str) -> list[str]:
        calls.append("called")
        return []

    monkeypatch.setattr("consent_signup.aliases.dot_variants", fake)
    base = "b" * (DOT_BASE_LIMIT + 1)
    list(AliasGenerator(f"{base}@gmail.com", max_aliases=2))
    assert calls == []


def test_a_thousand_candidates_are_all_valid_gmail_addresses() -> None:
    generator = AliasGenerator("devine@gmail.com", max_aliases=1000, dot_limit=400)
    produced = list(generator)

    assert len(produced) == 1000
    assert len(set(produced)) == 1000
    for candidate in produced:
        parsed = GmailAddress.parse(candidate)
        local = parsed.local.split("+", 1)[0]
        assert not local.startswith(".") and not local.endswith(".")
        assert ".." not in local
        assert parsed.identity == "devine@gmail.com"
