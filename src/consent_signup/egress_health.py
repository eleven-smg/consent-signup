"""Egress health: prove the chosen route before the first step (#25).

The audited tools either trust a proxy list or pass `--proxy-server` and hope. This module does
the opposite: one route, chosen by the operator, checked once before anything is typed, and fixed
for the rest of the run.

Three rules, in order:

* **A route that cannot be proven is refused.** A dead proxy, a timeout, or a proxy that reports
  the same exit IP as the direct route is `E-EGRESS-DOWN`. There is no silent fallback.
* **VPN mode only detects a tunnel.** It looks at local interface names; it never starts, stops or
  reconfigures a service, and never shells out. No tunnel is `E-NETWORK-NO-TUNNEL`.
* **The route is fixed at run start.** :class:`RunEgress` refuses a different choice later with
  `E-EGRESS-FIXED`; a run cannot hop to another exit halfway through.

Credentials live on :class:`~consent_signup.egress.Proxy`, whose ``repr`` hides the password. The
checkpoint stores the mode and the credential-free endpoint label, nothing else.
"""

from __future__ import annotations

import json
import socket
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from .egress import Proxy, parse_proxy
from .passwords import KeyringStore, PasswordError

E_EGRESS_DOWN = "E-EGRESS-DOWN"
E_EGRESS_CONFIG = "E-EGRESS-CONFIG"
E_EGRESS_FIXED = "E-EGRESS-FIXED"
E_NETWORK_NO_TUNNEL = "E-NETWORK-NO-TUNNEL"

MODES = ("direct", "proxy", "vpn")
EgressMode = Literal["direct", "proxy", "vpn"]

#: A neutral endpoint that reports the caller's exit IP and country. Configurable, never guessed.
#: ``api.country.is`` needs no key and answers ``{"ip": ..., "country": ...}``.
DEFAULT_PROBE_URL = "https://api.country.is/"

#: How long one probe may take. A route that cannot answer in this long is down.
PROBE_TIMEOUT = 10.0

#: Interface-name fragments that mean "a tunnel is up". Matched case-insensitively.
TUNNEL_HINTS: tuple[str, ...] = ("wireguard", "wg", "tun", "tap", "vpn", "tailscale")


class EgressHealthError(RuntimeError):
    """A route cannot be proven, is missing, or changed mid-run. ``code`` is stable."""

    code = E_EGRESS_CONFIG

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code or type(self).code

    def __str__(self) -> str:
        return f"{self.code}: {super().__str__()}"


@dataclass(frozen=True)
class Observation:
    """What the probe saw: the exit IP and, when the endpoint reports it, a country code."""

    ip: str
    country: str = ""

    def __post_init__(self) -> None:
        if not self.ip.strip():
            raise ValueError("an observation needs an exit IP")

    def to_dict(self) -> dict[str, str]:
        return {"ip": self.ip, "country": self.country}


def _proxy_url(proxy: Proxy) -> str:
    """The URL a request needs, credentials included. Never printed or stored."""
    if not proxy.has_credentials:
        return f"{proxy.scheme}://{proxy.host}:{proxy.port}"
    user = quote(proxy.username, safe="")
    secret = quote(proxy.password, safe="")
    return f"{proxy.scheme}://{user}:{secret}@{proxy.host}:{proxy.port}"


@dataclass(frozen=True)
class EgressChoice:
    """One route: direct, one proxy, or an existing tunnel."""

    mode: EgressMode
    proxy: Proxy | None = None
    probe_url: str = DEFAULT_PROBE_URL

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise EgressHealthError(
                f"egress.mode must be one of {', '.join(MODES)}", code=E_EGRESS_CONFIG
            )
        if self.mode == "proxy" and self.proxy is None:
            raise EgressHealthError("proxy mode needs a proxy", code=E_EGRESS_CONFIG)
        if self.mode != "proxy" and self.proxy is not None:
            raise EgressHealthError(f"{self.mode} mode does not take a proxy", code=E_EGRESS_CONFIG)
        if not self.probe_url.strip():
            raise EgressHealthError("the probe URL is empty", code=E_EGRESS_CONFIG)

    @property
    def label(self) -> str:
        """Safe to print, save or log: never a credential, never a query string."""
        if self.mode == "proxy" and self.proxy is not None:
            return self.proxy.label
        return self.mode

    @property
    def fingerprint(self) -> tuple[str, str]:
        """What "the same route" means. Password changes do not count as a new route."""
        return (self.mode, self.proxy.label if self.proxy is not None else "")

    def playwright_proxy(self) -> dict[str, str] | None:
        """The context-level proxy Playwright expects, or ``None`` for direct/VPN."""
        if self.mode != "proxy" or self.proxy is None:
            return None
        payload = {"server": f"{self.proxy.scheme}://{self.proxy.host}:{self.proxy.port}"}
        if self.proxy.username:
            payload["username"] = self.proxy.username
        if self.proxy.password:
            payload["password"] = self.proxy.password
        return payload

    @classmethod
    def from_config(cls, payload: Any, *, password: str = "") -> EgressChoice:
        """Read ``{"egress": {...}}``. The password is passed in from the vault, never read here."""
        if not isinstance(payload, dict):
            raise EgressHealthError("the config must be an object", code=E_EGRESS_CONFIG)
        block = payload.get("egress", payload)
        if not isinstance(block, dict):
            raise EgressHealthError("egress must be an object", code=E_EGRESS_CONFIG)

        mode = block.get("mode", "direct")
        if mode not in MODES:
            raise EgressHealthError(
                f"egress.mode must be one of {', '.join(MODES)}", code=E_EGRESS_CONFIG
            )
        probe = str(block.get("probe_url", DEFAULT_PROBE_URL))

        if mode != "proxy":
            return cls(mode=mode, probe_url=probe)

        raw = block.get("proxy")
        if isinstance(raw, str):
            proxy = parse_proxy(raw)
            if proxy.has_credentials:
                raise EgressHealthError(
                    "a proxy URL with a password is refused; put scheme, host, port and username "
                    "in the config, keep the password in the vault, and pass it in with "
                    "password_ref",
                    code=E_EGRESS_CONFIG,
                )
        elif isinstance(raw, dict):
            try:
                proxy = Proxy(
                    scheme=str(raw["scheme"]).lower(),
                    host=str(raw["host"]),
                    port=int(raw["port"]),
                    username=str(raw.get("username", "")),
                    password=password,
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise EgressHealthError(
                    "egress.proxy needs scheme, host and port", code=E_EGRESS_CONFIG
                ) from exc
        else:
            raise EgressHealthError(
                "egress.proxy must be a URL string or an object", code=E_EGRESS_CONFIG
            )

        if isinstance(raw, dict) and raw.get("password_ref") and not password:
            raise EgressHealthError(
                f"egress.proxy.password_ref is set ({raw['password_ref']!r}) but no secret was "
                "supplied; resolve it from the vault before checking the route",
                code=E_EGRESS_CONFIG,
            )
        return cls(mode="proxy", proxy=proxy, probe_url=probe)


@dataclass(frozen=True)
class HealthResult:
    """What the check observed, in a form the checkpoint can store."""

    choice: EgressChoice
    exit: Observation
    direct: Observation | None = None
    tunnel: str = ""

    @property
    def label(self) -> str:
        return self.choice.label

    def checkpoint(self) -> dict[str, Any]:
        """The only shape written to a checkpoint: mode, endpoint label, exit IP and country."""
        return {
            "mode": self.choice.mode,
            "endpoint": self.choice.label,
            "exit_ip": self.exit.ip,
            "exit_country": self.exit.country,
        }

    def to_dict(self) -> dict[str, Any]:
        payload = self.checkpoint()
        payload["direct_ip"] = self.direct.ip if self.direct is not None else ""
        payload["tunnel"] = self.tunnel
        return payload


#: ``(url, proxy) -> Observation``. The proxy is ``None`` for the direct route.
Fetcher = Callable[[str, "Proxy | None"], Observation]


def fetch(url: str, proxy: Proxy | None = None) -> Observation:
    """One probe over the chosen route. Never mentions credentials in an error."""
    import urllib.error
    import urllib.request

    handlers: list[Any] = []
    if proxy is not None:
        handlers.append(
            urllib.request.ProxyHandler({"http": _proxy_url(proxy), "https": _proxy_url(proxy)})
        )
    else:
        handlers.append(urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    try:
        with opener.open(url, timeout=PROBE_TIMEOUT) as response:
            body = response.read(4096)
    except Exception as exc:  # noqa: BLE001 - every transport failure is one refusal
        where = proxy.label if proxy is not None else "the direct route"
        detail = (
            f"HTTP {exc.code}" if isinstance(exc, urllib.error.HTTPError) else type(exc).__name__
        )
        raise EgressHealthError(
            f"{where} did not answer the probe: {detail}",
            code=E_EGRESS_DOWN,
        ) from exc
    try:
        payload = json.loads(body)
        ip = str(payload["ip"])
        country = str(payload.get("country", ""))
    except (ValueError, KeyError, TypeError) as exc:
        raise EgressHealthError(
            "the probe answered, but not with an IP; check the probe URL",
            code=E_EGRESS_DOWN,
        ) from exc
    return Observation(ip=ip, country=country)


def detect_tunnel(
    interfaces: Callable[[], Iterable[str]] | None = None,
    *,
    hints: tuple[str, ...] = TUNNEL_HINTS,
) -> str | None:
    """Return the first local interface name that looks like a tunnel, or ``None``.

    This is an interface check, not a service call: no process is started or stopped.
    """
    names = (
        list(interfaces())
        if interfaces is not None
        else [name for _, name in socket.if_nameindex()]
    )
    for name in names:
        lowered = name.lower()
        if any(hint in lowered for hint in hints):
            return name
    return None


def check(
    choice: EgressChoice,
    *,
    fetch: Fetcher = fetch,
    tunnel: Callable[[], str | None] = detect_tunnel,
) -> HealthResult:
    """Prove the route. Refuse before a page is opened if it cannot be proven."""
    if choice.mode == "direct":
        return HealthResult(choice=choice, exit=fetch(choice.probe_url, None))

    if choice.mode == "vpn":
        name = tunnel()
        if not name:
            raise EgressHealthError(
                "no tunnel interface is up; expected one matching "
                f"{', '.join(TUNNEL_HINTS)}. Start your VPN, then check again",
                code=E_NETWORK_NO_TUNNEL,
            )
        return HealthResult(choice=choice, exit=fetch(choice.probe_url, None), tunnel=name)

    direct = fetch(choice.probe_url, None)
    observed = fetch(choice.probe_url, choice.proxy)
    if observed.ip == direct.ip:
        raise EgressHealthError(
            f"the proxy {choice.label} reports the same exit IP as the direct route "
            f"({observed.ip}); it is silently falling back, so the run is refused",
            code=E_EGRESS_DOWN,
        )
    return HealthResult(choice=choice, exit=observed, direct=direct)


def read_config(path: str | Path, *, store: Any | None = None) -> HealthResult:
    """Read ``{"egress": {...}}``, resolve the password and prove the route.

    Raises :class:`ValueError` for a file that cannot be read or is not JSON, and
    :class:`EgressHealthError` for every refusal. The password named by ``password_ref``
    is read from the OS keyring; it is never read from the file.
    """
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read {path}: {type(exc).__name__}") from exc

    ref = ""
    block = payload.get("egress") if isinstance(payload, dict) else None
    proxy = block.get("proxy") if isinstance(block, dict) else None
    if isinstance(proxy, dict):
        ref = str(proxy.get("password_ref", ""))

    password = ""
    if ref:
        try:
            password = (store or KeyringStore()).get_secret(ref)
        except (PasswordError, ValueError) as exc:
            code = getattr(exc, "code", None) or "E-VAULT-NO-PASSWORD"
            raise EgressHealthError(f"{exc}", code=code) from exc

    choice = EgressChoice.from_config(payload, password=password)
    return check(choice)


@dataclass(frozen=True)
class RunEgress:
    """The route chosen for one run, fixed for its whole life."""

    choice: EgressChoice
    health: HealthResult

    def __post_init__(self) -> None:
        if self.choice.fingerprint != self.health.choice.fingerprint:
            raise EgressHealthError(
                "the health result belongs to a different route", code=E_EGRESS_CONFIG
            )

    @property
    def label(self) -> str:
        return self.choice.label

    def assert_unchanged(self, other: EgressChoice) -> None:
        """A run may not change its egress. Refuse rather than hop."""
        if other.fingerprint != self.choice.fingerprint:
            raise EgressHealthError(
                f"this run leaves through {self.choice.label}; switching to {other.label} "
                "mid-run is refused",
                code=E_EGRESS_FIXED,
            )

    def checkpoint(self) -> dict[str, Any]:
        return self.health.checkpoint()


__all__ = [
    "DEFAULT_PROBE_URL",
    "E_EGRESS_CONFIG",
    "E_EGRESS_DOWN",
    "E_EGRESS_FIXED",
    "E_NETWORK_NO_TUNNEL",
    "MODES",
    "PROBE_TIMEOUT",
    "TUNNEL_HINTS",
    "EgressChoice",
    "EgressHealthError",
    "Fetcher",
    "HealthResult",
    "Observation",
    "RunEgress",
    "check",
    "read_config",
    "detect_tunnel",
    "fetch",
]
