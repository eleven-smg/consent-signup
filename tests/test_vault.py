"""Tests for the file-backed email vault (issue #26)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from consent_signup.aliases import AliasGenerator
from consent_signup.vault import (
    AVAILABLE,
    FAILED,
    RESERVED,
    USED,
    AddressUnavailable,
    EmailVault,
    VaultBusy,
    VaultExhausted,
)

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)


def make_vault(tmp_path, lines: str, **kwargs) -> EmailVault:
    source = tmp_path / "emails.txt"
    source.write_text(lines, encoding="utf-8")
    return EmailVault(source, tmp_path / "emails.state.json", **kwargs)


def test_reads_the_list_and_skips_noise(tmp_path) -> None:
    vault = make_vault(
        tmp_path,
        """
        # plus aliases
        devine+x01@gmail.com

        DEVINE+X02@gmail.com
        not-an-address
        devine+x01@gmail.com
        """,
    )
    assert vault.addresses == ["devine+x01@gmail.com", "devine+x02@gmail.com"]
    assert vault.summary() == {AVAILABLE: 2, RESERVED: 0, USED: 0, FAILED: 0}


def test_a_utf8_bom_does_not_corrupt_the_first_address(tmp_path) -> None:
    source = tmp_path / "emails.txt"
    source.write_bytes(b"\xef\xbb\xbfdevine+x01@gmail.com\ndevine+x02@gmail.com\n")

    vault = EmailVault(source)
    assert vault.addresses == ["devine+x01@gmail.com", "devine+x02@gmail.com"]


def test_next_address_follows_file_order(tmp_path) -> None:
    vault = make_vault(tmp_path, "b@gmail.com\na@gmail.com\n")
    assert vault.next_address() == "b@gmail.com"


def test_reserve_marks_and_persists(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\nb@gmail.com\n")
    vault.reserve("a@gmail.com", account="x01", now=NOW)

    assert vault.status("a@gmail.com") == RESERVED
    assert vault.next_address(now=NOW) == "b@gmail.com"

    saved = json.loads((tmp_path / "emails.state.json").read_text(encoding="utf-8"))
    assert saved["entries"]["a@gmail.com"]["status"] == RESERVED
    assert saved["entries"]["a@gmail.com"]["account"] == "x01"
    assert saved["entries"]["a@gmail.com"]["reserved_until"].endswith("+00:00")


def test_a_reservation_expires_so_a_crash_does_not_burn_it(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\n")
    vault.reserve("a@gmail.com", now=NOW)

    assert vault.next_address(now=NOW + timedelta(minutes=5)) is None
    assert vault.next_address(now=NOW + timedelta(minutes=11)) == "a@gmail.com"


def test_mark_used_records_the_account_and_clears_the_reservation(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\n")
    vault.reserve("a@gmail.com", now=NOW)
    vault.mark_used("a@gmail.com", account="x01", now=NOW)

    entry = vault.entries["a@gmail.com"]
    assert entry.status == USED
    assert entry.account == "x01"
    assert entry.reserved_until is None
    assert vault.next_address() is None


def test_mark_failed_removes_it_from_the_queue(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\n")
    vault.mark_failed("a@gmail.com", now=NOW)
    assert vault.status("a@gmail.com") == FAILED
    assert vault.next_address() is None


def test_state_survives_a_new_instance(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\n")
    vault.mark_used("a@gmail.com", account="x01", now=NOW)

    again = make_vault(tmp_path, "a@gmail.com\n")
    assert again.status("a@gmail.com") == USED
    assert again.next_address() is None


def test_addresses_removed_from_the_list_stay_known_but_leave_the_queue(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\nb@gmail.com\n")
    vault.mark_used("a@gmail.com", now=NOW)

    source = tmp_path / "emails.txt"
    source.write_text("b@gmail.com\n", encoding="utf-8")
    vault.reload()

    assert vault.addresses == ["b@gmail.com"]
    assert "a@gmail.com" in vault.known


def test_generated_alias_is_appended_and_usable(tmp_path) -> None:
    vault = make_vault(tmp_path, "devine+x01@gmail.com\n")
    vault.mark_used("devine+x01@gmail.com", now=NOW)

    generator = AliasGenerator("devine@gmail.com", seed=3, exclude=vault.known)
    candidate = generator.next_alias()
    assert candidate is not None

    vault.add_generated(candidate, now=NOW)
    assert vault.entries[candidate].source == "generated"
    assert vault.next_address() == candidate


def test_generated_alias_is_never_a_repeat(tmp_path) -> None:
    vault = make_vault(tmp_path, "devine+x01@gmail.com\n")
    vault.add_generated("devine+x01@gmail.com")

    assert len(vault.addresses) == 1
    assert vault.status("devine+x01@gmail.com") == AVAILABLE


def test_reserving_an_unknown_address_fails(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\n")
    with pytest.raises(KeyError):
        vault.reserve("nope@gmail.com")


def test_unknown_address_has_no_status(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\n")
    assert vault.status("nope@gmail.com") is None


def test_bad_schema_is_a_hard_error(tmp_path) -> None:
    make_vault(tmp_path, "a@gmail.com\n")
    (tmp_path / "emails.state.json").write_text(json.dumps({"schema": 99}), encoding="utf-8")

    with pytest.raises(ValueError, match="unsupported vault schema"):
        make_vault(tmp_path, "a@gmail.com\n")


def test_state_write_leaves_no_temporary_file(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\n")
    vault.mark_used("a@gmail.com", now=NOW)

    leftovers = [item.name for item in tmp_path.iterdir() if item.name.startswith(".vault-")]
    assert leftovers == []


def test_source_file_is_never_rewritten(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\n")
    before = (tmp_path / "emails.txt").read_text(encoding="utf-8")

    vault.reserve("a@gmail.com", now=NOW)
    vault.mark_used("a@gmail.com", account="x01", now=NOW)

    assert (tmp_path / "emails.txt").read_text(encoding="utf-8") == before


def test_reserving_a_used_address_is_refused(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\n")
    vault.mark_used("a@gmail.com", account="x01", now=NOW)

    with pytest.raises(AddressUnavailable, match="used"):
        vault.reserve("a@gmail.com", now=NOW)


def test_a_live_reservation_cannot_be_taken_again(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\n")
    vault.reserve("a@gmail.com", now=NOW)

    with pytest.raises(AddressUnavailable, match="reserved until"):
        vault.reserve("a@gmail.com", now=NOW + timedelta(minutes=1))


def test_held_lock_refuses_a_second_run(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\n")
    lock = tmp_path / "emails.state.json.lock"
    lock.write_text("other-run", encoding="utf-8")

    with pytest.raises(VaultBusy, match="locked"):
        vault.reserve("a@gmail.com", now=NOW)

    lock.unlink()
    assert vault.reserve("a@gmail.com", now=NOW).status == RESERVED


def test_lock_is_released_after_an_error(tmp_path) -> None:
    vault = make_vault(tmp_path, "a@gmail.com\n")

    with pytest.raises(KeyError):
        vault.reserve("missing@gmail.com", now=NOW)

    assert not (tmp_path / "emails.state.json.lock").exists()
    assert vault.reserve("a@gmail.com", now=NOW).status == RESERVED


def test_second_instance_sees_the_reservation(tmp_path) -> None:
    first = make_vault(tmp_path, "a@gmail.com\n")
    second = make_vault(tmp_path, "a@gmail.com\n")

    first.reserve("a@gmail.com", now=NOW)

    with pytest.raises(AddressUnavailable):
        second.reserve("a@gmail.com", now=NOW)


def test_next_generated_adds_an_available_alias(tmp_path) -> None:
    vault = make_vault(tmp_path, "devine+x01@gmail.com\n")
    vault.mark_used("devine+x01@gmail.com", now=NOW)

    generated = vault.next_address_or_generate("devine@gmail.com", now=NOW)

    assert "@" in generated
    assert vault.status(generated) == AVAILABLE
    assert vault.entries[generated].source == "generated"
    assert vault.next_address(now=NOW) == generated


def test_generation_is_bounded_and_reports_the_count(tmp_path, monkeypatch) -> None:
    class AlwaysKnown:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def next_alias(self) -> str:
            return "devine@gmail.com"

    monkeypatch.setattr("consent_signup.vault.AliasGenerator", AlwaysKnown)
    vault = make_vault(tmp_path, "devine@gmail.com\n")

    with pytest.raises(VaultExhausted) as caught:
        vault.next_generated("devine@gmail.com", attempts=3, now=NOW)

    assert caught.value.tried == 3
    assert caught.value.code == "E-VAULT-EMAIL-EXHAUSTED"
