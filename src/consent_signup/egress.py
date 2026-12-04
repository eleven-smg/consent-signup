"""Proxy pool allocation (#32).

The operator supplies a pool and a queue. This module decides which account leaves through which
proxy, and only that: it does not launch a browser, rotate per request, or check a proxy over the
network.

Rules, in order:

* ``direct`` never reads the proxy file, even if one is configured.
* With ``M`` accounts and ``N`` live proxies, ``share = ceil(M / N)`` and
  ``proxy_index(i) = min(i // share, N - 1)``. Ten accounts over ten proxies is one each; twenty
  over ten is two each; twenty over one is all through it; two over three leaves one idle.
* The assignment is saved in ``data/egress.state.json`` and reloaded unchanged, so a restart does
  not reshuffle. Pinning is the safety property.
* A dead proxy is removed **before** allocation and reported once. A proxy that dies mid-account
  raises :class:`EgressLost` and pauses the run; it is never swapped for another one.
* Credentials never appear in a label, a report or the state file.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

EGRESS_MODES = ("direct", "proxy")
EgressMode = Literal["direct", "proxy"]

E_EGRESS_INVALID = "E-EGRESS-INVALID"
E_EGRESS_EMPTY_POOL = "E-EGRESS-EMPTY-POOL"
E_EGRESS_LOST = "E-EGRESS-LOST"
E_EGRESS_MISMATCH = "E-EGRESS-MISMATCH"
E_EGRESS_STATE = "E-EGRESS-STATE"

DEFAULT_PROXIES_FILE = "data/proxies.txt"
DEFAULT_STATE_FILE = "data/egress.state.json"


class EgressError(RuntimeError):
    """An egress plan cannot be built or trusted."""

    code = E_EGRESS_INVALID

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code or type(self).code


class EgressLost(EgressError):
    """The proxy pinned to this account is no longer live. Pause; never hop."""

    code = E_EGRESS_LOST


@dataclass(frozen=True)
class Proxy:
    """One proxy endpoint. ``password`` is present in memory only."""

    scheme: str
    host: str
    port: int
    username: str = ""
    password: str = field(default="", repr=False)

    @property
    def label(self) -> str:
        """Safe to print and to save: no credentials, no query string."""
        return f"{self.scheme}://{self.host}:{self.port}"

    @property
    def has_credentials(self) -> bool:
        return bool(self.username or self.password)


def parse_proxy(text: str, *, line: int | None = None) -> Proxy:
    """Parse ``scheme://user:pass@host:port``. Missing scheme or port is refused."""
    where = f"line {line}" if line is not None else "proxy"
    value = text.strip()
    if not value:
        raise EgressError(f"{where}: empty proxy", code=E_EGRESS_INVALID)

    parts = urlsplit(value)
    if not parts.scheme:
        raise EgressError(
            f"{where}: a scheme is required (http, https, socks5)", code=E_EGRESS_INVALID
        )
    if not parts.hostname:
        raise EgressError(f"{where}: no host", code=E_EGRESS_INVALID)
    try:
        port = parts.port
    except ValueError as exc:
        raise EgressError(f"{where}: bad port", code=E_EGRESS_INVALID) from exc
    if port is None:
        raise EgressError(f"{where}: a port is required", code=E_EGRESS_INVALID)

    return Proxy(
        scheme=parts.scheme.lower(),
        host=parts.hostname,
        port=port,
        username=parts.username or "",
        password=parts.password or "",
    )


def load_proxies(path: str | Path, *, limit: int | None = None) -> list[Proxy]:
    """Read a proxy file. ``#`` comments and blank lines are ignored."""
    source = Path(path)
    if not source.exists():
        raise EgressError(f"no proxy file at {source}", code=E_EGRESS_EMPTY_POOL)

    proxies: list[Proxy] = []
    for number, raw in enumerate(source.read_text(encoding="utf-8-sig").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        proxies.append(parse_proxy(line, line=number))
        if limit is not None and len(proxies) >= limit:
            break
    if not proxies:
        raise EgressError(f"{source} contains no proxies", code=E_EGRESS_EMPTY_POOL)
    return proxies


def _dedupe(proxies: Iterable[Proxy]) -> list[Proxy]:
    seen: set[str] = set()
    unique: list[Proxy] = []
    for proxy in proxies:
        if proxy.label not in seen:
            seen.add(proxy.label)
            unique.append(proxy)
    return unique


@dataclass(frozen=True)
class EgressConfig:
    """The saved switch. ``direct`` never opens the proxy file."""

    mode: EgressMode = "direct"
    proxies_file: str = DEFAULT_PROXIES_FILE

    def __post_init__(self) -> None:
        if self.mode not in EGRESS_MODES:
            raise EgressError(
                f"egress.mode must be one of {', '.join(EGRESS_MODES)}", code=E_EGRESS_INVALID
            )


@dataclass
class Allocation:
    """A pinned account -> proxy label map."""

    assignments: dict[str, str] = field(default_factory=dict)
    share: int = 0
    proxy_count: int = 0
    dropped: int = 0
    mode: EgressMode = "proxy"

    def proxy_for(self, account_id: str) -> str:
        try:
            return self.assignments[account_id]
        except KeyError as exc:
            raise EgressError(
                f"account {account_id!r} has no proxy in this allocation", code=E_EGRESS_MISMATCH
            ) from exc

    def assert_sticky(self, account_id: str, live_labels: Iterable[str]) -> str:
        """Return the pinned label, or raise :class:`EgressLost`. Never rotates."""
        label = self.proxy_for(account_id)
        if label not in set(live_labels):
            raise EgressLost(
                f"the proxy pinned to {account_id!r} ({label}) is no longer live; "
                "the run paused instead of switching proxies",
            )
        return label

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "share": self.share,
            "proxy_count": self.proxy_count,
            "dropped": self.dropped,
            "assignments": dict(sorted(self.assignments.items())),
        }

    def save(self, path: str | Path = DEFAULT_STATE_FILE) -> Path:
        """Write the mapping atomically, so a crash cannot leave a half-written plan."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(
            json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        temporary.replace(target)
        return target

    @classmethod
    def load(cls, path: str | Path = DEFAULT_STATE_FILE) -> Allocation:
        source = Path(path)
        if not source.exists():
            raise EgressError(f"no egress state at {source}", code=E_EGRESS_STATE)
        try:
            data = json.loads(source.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise EgressError(
                f"egress state is not valid JSON: {exc}", code=E_EGRESS_STATE
            ) from exc
        if not isinstance(data, dict) or not isinstance(data.get("assignments"), dict):
            raise EgressError("egress state has no assignments object", code=E_EGRESS_STATE)
        assignments = {str(key): str(value) for key, value in data["assignments"].items()}
        return cls(
            assignments=assignments,
            share=int(data.get("share", 0)),
            proxy_count=int(data.get("proxy_count", 0)),
            dropped=int(data.get("dropped", 0)),
            mode="proxy" if data.get("mode") == "proxy" else "direct",
        )


def share_for(account_count: int, proxy_count: int) -> int:
    """``ceil(accounts / proxies)``; the ceil is what keeps 11 over 10 at two for one proxy."""
    if account_count < 0:
        raise EgressError("account count cannot be negative", code=E_EGRESS_INVALID)
    if proxy_count < 1:
        raise EgressError("at least one live proxy is required", code=E_EGRESS_EMPTY_POOL)
    return max(1, math.ceil(account_count / proxy_count))


def allocate(
    account_ids: Iterable[str],
    proxies: Iterable[Proxy],
    *,
    dropped: int = 0,
) -> Allocation:
    """Pin each account to one proxy using the documented formula.

    ``share = ceil(accounts / proxies)``. The ``accounts % proxies`` remainder goes to the first
    proxies, so 11 accounts over 10 proxies gives one proxy two accounts and the other nine one
    each — not two accounts to five proxies and nothing to the rest.
    """
    accounts = list(account_ids)
    live = _dedupe(proxies)
    if not live:
        raise EgressError("no live proxies to allocate", code=E_EGRESS_EMPTY_POOL)

    share = share_for(len(accounts), len(live))
    base, extra = divmod(len(accounts), len(live))

    assignments: dict[str, str] = {}
    cursor = 0
    for index, proxy in enumerate(live):
        size = base + (1 if index < extra else 0)
        for account_id in accounts[cursor : cursor + size]:
            assignments[str(account_id)] = proxy.label
        cursor += size

    return Allocation(
        assignments=assignments,
        share=share,
        proxy_count=len(live),
        dropped=dropped,
        mode="proxy",
    )


def plan(
    mode: EgressMode,
    account_ids: Iterable[str],
    *,
    proxies_file: str | Path = DEFAULT_PROXIES_FILE,
    health: Callable[[Proxy], bool] | None = None,
    state_path: str | Path = DEFAULT_STATE_FILE,
    resume: bool = True,
) -> Allocation:
    """Build (or reload) a plan for the configured mode.

    ``health`` is the injectable check from #25. Dead proxies are removed before allocation and
    counted once. In ``direct`` mode the proxy file is never opened and the mapping is empty.

    With ``resume`` (the default), a saved plan that covers exactly this queue is reused, so a
    restart cannot reshuffle. Pass ``resume=False`` to force a fresh plan.
    """
    accounts = [str(account_id) for account_id in account_ids]
    if mode == "direct":
        return Allocation(assignments={}, share=0, proxy_count=0, dropped=0, mode="direct")
    if mode != "proxy":
        raise EgressError(f"unknown egress mode: {mode!r}", code=E_EGRESS_INVALID)

    state = Path(state_path)
    if resume and state.exists():
        existing = Allocation.load(state)
        if existing.mode == mode and set(existing.assignments) == set(accounts):
            return existing

    loaded = load_proxies(proxies_file)
    live = [proxy for proxy in loaded if health is None or health(proxy)]
    dropped = len(loaded) - len(live)

    allocation = allocate(accounts, live, dropped=dropped)
    allocation.save(state)
    return allocation
