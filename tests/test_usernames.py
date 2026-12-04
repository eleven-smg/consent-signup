"""Tests for the username vault and generator (#29, #30)."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from consent_signup.usernames import (
    AVAILABLE,
    E_USERNAME_EXHAUSTED,
    E_USERNAME_INVALID,
    INVALID,
    MAX_LENGTH,
    TAKEN,
    USED,
    UsernameError,
    UsernameExhausted,
    UsernameGenerator,
    UsernameVault,
    normalise,
    validate,
)


def make_vault(tmp_path: Path, text: str) -> UsernameVault:
    source = tmp_path / "usernames.txt"
    source.write_text(text, encoding="utf-8")
    return UsernameVault(source, tmp_path / "usernames.state.json")


def test_valid_names_are_normalised() -> None:
    assert normalise("  Devine_X  ") == "devine_x"
    assert validate("Devine_X") == "devine_x"


@pytest.mark.parametrize(
    "name",
    [
        "",
        "_devine",
        "devine_",
        "dev ine",
        "dev-ine",
        "12345",
        "1devine",
        "a" * (MAX_LENGTH + 1),
    ],
)
def test_invalid_names_are_refused(name: str) -> None:
    with pytest.raises(UsernameError) as exc:
        validate(name)
    assert exc.value.code == E_USERNAME_INVALID


def test_the_source_is_byte_identical_after_a_run(tmp_path: Path) -> None:
    source = tmp_path / "usernames.txt"
    source.write_text("devine\ndevine_x\n", encoding="utf-8")
    before = source.read_bytes()
    vault = UsernameVault(source, tmp_path / "state.json")

    assert vault.next_username() == "devine"
    vault.mark_taken("devine")
    assert vault.next_username() == "devine_x"

    assert source.read_bytes() == before


def test_duplicate_lines_collapse_with_a_warning(tmp_path: Path) -> None:
    source = tmp_path / "usernames.txt"
    source.write_text("devine\nDEVINE\ndevine_x\n", encoding="utf-8")

    with pytest.warns(RuntimeWarning, match="duplicate username"):
        vault = UsernameVault(source, tmp_path / "state.json")

    assert vault.names == ["devine", "devine_x"]


def test_a_taken_name_is_skipped_in_the_same_step(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "devine\ndevine_x\ndevine_x2\n")
    assert vault.next_username() == "devine"
    vault.mark_taken("devine")

    assert vault.next_username() == "devine_x"


def test_the_cursor_survives_a_restart(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "one\ntwo\nthree\n")
    assert vault.next_username() == "one"
    vault.mark_taken("one")

    reopened = UsernameVault(vault.source, vault.state_path)

    assert reopened.cursor == "one"
    assert reopened.next_username() == "two"


def test_editing_the_source_does_not_move_a_status(tmp_path: Path) -> None:
    source = tmp_path / "usernames.txt"
    source.write_text("devine\ndevine_x\ndevine_x2\n", encoding="utf-8")
    vault = UsernameVault(source, tmp_path / "state.json")
    vault.next_username()
    vault.mark_taken("devine")

    source.write_text("new_first\ndevine_x\ndevine_x2\n", encoding="utf-8")
    reopened = UsernameVault(source, tmp_path / "state.json")

    assert reopened.entries["devine"].status == TAKEN
    assert reopened.entries.get("new_first") is None
    assert reopened.next_username() == "new_first"


def test_invalid_entries_are_marked_and_skipped(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "-bad-\ndevine\n")
    assert vault.next_username() == "devine"
    assert vault.entries["-bad-"].status == INVALID


def test_invalid_only_source_persists_the_invalid_marks(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "-bad-\n")
    assert vault.next_username() is None

    reopened = UsernameVault(vault.source, vault.state_path)
    assert reopened.entries["-bad-"].status == INVALID


def test_exhaustion_returns_none(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "devine\n")
    vault.next_username()
    vault.mark_taken("devine")

    assert vault.next_username() is None


def test_used_records_the_account(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "devine\n")
    vault.next_username()
    entry = vault.mark_used("devine", account="x01")

    assert entry.status == USED
    assert entry.account == "x01"
    state = json.loads((tmp_path / "usernames.state.json").read_text(encoding="utf-8"))
    assert state["entries"]["devine"]["account"] == "x01"


def test_a_utf8_bom_does_not_corrupt_the_first_name(tmp_path: Path) -> None:
    source = tmp_path / "usernames.txt"
    source.write_bytes(b"\xef\xbb\xbfdevine\ndevine_x\n")
    vault = UsernameVault(source, tmp_path / "state.json")

    assert vault.names == ["devine", "devine_x"]
    assert vault.next_username() == "devine"


def test_generated_names_are_recorded_with_a_source(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "")
    entry = vault.add_generated("devine_7")

    assert entry.status == AVAILABLE
    assert entry.source == "generated"
    assert "devine_7" in vault.known


def test_generator_respects_the_length_and_character_rules() -> None:
    generator = UsernameGenerator("devine", exclude=frozenset(), rng=random.Random(7))
    for _ in range(200):
        candidate = generator._token(2)
        name = "devine" + candidate
        assert validate(name) == name


def test_a_seeded_generator_reproduces_the_sequence() -> None:
    first = [UsernameGenerator("devine", rng=random.Random(11)).generate() for _ in range(1)]
    second = [UsernameGenerator("devine", rng=random.Random(11)).generate() for _ in range(1)]
    assert first == second


def test_the_base_name_is_offered_first() -> None:
    generator = UsernameGenerator("devine", rng=random.Random(3))
    assert generator.generate() == "devine"


def test_known_names_are_excluded() -> None:
    generator = UsernameGenerator("devine", exclude=frozenset({"devine"}), rng=random.Random(3))
    candidate = generator.generate()
    assert candidate != "devine"
    assert validate(candidate) == candidate


def test_exhaustion_reports_the_number_of_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import itertools

    generator = UsernameGenerator(
        "devine", exclude=frozenset({"devine"}), max_attempts=3, rng=random.Random(5)
    )
    monkeypatch.setattr(generator, "candidates", lambda: itertools.repeat("devine"))
    with pytest.raises(UsernameExhausted) as exc:
        generator.generate()
    assert exc.value.code == E_USERNAME_EXHAUSTED
    assert exc.value.attempts == 3


def test_a_full_length_base_only_allows_itself() -> None:
    base = "a" * MAX_LENGTH
    generator = UsernameGenerator(base, rng=random.Random(1))
    assert generator.generate() == base
    with pytest.raises(UsernameExhausted):
        UsernameGenerator(base, exclude=frozenset({base}), max_attempts=2).generate()
