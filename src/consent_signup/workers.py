"""Bounded parallel workers: the pool that actually runs them (#44).

:mod:`consent_signup.concurrency` decides *whether* and *how many*; this module runs that decision.
It is deliberately small and dull, because parallelism multiplies a bug: a mistake in a sequential
run costs one account, and the same mistake across ten costs ten.

What the pool guarantees:

* **The switch is honoured.** With concurrency off it runs one job on the calling thread: no extra
  thread, no extra context, nothing to stop.
* **One slot per worker, one profile per slot.** A slot owns its profile directory, its checkpoint
  path and its proxy label, so two workers cannot share a cookie jar.
* **Stop all stops intake, not work in progress.** The pool sets an event; jobs that have not
  started are reported as skipped, and a job already running is allowed to finish the step it is on,
  which is what leaves its checkpoint resumable.
* **One worker failing does not stop the others.** Each report carries its own outcome and code.
* **One CAPTCHA solve at a time.** :class:`SolverGate` is a global lock in front of every solve, so
  a budget cannot be spent many times at once.
* **Reservations are serialised in-process.** The vault's own lock is per read-modify-write and
  refuses rather than waits, so the pool adds one lock in front of address and username reservation
  and two workers can never take the same one.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .concurrency import WorkerPlan
from .failures import lookup
from .identities import IdentityRegistry

#: A worker that raised something without a taxonomy code of its own.
E_WORKER_FAILED = "E-WORKER-FAILED"

#: No address or username was left for a worker to take.
E_WORKER_EXHAUSTED = "E-WORKER-EXHAUSTED"


class WorkerError(RuntimeError):
    """A pool refusal with a stable code, like the other layers."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = lookup(code).code

    def __str__(self) -> str:
        return f"{self.code}: {super().__str__()}"


@dataclass(frozen=True)
class Slot:
    """Everything one worker owns, and nothing it shares."""

    index: int
    label: str
    profile: Path
    checkpoint: Path
    proxy: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "label": self.label,
            "profile": str(self.profile),
            "checkpoint": str(self.checkpoint),
            "proxy": self.proxy,
        }


@dataclass
class WorkerReport:
    """What happened to one worker, in the words the operator needs."""

    slot: Slot
    ok: bool = False
    skipped: bool = False
    code: str = ""
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.slot.to_dict(),
            "ok": self.ok,
            "skipped": self.skipped,
            "code": self.code,
            "message": self.message,
        }


class SolverGate:
    """One CAPTCHA solve at a time, across every worker.

    A solver budget is money. Ten workers reaching a challenge together must not spend ten times
    the budget in the same second, so every solve goes through this lock. ``peak`` is the
    high-water mark of concurrent holders and is 1 by construction; it exists so a test can assert
    the property instead of trusting the comment.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active = 0
        self._peak = 0
        self._calls = 0

    def hold(self) -> _Gate:
        return _Gate(self)

    @property
    def peak(self) -> int:
        return self._peak

    @property
    def calls(self) -> int:
        return self._calls


class _Gate:
    def __init__(self, gate: SolverGate) -> None:
        self._gate = gate
        self._entered = False

    def __enter__(self) -> SolverGate:
        self._gate._lock.acquire()
        self._entered = True
        self._gate._calls += 1
        self._gate._active += 1
        self._gate._peak = max(self._gate._peak, self._gate._active)
        return self._gate

    def __exit__(self, *exc: object) -> None:
        if not self._entered:
            return
        self._gate._active -= 1
        self._entered = False
        self._gate._lock.release()


Job = Callable[[Slot], None]


@dataclass
class Pool:
    """Run one job per worker, at most ``plan.workers`` at a time.

    ``plan`` comes from :func:`consent_signup.concurrency.plan`, so the proxy and memory bounds are
    already decided before a slot exists. With concurrency off this is a loop, not a thread pool.
    """

    plan: WorkerPlan
    root: Path = Path(".runs/pool")
    registry: IdentityRegistry | None = None
    profiles_root: Path | None = None
    proxies: tuple[str, ...] = ()
    gate: SolverGate = field(default_factory=SolverGate)
    _slots: list[Slot] = field(default_factory=list, init=False, repr=False)
    _stop: threading.Event = field(default_factory=threading.Event, init=False, repr=False)
    _vault_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    # ------------------------------------------------------------------ slots

    def slots(self) -> list[Slot]:
        """The slots for this plan, created once. ``workers`` is 1 when the switch is off."""
        with self._lock:
            if self._slots:
                return list(self._slots)
            count = self.plan.workers if self.plan.enabled else 1
            root = Path(self.root)
            profiles = Path(self.profiles_root or (root / "profiles"))
            for index in range(count):
                label = f"worker-{index + 1}"
                proxy = self.proxies[index] if index < len(self.proxies) else ""
                if self.registry is not None:
                    identity = self.registry.reserve(label, profiles_root=profiles, proxy=proxy)
                    profile = identity.path
                else:
                    profile = profiles / label
                self._slots.append(
                    Slot(
                        index=index,
                        label=label,
                        profile=profile,
                        checkpoint=root / label / "checkpoint.json",
                        proxy=proxy,
                    )
                )
            return list(self._slots)

    # ------------------------------------------------------------------ control

    def stop_all(self) -> None:
        """Stop intake. A job already running finishes the step it is on.

        Nothing is killed by name and no thread is abandoned: the event is checked before a queued
        job starts, and the pool waits for the running ones, which is what keeps their checkpoints
        resumable.
        """
        self._stop.set()

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    # ------------------------------------------------------------------ run

    def run(self, job: Job) -> list[WorkerReport]:
        """Run ``job`` once per slot and return one report per worker, in slot order."""
        slots = self.slots()
        if not self.plan.enabled or len(slots) == 1:
            return [self._one(slots[0], job)]
        with ThreadPoolExecutor(
            max_workers=len(slots), thread_name_prefix="consent-worker"
        ) as executor:
            return list(executor.map(lambda slot: self._one(slot, job), slots))

    def _one(self, slot: Slot, job: Job) -> WorkerReport:
        report = WorkerReport(slot=slot)
        if self.stopped:
            report.skipped = True
            return report
        try:
            job(slot)
        except Exception as exc:  # noqa: BLE001 - one worker failing must not stop the others
            report.code = getattr(exc, "code", "") or E_WORKER_FAILED
            report.message = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
            return report
        report.ok = True
        return report

    # ------------------------------------------------------------------ shared resources

    def reserve_address(self, vault: Any, *, account: str | None = None) -> Any:
        """Take the next free address for one worker, serialised across the pool.

        The vault refuses a held lock rather than waiting, which is right for a UI but would turn a
        busy pool into random worker failures. The pool therefore holds one in-process lock around
        the read-check-write, so two workers in one run cannot take the same address.
        """
        with self._vault_lock:
            address = vault.next_address()
            if address is None:
                raise WorkerError(
                    "no address is left in the vault for this worker",
                    code=E_WORKER_EXHAUSTED,
                )
            return vault.reserve(address, account=account)

    def next_username(self, vault: Any) -> str:
        """Take the next free username for one worker, serialised across the pool."""
        with self._vault_lock:
            name = vault.next_username()
            if name is None:
                raise WorkerError(
                    "no username is left in the vault for this worker",
                    code=E_WORKER_EXHAUSTED,
                )
            return str(name)

    def solve(self) -> _Gate:
        """The one global CAPTCHA gate: wrap a solve call in ``with pool.solve():``."""
        return self.gate.hold()


def counts(reports: Iterable[WorkerReport]) -> dict[str, int]:
    """``ok``, ``failed`` and ``skipped`` for a summary line."""
    result = {"ok": 0, "failed": 0, "skipped": 0}
    for report in reports:
        if report.skipped:
            result["skipped"] += 1
        elif report.ok:
            result["ok"] += 1
        else:
            result["failed"] += 1
    return result


def render_reports(reports: Iterable[WorkerReport]) -> str:
    """The run summary, grouped by worker, as the operator reads it."""
    total = list(reports)
    tally = counts(total)
    if not total:
        return "no workers were started"
    head = (
        f"{len(total)} worker(s): {tally['ok']} ok, {tally['failed']} failed, "
        f"{tally['skipped']} skipped"
    )
    lines = [head]
    for report in total:
        if report.skipped:
            outcome = "skipped"
        elif report.ok:
            outcome = "ok"
        else:
            outcome = f"failed  {report.code}"
        line = f"  {report.slot.label:<10} {outcome:<22} {report.slot.checkpoint}"
        lines.append(line)
        if report.message and not report.ok:
            lines.append(f"  {'':<10} {report.message}")
    return "\n".join(lines)


__all__ = [
    "E_WORKER_EXHAUSTED",
    "E_WORKER_FAILED",
    "Job",
    "Pool",
    "Slot",
    "SolverGate",
    "WorkerError",
    "WorkerReport",
    "counts",
    "render_reports",
]
