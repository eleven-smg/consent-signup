"""Tests for proxy pool allocation (#32)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from consent_signup.egress import (
    E_EGRESS_LOST,
    E_EGRESS_STATE,
    Allocation,
    EgressConfig,
    EgressError,
    EgressLost,
    allocate,
    load_proxies,
    parse_proxy,
    plan,
    share_for,
)


def proxy(index: int, *, host: str = "127.0.0.1") -> str:
    return f"http://user{index}:pass{index}@{host}:{8000 + index}"


def pool(count: int) -> list:
    return [parse_proxy(proxy(index)) for index in range(count)]


def accounts(count: int) -> list[str]:
    return [f"account-{index}" for index in range(count)]


def per_proxy(allocation: Allocation) -> dict[str, int]:
    counts: dict[str, int] = {}
    for label in allocation.assignments.values():
        counts[label] = counts.get(label, 0) + 1
    return counts


# ---------------------------------------------------------------- the five rows


def test_ten_proxies_ten_accounts_is_one_each() -> None:
    allocation = allocate(accounts(10), pool(10))
    assert sorted(per_proxy(allocation).values()) == [1] * 10
    assert allocation.proxy_count == 10


def test_ten_proxies_twenty_accounts_is_two_each() -> None:
    allocation = allocate(accounts(20), pool(10))
    assert sorted(per_proxy(allocation).values()) == [2] * 10
    assert allocation.share == 2


def test_one_proxy_twenty_accounts_is_all_through_it() -> None:
    allocation = allocate(accounts(20), pool(1))
    assert set(per_proxy(allocation).values()) == {20}
    assert allocation.proxy_count == 1


def test_three_proxies_two_accounts_leaves_one_idle() -> None:
    allocation = allocate(accounts(2), pool(3))
    assert len(per_proxy(allocation)) == 2
    assert allocation.proxy_count == 3
    assert set(per_proxy(allocation).values()) == {1}


def test_two_proxies_ten_accounts_is_five_each() -> None:
    allocation = allocate(accounts(10), pool(2))
    assert sorted(per_proxy(allocation).values()) == [5, 5]


def test_the_ceil_remainder_is_balanced() -> None:
    allocation = allocate(accounts(11), pool(10))
    counts = sorted(per_proxy(allocation).values(), reverse=True)
    assert counts == [2] + [1] * 9
    assert allocation.share == 2


def test_more_proxies_than_accounts_never_shares() -> None:
    allocation = allocate(accounts(3), pool(10))
    assert len(allocation.assignments) == 3
    assert set(per_proxy(allocation).values()) == {1}
    assert allocation.proxy_count == 10


# ------------------------------------------------------------------ save/reload


def test_allocation_is_identical_after_save_and_reload(tmp_path: Path) -> None:
    original = allocate(accounts(11), pool(4))
    path = original.save(tmp_path / "egress.state.json")

    reloaded = Allocation.load(path)

    assert reloaded.to_dict() == original.to_dict()
    assert reloaded.assignments == original.assignments


def test_resume_keeps_the_saved_mapping_even_with_a_new_order(tmp_path: Path) -> None:
    first = plan(
        "proxy", accounts(4), proxies_file=write_pool(tmp_path, 2), state_path=tmp_path / "s.json"
    )
    resumed = plan(
        "proxy",
        list(reversed(accounts(4))),
        proxies_file=write_pool(tmp_path, 2),
        state_path=tmp_path / "s.json",
    )

    assert resumed.assignments == first.assignments


def write_pool(tmp_path: Path, count: int) -> Path:
    path = tmp_path / "proxies.txt"
    path.write_text("\n".join(proxy(index) for index in range(count)) + "\n", encoding="utf-8")
    return path


# ----------------------------------------------------------------------- health


def test_a_dead_proxy_is_dropped_before_allocation_and_counted(tmp_path: Path) -> None:
    proxies = pool(4)
    live = {proxies[0].label, proxies[2].label, proxies[3].label}
    allocation = plan(
        "proxy",
        accounts(6),
        proxies_file=write_pool(tmp_path, 4),
        health=lambda item: item.label in live,
        state_path=tmp_path / "state.json",
    )

    assert allocation.dropped == 1
    assert allocation.proxy_count == 3
    assert proxies[1].label not in allocation.assignments.values()


def test_mid_account_loss_pauses_and_never_rotates() -> None:
    allocation = allocate(["account-0"], pool(2))
    pinned = allocation.proxy_for("account-0")

    assert allocation.assert_sticky("account-0", {pinned}) == pinned
    with pytest.raises(EgressLost) as exc:
        allocation.assert_sticky("account-0", {"http://other:9999"})
    assert exc.value.code == E_EGRESS_LOST
    # The pin is unchanged after the refusal.
    assert allocation.proxy_for("account-0") == pinned


# ------------------------------------------------------------------ direct mode


def test_direct_never_opens_the_proxy_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    missing = tmp_path / "must-not-be-opened.txt"

    def boom(*args: object, **kwargs: object) -> object:
        raise AssertionError("proxy file was opened in direct mode")

    monkeypatch.setattr(Path, "read_text", boom)

    allocation = plan("direct", accounts(3), proxies_file=missing, state_path=tmp_path / "s.json")

    assert allocation.assignments == {}
    assert allocation.mode == "direct"
    assert not (tmp_path / "s.json").exists()


# ------------------------------------------------------------------- file format


def test_comments_blank_lines_and_credentials_are_supported(tmp_path: Path) -> None:
    path = tmp_path / "proxies.txt"
    path.write_text(
        "# my pool\n\nsocks5://me:secret@10.0.0.1:1080\nhttp://10.0.0.2:8080\n",
        encoding="utf-8",
    )

    proxies = load_proxies(path)

    assert [item.label for item in proxies] == [
        "socks5://10.0.0.1:1080",
        "http://10.0.0.2:8080",
    ]
    assert proxies[0].has_credentials
    assert "secret" not in proxies[0].label
    assert "secret" not in repr(proxies[0])


@pytest.mark.parametrize(
    "line",
    [
        "10.0.0.1:8080",
        "http://10.0.0.1",
        "http://:8080",
        "http://10.0.0.1:notaport",
    ],
)
def test_bad_proxy_lines_are_refused(line: str) -> None:
    with pytest.raises(EgressError):
        parse_proxy(line)


def test_a_missing_proxy_file_is_a_typed_error(tmp_path: Path) -> None:
    with pytest.raises(EgressError):
        load_proxies(tmp_path / "none.txt")


def test_a_corrupt_state_file_is_a_typed_error(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text("not json", encoding="utf-8")
    with pytest.raises(EgressError) as exc:
        Allocation.load(path)
    assert exc.value.code == E_EGRESS_STATE


def test_the_state_file_holds_labels_not_credentials(tmp_path: Path) -> None:
    allocation = allocate(accounts(2), pool(2))
    path = allocation.save(tmp_path / "state.json")
    text = path.read_text(encoding="utf-8")

    assert "pass0" not in text
    assert "user0" not in text
    assert json.loads(text)["assignments"]


def test_bad_mode_and_empty_pool_are_refused() -> None:
    with pytest.raises(EgressError):
        EgressConfig(mode="rotate")  # type: ignore[arg-type]
    with pytest.raises(EgressError):
        allocate(accounts(1), [])


def test_share_for_is_ceil() -> None:
    assert share_for(10, 10) == 1
    assert share_for(20, 10) == 2
    assert share_for(11, 10) == 2
    assert share_for(2, 10) == 1
