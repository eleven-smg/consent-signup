"""Parallel workers: a switch, a number, and two measured bounds.

The audited tools spawn threads freely, which is how a laptop ends up with twelve browsers and one
shared cookie jar. This module makes parallelism a decision the operator takes, with the arithmetic
shown before anything starts.

There is **no fixed worker cap**. The two real bounds are:

* **egress** - one worker per pinned proxy (#32). Ten live proxies allow ten workers; four is not a
  policy limit.
* **memory** - browsers cost RAM, and swapping is worse than waiting. The estimate is deliberately
  conservative and the reserve is a quarter of what is free, so the guard fires before the machine
  starts paging, not after.

Both are measured, and a refusal names the numbers: the count asked for, the count that fits, and
why. `allow_risk=True` removes the reserve but never the hard limit - it still refuses when the
estimate exceeds the memory that is actually free.

The switch is off by default. Parallelism multiplies a bug: a mistake in a sequential run costs one
account, and the same mistake across ten costs ten.
"""

from __future__ import annotations

import ctypes
import os
import sys
from dataclasses import dataclass
from typing import Any

from .failures import lookup

#: Concurrency is off unless the operator asks for it.
DEFAULT_ENABLED = False

#: One worker, the sequential run, is the default count.
DEFAULT_WORKERS = 1

#: A headed browser with a fresh profile, its checkpoint and its share of the runtime. Deliberately
#: generous: the guard is meant to catch swapping, and an optimistic number would not.
WORKER_ESTIMATE_MB = 1200

#: Kept free for the operating system and everything else the operator is doing.
RESERVE = 0.25

E_CONCURRENCY_PROXIES = "E-CONCURRENCY-PROXIES"
E_CONCURRENCY_MEMORY = "E-CONCURRENCY-MEMORY"

_MB = 1024 * 1024


class ConcurrencyError(RuntimeError):
    """A worker count the machine or the proxy pool cannot support.

    ``code`` is the taxonomy code.
    """

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = lookup(code).code


@dataclass(frozen=True)
class Concurrency:
    """The saved setting: is parallelism on, and how many workers at most."""

    enabled: bool = DEFAULT_ENABLED
    workers: int = DEFAULT_WORKERS

    def __post_init__(self) -> None:
        if self.workers < 1:
            raise ValueError("workers must be at least one")
        if not self.enabled and self.workers != 1:
            raise ValueError(
                f"concurrency is off, so workers must be 1, not {self.workers}; "
                "turn it on or leave the count alone"
            )

    def to_dict(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "workers": self.workers}


@dataclass(frozen=True)
class WorkerPlan:
    """What the run would actually do, with the arithmetic that decided it."""

    enabled: bool
    workers: int
    proxies: int
    estimate_mb: int
    available_mb: int
    reserve_mb: int

    @property
    def needed_mb(self) -> int:
        return self.workers * self.estimate_mb

    @property
    def budget_mb(self) -> int:
        return max(0, self.available_mb - self.reserve_mb)

    def fits(self) -> bool:
        return not self.enabled or self.needed_mb <= self.budget_mb

    def largest_safe(self) -> int:
        """How many workers this machine can take, given the reserve that applies."""
        if not self.enabled:
            return 1
        return max(0, int(self.budget_mb // self.estimate_mb))

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "workers": self.workers,
            "proxies": self.proxies,
            "estimate_mb": self.estimate_mb,
            "available_mb": self.available_mb,
            "reserve_mb": self.reserve_mb,
            "needed_mb": self.needed_mb,
            "budget_mb": self.budget_mb,
            "largest_safe": self.largest_safe(),
        }

    def render(self) -> str:
        if not self.enabled:
            return f"concurrency  off, one worker\nproxies      {self.proxies} live"
        if self.reserve_mb == 0:
            memory = (
                f"{self.workers} x {self.estimate_mb} MB = {self.needed_mb} MB; "
                f"{self.available_mb} MB available, no reserve (risk accepted)"
            )
        else:
            memory = (
                f"{self.workers} x {self.estimate_mb} MB = {self.needed_mb} MB; "
                f"{self.available_mb} MB available, {self.reserve_mb} MB reserved"
            )
        return "\n".join(
            (
                f"concurrency  on, {self.workers} worker(s)",
                f"proxies      {self.proxies} live",
                f"memory       {memory}",
                f"fits         yes, up to {self.largest_safe()} worker(s) on this machine",
            )
        )


def plan(
    config: Concurrency,
    *,
    proxies: int,
    available_mb: int | None = None,
    allow_risk: bool = False,
) -> WorkerPlan:
    """Combine the setting, the live proxies and the free memory into a plan or a typed refusal."""
    if proxies < 0:
        raise ValueError("proxies cannot be negative")

    if not config.enabled:
        return WorkerPlan(
            enabled=False,
            workers=1,
            proxies=proxies,
            estimate_mb=WORKER_ESTIMATE_MB,
            available_mb=available_mb or 0,
            reserve_mb=0,
        )

    if config.workers > proxies:
        raise ConcurrencyError(
            f"{config.workers} workers were asked for but only {proxies} proxies are live; "
            "one worker per pinned proxy is the bound",
            code=E_CONCURRENCY_PROXIES,
        )

    if available_mb is None:
        available_mb = available_memory_mb()
    reserve = 0 if allow_risk else int(available_mb * RESERVE)

    result = WorkerPlan(
        enabled=True,
        workers=config.workers,
        proxies=proxies,
        estimate_mb=WORKER_ESTIMATE_MB,
        available_mb=available_mb,
        reserve_mb=reserve,
    )
    if not result.fits():
        raise ConcurrencyError(
            f"{config.workers} workers need about {result.needed_mb} MB and this machine has "
            f"{available_mb} MB free with {reserve} MB kept in reserve; "
            f"{result.largest_safe()} worker(s) fit",
            code=E_CONCURRENCY_MEMORY,
        )
    return result


def available_memory_mb() -> int:
    """Free physical memory in MB, measured, not guessed."""
    try:
        if sys.platform == "win32":
            return _windows_available_mb()
        return _posix_available_mb()
    except (OSError, ValueError, AttributeError) as exc:
        raise ConcurrencyError(
            "this machine's free memory could not be measured; run one worker at a time",
            code=E_CONCURRENCY_MEMORY,
        ) from exc


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def _windows_available_mb() -> int:
    status = _MemoryStatusEx()
    status.dwLength = ctypes.sizeof(_MemoryStatusEx)
    any_ctypes: Any = ctypes
    kernel32 = any_ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError("GlobalMemoryStatusEx failed")
    return int(status.ullAvailPhys // _MB)


def _posix_available_mb() -> int:
    any_os: Any = os
    sysconf = any_os.sysconf
    pages = sysconf("SC_AVPHYS_PAGES")
    size = sysconf("SC_PAGE_SIZE")
    if pages < 0 or size < 0:
        raise ValueError("sysconf returned a negative page count")
    return int(pages * size // _MB)


def largest_count(available_mb: int, *, allow_risk: bool = False) -> int:
    """The biggest worker count that fits, for a message or a suggestion."""
    reserve = 0 if allow_risk else int(available_mb * RESERVE)
    return max(0, int(max(0, available_mb - reserve) // WORKER_ESTIMATE_MB))


__all__ = [
    "Concurrency",
    "ConcurrencyError",
    "E_CONCURRENCY_MEMORY",
    "E_CONCURRENCY_PROXIES",
    "WorkerPlan",
    "available_memory_mb",
    "largest_count",
    "plan",
]
