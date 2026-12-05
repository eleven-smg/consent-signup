"""Tests for password generation and the supplied-pool vault (#38)."""

from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path

import pytest

from consent_signup.passwords import (
    E_PASSWORD_POOL_EMPTY,
    E_VAULT_NO_KEYRING,
    E_VAULT_NO_PASSWORD,
    MemoryStore,
    PasswordError,
    PasswordPolicy,
    PasswordPool,
    PasswordPoolEmpty,
    PasswordVault,
    VaultUnavailable,
    generate_password,
    password_ref,
)


def make_pool(tmp_path: Path, text: str, **kwargs: object) -> PasswordPool:
    source = tmp_path / "passwords.txt"
    source.write_text(text, encoding="utf-8")
    return PasswordPool(source, tmp_path / "passwords.state.json", **kwargs)  # type: ignore[arg-type]


def test_pool_file_is_byte_identical(tmp_path: Path) -> None:
    source = tmp_path / "passwords.txt"
    source.write_text("alpha\nbravo\ncharlie\n", encoding="utf-8")
    before = source.read_bytes()
    pool = PasswordPool(source, tmp_path / "passwords.state.json")

    for _ in range(8):
        pool.next_password()

    assert source.read_bytes() == before


def test_ten_entries_across_fifty_accounts_are_even(tmp_path: Path) -> None:
    entries = [f"pool-password-{index}" for index in range(10)]
    pool = make_pool(tmp_path, "\n".join(entries) + "\n")

    values = [pool.next_password()[0] for _ in range(50)]

    counts = Counter(values)
    assert set(counts) == set(entries)
    assert set(counts.values()) == {5}
    for start in range(0, 50, 10):
        assert len(set(values[start : start + 10])) == 10


def test_no_immediate_repeat_across_a_round_boundary(tmp_path: Path) -> None:
    pool = make_pool(tmp_path, "alpha\nbravo\n")

    values = [pool.next_password()[0] for _ in range(20)]

    for previous, current in zip(values, values[1:], strict=False):
        assert previous != current


def test_single_use_stop_raises_after_the_pool_is_spent(tmp_path: Path) -> None:
    pool = make_pool(
        tmp_path,
        "alpha\nbravo\n",
        allow_reuse=False,
        on_empty="stop",
    )
    pool.next_password()
    pool.next_password()

    with pytest.raises(PasswordPoolEmpty) as exc:
        pool.next_password()
    assert exc.value.code == E_PASSWORD_POOL_EMPTY


def test_single_use_generate_falls_back(tmp_path: Path) -> None:
    pool = make_pool(
        tmp_path,
        "alpha\nbravo\n",
        allow_reuse=False,
        on_empty="generate",
    )
    pool.next_password()
    pool.next_password()

    password, source, _ = pool.next_password()
    assert source == "generated"
    assert password not in {"alpha", "bravo"}
    assert len(password) >= 16


def test_generated_passwords_satisfy_the_policy() -> None:
    policy = PasswordPolicy()
    rng = random.Random(1234)
    for _ in range(10_000):
        password = generate_password(policy, rng)
        assert len(password) == policy.length
        assert any(character.isalpha() for character in password)
        assert any(character.isdigit() for character in password)
        assert any(character in "!@#$%^&*()-_=+[]{};:,.?" for character in password)
        assert not any(character in "O0Il1|`'\"" for character in password)
        assert not any(character.isspace() for character in password)


def test_generated_mode_never_reads_the_pool(tmp_path: Path) -> None:
    pool = make_pool(tmp_path, "alpha\nbravo\n", mode="generated")
    values = {pool.next_password()[0] for _ in range(20)}
    assert values.isdisjoint({"alpha", "bravo"})


def test_duplicate_lines_are_collapsed_with_one_warning(tmp_path: Path) -> None:
    source = tmp_path / "passwords.txt"
    source.write_text("alpha\nalpha\nbravo\n", encoding="utf-8")

    with pytest.warns(RuntimeWarning, match="duplicate password"):
        pool = PasswordPool(source, tmp_path / "passwords.state.json")

    assert pool.summary()["total"] == 2


def test_a_utf8_bom_does_not_corrupt_the_first_password(tmp_path: Path) -> None:
    source = tmp_path / "passwords.txt"
    source.write_bytes(b"\xef\xbb\xbfalpha\nbravo\n")

    pool = PasswordPool(source, tmp_path / "passwords.state.json")
    password, source_label, _ = pool.next_password()

    assert password in {"alpha", "bravo"}
    assert source_label.startswith("pool:")


def test_state_file_contains_no_password_values(tmp_path: Path) -> None:
    pool = make_pool(tmp_path, "alpha\nbravo\ncharlie\n")
    for _ in range(3):
        pool.next_password()

    state = (tmp_path / "passwords.state.json").read_text(encoding="utf-8")
    for value in ("alpha", "bravo", "charlie"):
        assert value not in state


def test_reuse_is_recorded_and_labelled(tmp_path: Path) -> None:
    pool = make_pool(tmp_path, "alpha\nbravo\n")

    first = pool.next_password()
    second = pool.next_password()
    third = pool.next_password()

    assert first[1].startswith("pool:")
    assert second[1].startswith("pool:")
    assert third[1].startswith("pool-reused:")
    assert third[2] == 1
    assert pool.summary()["reused"] == 1


def test_reuse_warns_exactly_once_per_run(tmp_path: Path) -> None:
    pool = make_pool(tmp_path, "alpha\nbravo\n")

    with pytest.warns(RuntimeWarning, match="can be linked") as caught:
        for _ in range(10):
            pool.next_password()

    assert len(caught) == 1


def test_vault_assigns_and_reveals_from_the_store(tmp_path: Path) -> None:
    pool = make_pool(tmp_path, "alpha\nbravo\n")
    store = MemoryStore()
    vault = PasswordVault(pool=pool, store=store)

    assignment = vault.assign("account-1")

    assert assignment.password in {"alpha", "bravo"}
    assert assignment.password_ref == password_ref("account-1")
    assert vault.reveal("account-1") == assignment.password


def test_memory_store_unknown_account_is_a_typed_error() -> None:
    with pytest.raises(PasswordError) as exc:
        MemoryStore().get_password("missing")
    assert exc.value.code == E_VAULT_NO_PASSWORD


def test_missing_keyring_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    import consent_signup.passwords as module

    def unavailable(name: str) -> object:
        raise ModuleNotFoundError(name)

    monkeypatch.setattr(module.importlib, "import_module", unavailable)

    with pytest.raises(VaultUnavailable) as exc:
        module.KeyringStore()
    assert exc.value.code == E_VAULT_NO_KEYRING


def test_policy_rejects_short_and_negative_values() -> None:
    with pytest.raises(ValueError):
        PasswordPolicy(length=12)
    with pytest.raises(ValueError):
        PasswordPolicy(min_letters=-1)


def test_a_held_lock_is_refused(tmp_path: Path) -> None:
    pool = make_pool(tmp_path, "alpha\n")
    (tmp_path / "passwords.state.json.lock").write_text("other", encoding="utf-8")

    with pytest.raises(PasswordError, match="locked"):
        pool.next_password()


def test_summary_counts_used_and_reused(tmp_path: Path) -> None:
    pool = make_pool(tmp_path, "alpha\nbravo\n")
    for _ in range(3):
        pool.next_password()

    summary = pool.summary()
    assert summary["total"] == 2
    assert summary["used"] == 2
    assert summary["reused"] == 1
    assert summary["rounds"] == 2


def test_export_state_is_json_with_indices_only(tmp_path: Path) -> None:
    pool = make_pool(tmp_path, "alpha\nbravo\n")
    pool.next_password()
    state = json.loads((tmp_path / "passwords.state.json").read_text(encoding="utf-8"))

    assert state["schema"] == 1
    assert isinstance(state["order"], list)
    assert all(isinstance(index, int) for index in state["order"])
    assert "alpha" not in json.dumps(state)


class _PlaintextBackend:
    """What ``keyring`` hands back when ``keyrings.alt`` is installed and nothing better is."""

    def get_password(self, service: str, username: str) -> str | None:  # pragma: no cover
        return None

    def set_password(self, service: str, username: str, value: str) -> None:
        pass


_PlaintextBackend.__module__ = "keyrings.alt.file"
_PlaintextBackend.__qualname__ = "PlaintextKeyring"


class _RealBackend:
    def get_password(self, service: str, username: str) -> str | None:  # pragma: no cover
        return None

    def set_password(self, service: str, username: str, value: str) -> None:
        pass


_RealBackend.__module__ = "keyring.backends"
_RealBackend.__qualname__ = "SecretService"


def test_a_plaintext_backend_is_named_and_refused() -> None:
    from consent_signup.passwords import backend_name, is_plaintext_backend

    assert backend_name(_PlaintextBackend()) == "keyrings.alt.file.PlaintextKeyring"
    assert is_plaintext_backend(_PlaintextBackend()) is True
    assert is_plaintext_backend(_RealBackend()) is False


def test_keyring_store_refuses_the_plaintext_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    import consent_signup.passwords as module

    class FakeKeyring:
        @staticmethod
        def get_keyring() -> object:
            return _PlaintextBackend()

    monkeypatch.setattr(module.importlib, "import_module", lambda name: FakeKeyring)

    with pytest.raises(VaultUnavailable) as exc:
        module.KeyringStore()

    assert exc.value.code == module.E_VAULT_PLAINTEXT
    assert "unencrypted" in str(exc.value)
