"""Tests for the append-only account record (#37)."""

from __future__ import annotations

import csv
import json
import os
import stat
from pathlib import Path

import pytest

from consent_signup.accounts import (
    E_ACCOUNT_DUPLICATE,
    E_ACCOUNT_EXPORT_INSIDE_REPO,
    AccountError,
    AccountStore,
    masked_rows,
)


def make_store(tmp_path: Path) -> AccountStore:
    return AccountStore(tmp_path / "accounts.jsonl")


def add_account(store: AccountStore, **overrides: object):
    values: dict[str, object] = {
        "platform": "x",
        "username": "devine_x",
        "email": "devine@gmail.com",
        "alias_used": "devine+x01@gmail.com",
        "email_identity": "devine@gmail.com",
        "display_name": "Devine",
        "birthdate": "1994-06-12",
        "bio": "Hiking most days.",
        "avatar": "data/avatars/example.png",
        "password_ref": "consent-signup/accounts/demo/password",
        "password_source": "generated",
        "proxy_label": "proxy-3",
        "profile_dir": ".runs/demo/profiles/demo",
    }
    values.update(overrides)
    return store.append_create(**values)  # type: ignore[arg-type]


def test_create_appends_one_json_line(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    account = add_account(store)

    lines = (tmp_path / "accounts.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["kind"] == "create"
    assert record["schema"] == 1
    assert record["account_id"] == account.account_id
    assert record["username"] == "devine_x"
    assert record["alias_used"] == "devine+x01@gmail.com"
    assert record["bio"] == "Hiking most days."
    assert record["avatar"] == "data/avatars/example.png"
    assert record["status"] == "confirmed"
    assert record["health"] == {"score": None, "checked_at": None}
    assert "password" not in record


def test_duplicate_username_is_refused_case_insensitively(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    add_account(store)

    with pytest.raises(AccountError) as exc:
        add_account(store, username="DEVINE_X", alias_used="devine+x02@gmail.com")
    assert exc.value.code == E_ACCOUNT_DUPLICATE
    assert "already exists" in str(exc.value)


def test_duplicate_alias_is_refused(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    add_account(store)

    with pytest.raises(AccountError) as exc:
        add_account(store, username="other", alias_used="DEVINE+X01@gmail.com")
    assert exc.value.code == E_ACCOUNT_DUPLICATE
    assert "alias already used" in str(exc.value)


def test_update_folds_the_latest_state(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    account = add_account(store)

    updated = store.append_update(
        account.account_id,
        status="suspended",
        health={"score": 12, "checked_at": "2026-12-04T10:00:00+00:00"},
        bio="Updated bio",
        avatar="data/avatars/updated.png",
    )

    assert updated.status == "suspended"
    assert updated.health["score"] == 12
    assert updated.bio == "Updated bio"
    assert updated.avatar == "data/avatars/updated.png"
    assert store.accounts()[account.account_id].status == "suspended"
    lines = (tmp_path / "accounts.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["status"] == "confirmed"
    assert json.loads(lines[1])["kind"] == "update"


def test_update_for_unknown_account_is_refused(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    with pytest.raises(AccountError) as exc:
        store.append_update("missing", status="suspended")
    assert exc.value.code == "E-ACCOUNT-UNKNOWN"


def test_partial_last_line_is_skipped_with_a_warning(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    account = add_account(store)
    with (tmp_path / "accounts.jsonl").open("a", encoding="utf-8") as handle:
        handle.write('{"kind": "create", "schema": 1, "account_id": "partial"')

    with pytest.warns(RuntimeWarning, match="partial final"):
        folded = store.accounts()

    assert list(folded) == [account.account_id]


def test_corrupt_middle_line_is_a_hard_error(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    add_account(store)
    path = tmp_path / "accounts.jsonl"
    path.write_text(
        path.read_text(encoding="utf-8") + "not json\n" + '{"kind":"create","schema":1}\n',
        encoding="utf-8",
    )

    with pytest.raises(AccountError, match="corrupt"):
        store.accounts()


def test_unknown_schema_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "accounts.jsonl"
    path.write_text('{"kind": "create", "schema": 2}\n', encoding="utf-8")
    with pytest.raises(AccountError, match="unsupported account schema"):
        AccountStore(path).accounts()


@pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits are not meaningful on Windows")
def test_the_file_is_owner_only(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    add_account(store)
    mode = stat.S_IMODE((tmp_path / "accounts.jsonl").stat().st_mode)
    assert mode == 0o600


def test_default_export_has_no_secret_column(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    add_account(store)
    add_account(store, username="second", alias_used="devine+x02@gmail.com")

    destination = store.export_csv(tmp_path / "accounts.csv")
    with destination.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    assert "password" not in rows[0]
    assert "password_ref" in rows[0]
    assert {row["username"] for row in rows} == {"devine_x", "second"}


def test_export_with_secrets_refuses_inside_the_repository(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    add_account(store)

    with pytest.raises(AccountError) as exc:
        store.export_csv(
            tmp_path / "inside.csv",
            include_secrets=True,
            secrets_provider=lambda account: "EXAMPLE-ONLY-password",
            forbid_root=tmp_path,
        )
    assert exc.value.code == E_ACCOUNT_EXPORT_INSIDE_REPO


def test_export_with_secrets_writes_outside_the_repository(tmp_path: Path) -> None:
    store = make_store(tmp_path / "state")
    add_account(store)
    destination = tmp_path / "outside.csv"

    store.export_csv(
        destination,
        include_secrets=True,
        secrets_provider=lambda account: "EXAMPLE-ONLY-password",
        forbid_root=tmp_path / "state",
    )

    with destination.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["password"] == "EXAMPLE-ONLY-password"


def test_masked_rows_hide_the_address(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    add_account(store)
    rows = masked_rows(store.accounts().values(), lambda value: "d*********@gmail.com")

    assert rows[0]["address"] == "d*********@gmail.com"
    assert "devine+x01" not in json.dumps(rows)
    assert "devine@gmail.com" not in json.dumps(rows)
