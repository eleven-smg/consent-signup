"""Tests for the egress health check (#25). No page is opened and no external network is used."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from consent_signup import egress_health
from consent_signup.egress import Proxy
from consent_signup.egress_health import (
    DEFAULT_PROBE_URL,
    E_EGRESS_CONFIG,
    E_EGRESS_DOWN,
    E_EGRESS_FIXED,
    E_NETWORK_NO_TUNNEL,
    EgressChoice,
    EgressHealthError,
    HealthResult,
    Observation,
    RunEgress,
    check,
    detect_tunnel,
    fetch,
)

PASSWORD = "hunter2-not-in-any-log"


def obs(ip: str, country: str = "") -> Observation:
    return Observation(ip=ip, country=country)


def proxy(password: str = PASSWORD) -> Proxy:
    return Proxy(scheme="http", host="10.0.0.1", port=8080, username="user", password=password)


# ---------------------------------------------------------------- the three modes


def test_direct_is_proven_with_one_probe() -> None:
    calls: list[tuple[str, Proxy | None]] = []

    def fake(url: str, via: Proxy | None) -> Observation:
        calls.append((url, via))
        return obs("203.0.113.7", "NG")

    result = check(EgressChoice(mode="direct"), fetch=fake)

    assert calls == [(DEFAULT_PROBE_URL, None)]
    assert result.checkpoint() == {
        "mode": "direct",
        "endpoint": "direct",
        "exit_ip": "203.0.113.7",
        "exit_country": "NG",
    }


def test_a_proxy_with_a_different_exit_ip_passes() -> None:
    def fake(url: str, via: Proxy | None) -> Observation:
        return obs("198.51.100.9", "DE") if via is not None else obs("203.0.113.7", "NG")

    choice = EgressChoice(mode="proxy", proxy=proxy())
    result = check(choice, fetch=fake)

    assert result.exit.ip == "198.51.100.9"
    assert result.direct is not None and result.direct.ip == "203.0.113.7"
    assert result.checkpoint()["endpoint"] == "http://10.0.0.1:8080"


def test_a_proxy_that_reports_the_direct_ip_is_refused() -> None:
    def fake(url: str, via: Proxy | None) -> Observation:
        return obs("203.0.113.7", "NG")

    with pytest.raises(EgressHealthError) as exc:
        check(EgressChoice(mode="proxy", proxy=proxy()), fetch=fake)

    assert exc.value.code == E_EGRESS_DOWN
    assert "same exit IP" in str(exc.value)


def test_a_dead_proxy_is_refused_before_a_page_is_opened() -> None:
    def fake(url: str, via: Proxy | None) -> Observation:
        if via is None:
            return obs("203.0.113.7", "NG")
        raise EgressHealthError("http://10.0.0.1:8080 did not answer the probe", code=E_EGRESS_DOWN)

    with pytest.raises(EgressHealthError) as exc:
        check(EgressChoice(mode="proxy", proxy=proxy()), fetch=fake)

    assert exc.value.code == E_EGRESS_DOWN


def test_a_closed_port_is_refused_by_the_real_probe() -> None:
    """No external network: the connection to a closed local port fails immediately."""
    dead = Proxy(scheme="http", host="127.0.0.1", port=1)

    with pytest.raises(EgressHealthError) as exc:
        fetch(DEFAULT_PROBE_URL, dead)

    assert exc.value.code == E_EGRESS_DOWN
    assert "127.0.0.1:1" in str(exc.value)


# ---------------------------------------------------------------- VPN detection


def test_vpn_without_a_tunnel_is_refused_and_names_what_it_expected() -> None:
    with pytest.raises(EgressHealthError) as exc:
        check(
            EgressChoice(mode="vpn"),
            fetch=lambda url, via: obs("203.0.113.7"),
            tunnel=lambda: None,
        )

    assert exc.value.code == E_NETWORK_NO_TUNNEL
    assert "wireguard" in str(exc.value)


def test_vpn_with_a_tunnel_is_proven_and_named() -> None:
    result = check(
        EgressChoice(mode="vpn"),
        fetch=lambda url, via: obs("198.51.100.4", "NL"),
        tunnel=lambda: "wg0",
    )

    assert result.tunnel == "wg0"
    assert result.checkpoint()["endpoint"] == "vpn"


def test_tunnel_detection_matches_interface_names() -> None:
    assert detect_tunnel(lambda: ["Ethernet", "WireGuard Tunnel"]) == "WireGuard Tunnel"
    assert detect_tunnel(lambda: ["Ethernet", "Wi-Fi"]) is None


def test_tunnel_detection_accepts_a_custom_hint_list() -> None:
    assert detect_tunnel(lambda: ["utun4"], hints=("utun",)) == "utun4"


# ---------------------------------------------------------------- fixed at run start


def test_a_run_refuses_a_different_route_mid_run() -> None:
    choice = EgressChoice(mode="direct")
    run = RunEgress(choice, check(choice, fetch=lambda url, via: obs("203.0.113.7")))

    run.assert_unchanged(choice)  # same route is fine

    with pytest.raises(EgressHealthError) as exc:
        run.assert_unchanged(EgressChoice(mode="vpn"))

    assert exc.value.code == E_EGRESS_FIXED


def test_a_run_refuses_a_proxy_swap_mid_run() -> None:
    first = EgressChoice(mode="proxy", proxy=Proxy("http", "10.0.0.1", 8080))
    run = RunEgress(
        first,
        check(first, fetch=lambda url, via: obs("198.51.100.9") if via else obs("203.0.113.7")),
    )

    other = EgressChoice(mode="proxy", proxy=Proxy("http", "10.0.0.2", 8080))

    with pytest.raises(EgressHealthError) as exc:
        run.assert_unchanged(other)

    assert exc.value.code == E_EGRESS_FIXED


# ---------------------------------------------------------------- credentials


def test_no_password_reaches_a_checkpoint_or_a_repr() -> None:
    choice = EgressChoice(mode="proxy", proxy=proxy())
    result = check(
        choice,
        fetch=lambda url, via: obs("198.51.100.9") if via else obs("203.0.113.7"),
    )

    blob = "".join(
        [
            json.dumps(result.checkpoint()),
            json.dumps(result.to_dict()),
            repr(choice),
            str(choice),
            repr(result),
            str(result),
        ]
    )

    assert PASSWORD not in blob
    checkpoint = result.checkpoint()
    assert "username" not in checkpoint
    assert "password" not in checkpoint


def test_playwright_gets_a_context_level_proxy_with_split_fields() -> None:
    choice = EgressChoice(mode="proxy", proxy=proxy())

    payload = choice.playwright_proxy()

    assert payload == {
        "server": "http://10.0.0.1:8080",
        "username": "user",
        "password": PASSWORD,
    }
    assert EgressChoice(mode="direct").playwright_proxy() is None


# ---------------------------------------------------------------- config


def test_config_reads_direct_proxy_and_vpn() -> None:
    assert EgressChoice.from_config({"egress": {"mode": "direct"}}).mode == "direct"
    assert EgressChoice.from_config({"egress": {"mode": "vpn"}}).mode == "vpn"

    choice = EgressChoice.from_config(
        {
            "egress": {
                "mode": "proxy",
                "proxy": {
                    "scheme": "socks5",
                    "host": "10.0.0.1",
                    "port": 1080,
                    "username": "user",
                    "password_ref": "consent-signup/egress",
                },
            }
        },
        password=PASSWORD,
    )

    assert choice.proxy is not None
    assert choice.proxy.password == PASSWORD
    assert choice.label == "socks5://10.0.0.1:1080"


def test_a_config_url_with_a_password_is_refused() -> None:
    with pytest.raises(EgressHealthError) as exc:
        EgressChoice.from_config(
            {"egress": {"mode": "proxy", "proxy": "http://user:secret@10.0.0.1:8080"}}
        )

    assert exc.value.code == E_EGRESS_CONFIG
    assert "password is refused" in str(exc.value)


def test_a_password_ref_without_a_secret_is_refused() -> None:
    with pytest.raises(EgressHealthError) as exc:
        EgressChoice.from_config(
            {
                "egress": {
                    "mode": "proxy",
                    "proxy": {
                        "scheme": "http",
                        "host": "10.0.0.1",
                        "port": 8080,
                        "password_ref": "consent-signup/egress",
                    },
                }
            }
        )

    assert exc.value.code == E_EGRESS_CONFIG
    assert "password_ref" in str(exc.value)


def test_a_bad_mode_is_refused() -> None:
    with pytest.raises(EgressHealthError) as exc:
        EgressChoice.from_config({"egress": {"mode": "tor"}})

    assert exc.value.code == E_EGRESS_CONFIG


def test_proxy_mode_without_a_proxy_is_refused() -> None:
    with pytest.raises(EgressHealthError):
        EgressChoice(mode="proxy")


def test_direct_mode_with_a_proxy_is_refused() -> None:
    with pytest.raises(EgressHealthError):
        EgressChoice(mode="direct", proxy=proxy())


# ---------------------------------------------------------------- no shelling out


def test_the_module_never_shells_out() -> None:
    source = Path(egress_health.__file__).read_text(encoding="utf-8")

    for token in ("subprocess", "os.system", "os.popen", "netsh", "ipconfig", "sc.exe"):
        assert token not in source, token


# ---------------------------------------------------------------- the CLI


def write_config(tmp_path: Path, payload: object) -> Path:
    path = tmp_path / "config.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_cli_egress_check_prints_the_observed_route(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from consent_signup import cli

    monkeypatch.setattr(
        egress_health,
        "check",
        lambda choice: _health(choice),
    )
    config = write_config(tmp_path, {"egress": {"mode": "direct"}})

    assert cli.main(["--egress-check", str(config)]) == 0

    out = capsys.readouterr().out
    assert "mode       direct" in out
    assert "exit_ip    203.0.113.7" in out


def test_cli_egress_check_reads_the_password_from_the_keyring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from consent_signup import cli

    seen: dict[str, str] = {}

    def fake_check(choice: EgressChoice) -> HealthResult:
        seen["password"] = choice.proxy.password if choice.proxy is not None else ""
        return _health(choice)

    class Store:
        def get_secret(self, ref: str) -> str:
            seen["ref"] = ref
            return PASSWORD

    monkeypatch.setattr(egress_health, "check", fake_check)
    monkeypatch.setattr(egress_health, "KeyringStore", Store)
    config = write_config(
        tmp_path,
        {
            "egress": {
                "mode": "proxy",
                "proxy": {
                    "scheme": "http",
                    "host": "10.0.0.1",
                    "port": 8080,
                    "username": "user",
                    "password_ref": "consent-signup/egress",
                },
            }
        },
    )

    assert cli.main(["--egress-check", str(config), "--json"]) == 0
    assert seen["ref"] == "consent-signup/egress"
    assert seen["password"] == PASSWORD


def test_cli_egress_check_refuses_a_config_that_carries_a_password(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from consent_signup import cli

    config = write_config(
        tmp_path, {"egress": {"mode": "proxy", "proxy": "http://user:secret@10.0.0.1:8080"}}
    )

    assert cli.main(["--egress-check", str(config)]) == 2
    assert "E-EGRESS-CONFIG" in capsys.readouterr().err


def test_cli_egress_check_reports_a_missing_file_as_usage(tmp_path: Path, capsys) -> None:
    from consent_signup import cli

    assert cli.main(["--egress-check", str(tmp_path / "nope.json")]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_cli_egress_check_exits_three_when_the_route_is_down(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from consent_signup import cli

    def dead(choice: EgressChoice) -> HealthResult:
        raise EgressHealthError("http://10.0.0.1:8080 did not answer", code=E_EGRESS_DOWN)

    monkeypatch.setattr(egress_health, "check", dead)
    config = write_config(tmp_path, {"egress": {"mode": "direct"}})

    assert cli.main(["--egress-check", str(config)]) == 3
    assert "E-EGRESS-DOWN" in capsys.readouterr().err


def _health(choice: EgressChoice) -> HealthResult:
    direct = obs("203.0.113.7", "NG")
    return HealthResult(
        choice=choice,
        exit=obs("198.51.100.9", "DE") if choice.mode == "proxy" else direct,
        direct=direct if choice.mode == "proxy" else None,
    )
