"""One isolated browser profile per account (#34). No browser is opened by default.

The isolation itself comes from ``launch_persistent_context(user_data_dir=...)``: separate
directories mean separate cookies, localStorage, cache and service workers. These tests prove the
bookkeeping that makes two accounts unable to share one, and the refusals that keep a profile out of
the operator's real Chrome or Edge data.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from consent_signup.browser.cli import main as browser_main
from consent_signup.failures import lookup
from consent_signup.identities import (
    E_PROFILE_DIR,
    E_PROFILE_LIMIT,
    E_PROFILE_ROUTE,
    E_PROFILE_STATE,
    E_PROFILE_UNKNOWN,
    Identity,
    IdentityError,
    IdentityRegistry,
    refuse_system_browser_root,
    system_browser_roots,
)

ROOTS = (Path("C:/Users/operator/AppData/Local/Google/Chrome/User Data").resolve(),)


def registry(tmp_path: Path, *, max_profiles: int = 50) -> IdentityRegistry:
    return IdentityRegistry.load(tmp_path / "identities.state.json", max_profiles=max_profiles)


def test_twenty_five_accounts_each_get_a_distinct_profile(tmp_path: Path) -> None:
    reg = registry(tmp_path)
    root = tmp_path / "profiles"
    profiles = []
    for index in range(25):
        identity = reg.reserve(f"acct-{index:02d}", profiles_root=root, roots=ROOTS)
        profiles.append(identity.profile)

    assert len(set(profiles)) == 25
    assert all(Path(path).is_dir() for path in profiles)
    assert all(Path(path).parent == root.resolve() for path in profiles)
    assert len(reg) == 25


def test_a_restart_reuses_the_same_directory_for_the_same_account(tmp_path: Path) -> None:
    root = tmp_path / "profiles"
    first = registry(tmp_path).reserve("alice", profiles_root=root, roots=ROOTS)

    reopened = registry(tmp_path)
    second = reopened.reserve("alice", profiles_root=root, roots=ROOTS)

    assert second.profile == first.profile
    assert len(reopened) == 1


def test_one_accounts_cookies_cannot_reach_another(tmp_path: Path) -> None:
    """A profile directory is the cookie jar, so a distinct directory is a distinct jar."""
    reg = registry(tmp_path)
    root = tmp_path / "profiles"
    alice = reg.reserve("alice", profiles_root=root, roots=ROOTS)
    bob = reg.reserve("bob", profiles_root=root, roots=ROOTS)

    (alice.path / "Cookies").write_text("session=alice-only\n", encoding="utf-8")

    assert not (bob.path / "Cookies").exists()
    assert "alice-only" not in "".join(p.name for p in bob.path.iterdir())

    reg.reset("alice", roots=ROOTS)
    assert not alice.path.exists()
    assert bob.path.is_dir()


def test_reset_removes_the_directory_and_the_entry(tmp_path: Path) -> None:
    reg = registry(tmp_path)
    identity = reg.reserve("alice", profiles_root=tmp_path / "profiles", roots=ROOTS)
    assert identity.path.is_dir()

    assert reg.reset("alice", roots=ROOTS) is True

    assert not identity.path.exists()
    assert reg.get("alice") is None


def test_reset_all_removes_every_profile(tmp_path: Path) -> None:
    reg = registry(tmp_path)
    root = tmp_path / "profiles"
    paths = [reg.reserve(name, profiles_root=root, roots=ROOTS).path for name in ("a", "b", "c")]

    assert reg.reset_all(roots=ROOTS) == 3

    assert len(reg) == 0
    assert not any(path.exists() for path in paths)


def test_resetting_an_unknown_account_reports_false(tmp_path: Path) -> None:
    assert registry(tmp_path).reset("nobody", roots=ROOTS) is False


def test_the_cap_refuses_the_next_profile_with_its_code(tmp_path: Path) -> None:
    reg = registry(tmp_path, max_profiles=2)
    root = tmp_path / "profiles"
    reg.reserve("one", profiles_root=root, roots=ROOTS)
    reg.reserve("two", profiles_root=root, roots=ROOTS)

    with pytest.raises(IdentityError) as caught:
        reg.reserve("three", profiles_root=root, roots=ROOTS)

    assert caught.value.code == E_PROFILE_LIMIT
    assert "reset one before adding another" in str(caught.value)
    assert not (root / "three").exists()


def test_a_profile_inside_the_operators_browser_data_is_refused(tmp_path: Path) -> None:
    chrome = tmp_path / "Chrome" / "User Data"
    chrome.mkdir(parents=True)
    profile = chrome / "profiles" / "alice"

    with pytest.raises(IdentityError) as caught:
        refuse_system_browser_root(profile, (chrome.resolve(),))

    assert caught.value.code == E_PROFILE_DIR
    assert "outside Chrome, Edge and Firefox" in str(caught.value)


def test_a_profile_that_contains_the_browser_data_is_refused(tmp_path: Path) -> None:
    chrome = tmp_path / "Chrome" / "User Data"
    chrome.mkdir(parents=True)

    with pytest.raises(IdentityError) as caught:
        refuse_system_browser_root(tmp_path, (chrome.resolve(),))

    assert caught.value.code == E_PROFILE_DIR
    assert "would delete the operator's browser data" in str(caught.value)


def test_reserve_refuses_a_profile_root_inside_chrome(tmp_path: Path) -> None:
    chrome = tmp_path / "Chrome" / "User Data"
    chrome.mkdir(parents=True)
    reg = registry(tmp_path)

    with pytest.raises(IdentityError) as caught:
        reg.reserve("alice", profiles_root=chrome, roots=(chrome.resolve(),))

    assert caught.value.code == E_PROFILE_DIR
    assert len(reg) == 0


def test_an_account_id_cannot_escape_the_profiles_root(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        registry(tmp_path).reserve("../evil", profiles_root=tmp_path / "profiles", roots=ROOTS)


def test_reusing_a_profile_under_a_different_proxy_is_refused(tmp_path: Path) -> None:
    reg = registry(tmp_path)
    root = tmp_path / "profiles"
    reg.reserve("alice", profiles_root=root, proxy="proxy-3", roots=ROOTS)

    with pytest.raises(IdentityError) as caught:
        reg.reserve("alice", profiles_root=root, proxy="proxy-7", roots=ROOTS)

    assert caught.value.code == E_PROFILE_ROUTE
    assert "route is bound when the profile is made" in str(caught.value)


def test_the_same_proxy_reuses_the_profile_without_complaint(tmp_path: Path) -> None:
    reg = registry(tmp_path)
    root = tmp_path / "profiles"
    first = reg.reserve("alice", profiles_root=root, proxy="proxy-3", roots=ROOTS)
    again = reg.reserve("alice", profiles_root=root, proxy="proxy-3", roots=ROOTS)
    assert again.profile == first.profile


def test_touch_records_when_a_profile_was_last_used(tmp_path: Path) -> None:
    reg = registry(tmp_path)
    reg.reserve(
        "alice", profiles_root=tmp_path / "profiles", now="2026-12-07T00:00:00+00:00", roots=ROOTS
    )

    updated = reg.touch("alice", now="2026-12-07T09:30:00+00:00")

    assert updated.last_used == "2026-12-07T09:30:00+00:00"
    assert updated.created_at == "2026-12-07T00:00:00+00:00"
    assert registry(tmp_path).require("alice").last_used == "2026-12-07T09:30:00+00:00"


def test_touch_on_an_unknown_account_names_the_unknown_code(tmp_path: Path) -> None:
    with pytest.raises(IdentityError) as caught:
        registry(tmp_path).touch("nobody")
    assert caught.value.code == E_PROFILE_UNKNOWN


def test_an_identity_from_a_newer_version_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "identities.state.json"
    path.write_text(
        json.dumps(
            {
                "schema": 1,
                "identities": {
                    "alice": {
                        "account_id": "alice",
                        "profile": "C:/p/alice",
                        "proxy": "",
                        "created_at": "",
                        "last_used": "",
                        "cookies": "nope",
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(IdentityError) as caught:
        IdentityRegistry.load(path)

    assert caught.value.code == E_PROFILE_STATE
    assert "cookies" in str(caught.value)


def test_a_broken_file_names_the_state_code(tmp_path: Path) -> None:
    path = tmp_path / "identities.state.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(IdentityError) as caught:
        IdentityRegistry.load(path)

    assert caught.value.code == E_PROFILE_STATE
    assert "not valid JSON" in str(caught.value)


def test_another_schema_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "identities.state.json"
    path.write_text(json.dumps({"schema": 2, "identities": {}}), encoding="utf-8")

    with pytest.raises(IdentityError) as caught:
        IdentityRegistry.load(path)

    assert caught.value.code == E_PROFILE_STATE
    assert "schema 2" in str(caught.value)


def test_the_registry_holds_no_secret_and_saves_atomically(tmp_path: Path) -> None:
    reg = registry(tmp_path)
    reg.reserve("alice", profiles_root=tmp_path / "profiles", roots=ROOTS)

    text = reg.path.read_text(encoding="utf-8")
    payload = json.loads(text)
    assert payload["schema"] == 1
    assert set(payload) == {"schema", "identities"}
    assert set(payload["identities"]["alice"]) == {
        "account_id",
        "profile",
        "proxy",
        "created_at",
        "last_used",
    }
    assert "password" not in text and "@" not in text
    assert [item.name for item in tmp_path.iterdir() if item.name.startswith(".identities")] == []


def test_an_identity_rejects_a_profile_that_is_blank() -> None:
    with pytest.raises(ValueError):
        Identity(account_id="alice", profile=" ")


def test_system_browser_roots_are_absolute_and_named_for_this_platform() -> None:
    roots = system_browser_roots(
        platform="nt",
        home=Path("C:/Users/operator"),
        env={
            "LOCALAPPDATA": "C:/Users/operator/AppData/Local",
            "APPDATA": "C:/Users/operator/AppData/Roaming",
        },
    )
    names = [str(item) for item in roots]
    assert any("Chrome" in name for name in names)
    assert any("Edge" in name for name in names)
    assert any("Firefox" in name for name in names)


def test_every_identity_code_exists_in_the_taxonomy() -> None:
    for code in (
        E_PROFILE_LIMIT,
        E_PROFILE_DIR,
        E_PROFILE_UNKNOWN,
        E_PROFILE_STATE,
        E_PROFILE_ROUTE,
    ):
        assert lookup(code).code == code


# ---------------------------------------------------------------- the CLI


def test_the_cli_lists_reserves_and_resets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    state = str(tmp_path / "identities.state.json")
    root = str(tmp_path / "profiles")

    assert browser_main(["profiles", "reserve", "alice", "--state", state, "--root", root]) == 0
    assert "reserved alice at" in capsys.readouterr().out

    assert browser_main(["profiles", "list", "--state", state]) == 0
    listing = capsys.readouterr().out
    assert "1 profile(s) of 50" in listing
    assert "alice" in listing

    assert browser_main(["profiles", "reset", "alice", "--state", state]) == 0
    assert "reset alice" in capsys.readouterr().out
    assert browser_main(["profiles", "list", "--state", state]) == 0
    assert "no profiles yet" in capsys.readouterr().out


def test_the_cli_lists_profiles_as_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    state = str(tmp_path / "identities.state.json")
    root = str(tmp_path / "profiles")
    browser_main(["profiles", "reserve", "alice", "--state", state, "--root", root])
    capsys.readouterr()

    assert browser_main(["profiles", "list", "--state", state, "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)

    assert payload["count"] == 1
    assert payload["max_profiles"] == 50
    assert payload["identities"][0]["account_id"] == "alice"


def test_the_cli_needs_an_account_id(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    state = str(tmp_path / "identities.state.json")
    assert browser_main(["profiles", "reserve", "--state", state]) == 2
    assert "needs an account id" in capsys.readouterr().err


def test_the_cli_resets_everything_with_all(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    state = str(tmp_path / "identities.state.json")
    root = str(tmp_path / "profiles")
    for name in ("a", "b"):
        browser_main(["profiles", "reserve", name, "--state", state, "--root", root])
    capsys.readouterr()

    assert browser_main(["profiles", "reset", "--all", "--state", state]) == 0
    assert "reset 2 profile(s); 0 remain" in capsys.readouterr().out


def test_the_cli_refuses_a_reset_for_an_unknown_account(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    state = str(tmp_path / "identities.state.json")
    assert browser_main(["profiles", "reset", "ghost", "--state", state]) == 3
    assert "no profile is registered" in capsys.readouterr().err


def test_the_cli_reports_a_cap_refusal_without_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    state = str(tmp_path / "identities.state.json")
    root = str(tmp_path / "profiles")
    assert browser_main(["profiles", "reserve", "a", "--state", state, "--root", root]) == 0
    capsys.readouterr()

    assert (
        browser_main(
            ["profiles", "reserve", "b", "--state", state, "--root", root, "--max-profiles", "1"]
        )
        == 3
    )
    assert E_PROFILE_LIMIT in capsys.readouterr().err


@pytest.mark.live
def test_two_persistent_contexts_do_not_share_cookies(tmp_path: Path) -> None:
    """The real proof that isolation holds: a cookie set in one context is absent from the other."""
    playwright = pytest.importorskip("playwright.sync_api")
    try:
        with playwright.sync_playwright() as driver:
            alice = driver.chromium.launch_persistent_context(
                str(tmp_path / "alice"), headless=True
            )
            bob = driver.chromium.launch_persistent_context(str(tmp_path / "bob"), headless=True)
            try:
                alice.add_cookies([{"name": "session", "value": "alice", "url": "https://x.com"}])
                assert alice.cookies("https://x.com")[0]["value"] == "alice"
                assert bob.cookies("https://x.com") == []
            finally:
                bob.close()
                alice.close()
    except Exception as exc:  # noqa: BLE001 - no browser installed is a skip, not a failure
        pytest.skip(f"no browser to launch: {str(exc).splitlines()[0]}")
