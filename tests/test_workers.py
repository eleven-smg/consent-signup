"""The bounded worker pool (#44). No browser, no real proxy and no network are used."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from consent_signup.concurrency import Concurrency, WorkerPlan, plan
from consent_signup.failures import lookup
from consent_signup.identities import E_PROFILE_LIMIT, IdentityError, IdentityRegistry
from consent_signup.state import Run, RunState
from consent_signup.usernames import UsernameVault
from consent_signup.vault import RESERVED, EmailVault
from consent_signup.workers import (
    E_WORKER_EXHAUSTED,
    E_WORKER_FAILED,
    Pool,
    SolverGate,
    WorkerError,
    counts,
    render_reports,
)

HUGE = 10_000_000


def many(count: int, *, enabled: bool = True) -> WorkerPlan:
    return plan(Concurrency(enabled=enabled, workers=count), proxies=count, available_mb=HUGE)


def offline(tmp_path: Path, count: int) -> Pool:
    return Pool(many(count), root=tmp_path / "pool")


def test_concurrency_off_runs_one_job_on_the_calling_thread(tmp_path: Path) -> None:
    pool = Pool(plan(Concurrency(), proxies=0), root=tmp_path)
    seen: list[tuple[str, int]] = []

    reports = pool.run(lambda slot: seen.append((threading.current_thread().name, slot.index)))

    assert len(reports) == 1
    assert seen[0][0] == threading.main_thread().name
    assert reports[0].ok
    assert len(pool.slots()) == 1


def test_ten_workers_get_ten_slots_with_their_own_profiles_and_checkpoints(
    tmp_path: Path,
) -> None:
    proxies = tuple(f"proxy-{index}" for index in range(1, 11))
    pool = Pool(many(10), root=tmp_path / "pool", proxies=proxies)

    slots = pool.slots()

    assert [slot.label for slot in slots] == [f"worker-{i}" for i in range(1, 11)]
    assert len({slot.profile for slot in slots}) == 10
    assert len({slot.checkpoint for slot in slots}) == 10
    assert [slot.proxy for slot in slots] == list(proxies)

    reports = pool.run(lambda slot: None)
    assert counts(reports) == {"ok": 10, "failed": 0, "skipped": 0}


def test_one_failure_does_not_stop_the_others(tmp_path: Path) -> None:
    pool = offline(tmp_path, 3)

    def job(slot) -> None:
        if slot.index == 1:
            raise RuntimeError("the second worker broke")

    reports = pool.run(job)

    assert counts(reports) == {"ok": 2, "failed": 1, "skipped": 0}
    failed = reports[1]
    assert failed.code == E_WORKER_FAILED
    assert "the second worker broke" in failed.message


def test_a_worker_error_keeps_its_own_code(tmp_path: Path) -> None:
    pool = offline(tmp_path, 2)

    def job(slot) -> None:
        if slot.index == 0:
            raise WorkerError("no address left", code=E_WORKER_EXHAUSTED)

    reports = pool.run(job)

    assert reports[0].code == E_WORKER_EXHAUSTED
    assert reports[1].ok


def test_a_stop_before_the_run_skips_every_worker(tmp_path: Path) -> None:
    pool = offline(tmp_path, 3)
    calls: list[int] = []
    pool.stop_all()

    reports = pool.run(lambda slot: calls.append(slot.index))

    assert calls == []
    assert counts(reports) == {"ok": 0, "failed": 0, "skipped": 3}


def test_a_stop_does_not_interrupt_a_job_that_is_already_running(tmp_path: Path) -> None:
    pool = offline(tmp_path, 2)
    started = threading.Barrier(2, timeout=5)
    finished: list[int] = []

    def job(slot) -> None:
        started.wait()
        pool.stop_all()
        # Still allowed to finish the step it is on, which is what makes the checkpoint resumable.
        run = Run()
        run.start()
        run.transition(RunState.PAUSED)
        slot.checkpoint.parent.mkdir(parents=True, exist_ok=True)
        run.save(slot.checkpoint)
        finished.append(slot.index)

    reports = pool.run(job)

    assert sorted(finished) == [0, 1]
    assert counts(reports) == {"ok": 2, "failed": 0, "skipped": 0}


def test_every_checkpoint_written_before_a_stop_can_be_loaded(tmp_path: Path) -> None:
    pool = offline(tmp_path, 2)
    ready = threading.Barrier(3, timeout=5)

    def job(slot) -> None:
        run = Run()
        run.start()
        slot.checkpoint.parent.mkdir(parents=True, exist_ok=True)
        run.save(slot.checkpoint)
        # Both workers reach this point before the operator stops the pool.
        ready.wait()

    def operator() -> None:
        ready.wait()
        pool.stop_all()

    stopper = threading.Thread(target=operator)
    stopper.start()
    reports = pool.run(job)
    stopper.join(timeout=5)

    assert pool.stopped
    assert counts(reports) == {"ok": 2, "failed": 0, "skipped": 0}
    for report in reports:
        assert report.ok
        loaded = Run.load(report.slot.checkpoint)
        assert loaded.state is RunState.RUNNING


def test_two_workers_never_take_the_same_address(tmp_path: Path) -> None:
    source = tmp_path / "emails.txt"
    source.write_text("one@example.test\ntwo@example.test\n", encoding="utf-8")
    vault = EmailVault(source, tmp_path / "emails.state.json")
    pool = offline(tmp_path, 2)
    taken: list[str] = []
    lock = threading.Lock()

    def job(slot) -> None:
        entry = pool.reserve_address(vault, account=slot.label)
        with lock:
            taken.append(entry.address)

    reports = pool.run(job)

    assert counts(reports) == {"ok": 2, "failed": 0, "skipped": 0}
    assert sorted(taken) == ["one@example.test", "two@example.test"]
    assert vault.status("one@example.test") == RESERVED
    assert vault.status("two@example.test") == RESERVED


def test_two_workers_never_take_the_same_username(tmp_path: Path) -> None:
    source = tmp_path / "usernames.txt"
    source.write_text("alpha\nbravo\n", encoding="utf-8")
    vault = UsernameVault(source, tmp_path / "usernames.state.json")
    pool = offline(tmp_path, 2)
    taken: list[str] = []
    lock = threading.Lock()

    def job(slot) -> None:
        name = pool.next_username(vault)
        with lock:
            taken.append(name)

    reports = pool.run(job)

    assert counts(reports) == {"ok": 2, "failed": 0, "skipped": 0}
    assert sorted(taken) == ["alpha", "bravo"]


def test_an_exhausted_vault_names_its_code(tmp_path: Path) -> None:
    source = tmp_path / "emails.txt"
    source.write_text("only@example.test\n", encoding="utf-8")
    vault = EmailVault(source, tmp_path / "emails.state.json")
    pool = offline(tmp_path, 2)

    def job(slot) -> None:
        pool.reserve_address(vault)

    reports = pool.run(job)

    assert counts(reports) == {"ok": 1, "failed": 1, "skipped": 0}
    assert reports[1].code == E_WORKER_EXHAUSTED


def test_only_one_solver_call_is_in_flight_across_the_pool(tmp_path: Path) -> None:
    pool = offline(tmp_path, 4)
    active = 0
    peak = 0
    lock = threading.Lock()
    calls: list[int] = []

    def job(slot) -> None:
        nonlocal active, peak
        with pool.solve():
            with lock:
                active += 1
                peak = max(peak, active)
            calls.append(slot.index)
            with lock:
                active -= 1

    reports = pool.run(job)

    assert counts(reports) == {"ok": 4, "failed": 0, "skipped": 0}
    assert sorted(calls) == [0, 1, 2, 3]
    assert peak == 1
    assert pool.gate.peak == 1
    assert pool.gate.calls == 4


def test_the_gate_serialises_two_threads_without_the_pool() -> None:
    gate = SolverGate()
    inside = threading.Event()
    release = threading.Event()
    order: list[str] = []

    def first() -> None:
        with gate.hold():
            order.append("first-in")
            inside.set()
            release.wait(timeout=5)
            order.append("first-out")

    def second() -> None:
        inside.wait(timeout=5)
        with gate.hold():
            order.append("second-in")

    one = threading.Thread(target=first)
    two = threading.Thread(target=second)
    one.start()
    two.start()
    release.set()
    one.join(timeout=5)
    two.join(timeout=5)

    assert order == ["first-in", "first-out", "second-in"]
    assert gate.peak == 1


def test_one_profile_per_worker_and_the_cap_applies_per_worker(tmp_path: Path) -> None:
    registry = IdentityRegistry.load(tmp_path / "identities.json", max_profiles=2)
    pool = Pool(
        many(3),
        root=tmp_path / "pool",
        registry=registry,
        profiles_root=tmp_path / "profiles",
    )

    with pytest.raises(IdentityError) as caught:
        pool.slots()

    assert caught.value.code == E_PROFILE_LIMIT


def test_workers_get_their_own_registered_profiles(tmp_path: Path) -> None:
    registry = IdentityRegistry.load(tmp_path / "identities.json")
    pool = Pool(
        many(2),
        root=tmp_path / "pool",
        registry=registry,
        profiles_root=tmp_path / "profiles",
        proxies=("proxy-a", "proxy-b"),
    )

    slots = pool.slots()

    assert len(registry) == 2
    assert [registry.require(slot.label).proxy for slot in slots] == ["proxy-a", "proxy-b"]
    assert len({slot.profile for slot in slots}) == 2


def test_render_reports_groups_by_worker(tmp_path: Path) -> None:
    pool = offline(tmp_path, 3)
    pool.stop_all()

    reports = pool.run(lambda slot: None)
    text = render_reports(reports)

    assert "3 worker(s): 0 ok, 0 failed, 3 skipped" in text
    rows = [line for line in text.splitlines() if "worker-" in line]
    assert len(rows) == 3
    assert all("skipped" in line for line in rows)
    assert "worker-1" in rows[0] and "worker-3" in rows[2]


def test_render_reports_prints_a_failure_code_and_message(tmp_path: Path) -> None:
    pool = offline(tmp_path, 1)

    def job(slot) -> None:
        raise RuntimeError("bad page")

    text = render_reports(pool.run(job))

    assert "1 worker(s): 0 ok, 1 failed, 0 skipped" in text
    assert f"failed  {E_WORKER_FAILED}" in text
    assert "bad page" in text


def test_an_empty_pool_reports_that_nothing_started() -> None:
    assert render_reports([]) == "no workers were started"


def test_the_new_codes_exist_in_the_taxonomy() -> None:
    for code in (E_WORKER_FAILED, E_WORKER_EXHAUSTED):
        assert lookup(code).code == code
