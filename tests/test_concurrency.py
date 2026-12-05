from __future__ import annotations

import sys
from pathlib import Path

import pytest

from consent_signup import concurrency
from consent_signup.cli import main, worker_plan
from consent_signup.concurrency import (
    DEFAULT_WORKERS,
    E_CONCURRENCY_MEMORY,
    E_CONCURRENCY_PROXIES,
    RESERVE,
    WORKER_ESTIMATE_MB,
    Concurrency,
    ConcurrencyError,
    available_memory_mb,
    largest_count,
    plan,
)
from consent_signup.failures import lookup

# ---------------------------------------------------------------- the setting


def test_parallelism_is_off_by_default() -> None:
    config = Concurrency()
    assert config.enabled is False
    assert config.workers == DEFAULT_WORKERS == 1


def test_a_disabled_setting_cannot_carry_a_worker_count() -> None:
    with pytest.raises(ValueError, match="concurrency is off"):
        Concurrency(enabled=False, workers=4)


def test_a_worker_count_below_one_is_a_programming_error() -> None:
    with pytest.raises(ValueError, match="at least one"):
        Concurrency(enabled=True, workers=0)


def test_there_is_no_numeric_ceiling() -> None:
    """Four is not a policy limit; the proxy pool and RAM are."""
    assert Concurrency(enabled=True, workers=100).workers == 100


def test_the_setting_round_trips_through_a_dict() -> None:
    config = Concurrency(enabled=True, workers=7)
    assert config.to_dict() == {"enabled": True, "workers": 7}


# ---------------------------------------------------------------- egress bound


def test_ten_workers_with_ten_proxies_are_accepted() -> None:
    result = plan(
        Concurrency(enabled=True, workers=10),
        proxies=10,
        available_mb=64 * 1024,
    )
    assert result.workers == 10
    assert result.fits()


def test_more_workers_than_proxies_is_refused_with_both_numbers() -> None:
    with pytest.raises(ConcurrencyError) as caught:
        plan(Concurrency(enabled=True, workers=5), proxies=3, available_mb=64 * 1024)
    assert caught.value.code == E_CONCURRENCY_PROXIES
    assert "5 workers" in str(caught.value)
    assert "3 proxies" in str(caught.value)


def test_the_egress_bound_comes_before_the_memory_bound() -> None:
    """A hopeless memory budget must not hide the clearer, cheaper refusal."""
    with pytest.raises(ConcurrencyError) as caught:
        plan(Concurrency(enabled=True, workers=5), proxies=1, available_mb=1)
    assert caught.value.code == E_CONCURRENCY_PROXIES


# ---------------------------------------------------------------- memory guard


def test_one_worker_always_fits_a_normal_machine() -> None:
    result = plan(Concurrency(enabled=True, workers=1), proxies=1, available_mb=8192)
    assert result.needed_mb == WORKER_ESTIMATE_MB
    assert result.reserve_mb == int(8192 * RESERVE)
    assert result.fits()


def test_a_memory_estimate_below_the_requirement_refuses_and_names_the_largest() -> None:
    with pytest.raises(ConcurrencyError) as caught:
        plan(Concurrency(enabled=True, workers=8), proxies=10, available_mb=4096)
    message = str(caught.value)
    assert caught.value.code == E_CONCURRENCY_MEMORY
    assert "9600 MB" in message
    assert "4096 MB" in message
    assert "1024 MB" in message
    assert "2 worker(s) fit" in message


def test_the_largest_safe_count_is_floor_of_budget_over_estimate() -> None:
    result = plan(Concurrency(enabled=True, workers=1), proxies=10, available_mb=8192)
    assert result.budget_mb == 8192 - 2048
    assert result.largest_safe() == 5


def test_a_machine_that_fits_nothing_says_zero() -> None:
    assert largest_count(100) == 0


def test_the_disabled_plan_reports_one_worker_without_measuring_memory() -> None:
    result = plan(Concurrency(), proxies=0)
    assert result.enabled is False
    assert result.workers == 1
    assert result.available_mb == 0


def test_allow_risk_drops_the_reserve_but_keeps_the_hard_limit() -> None:
    risky = plan(
        Concurrency(enabled=True, workers=6),
        proxies=10,
        available_mb=8192,
        allow_risk=True,
    )
    assert risky.reserve_mb == 0
    assert risky.fits()

    with pytest.raises(ConcurrencyError) as caught:
        plan(
            Concurrency(enabled=True, workers=8),
            proxies=10,
            available_mb=8192,
            allow_risk=True,
        )
    assert caught.value.code == E_CONCURRENCY_MEMORY
    assert "8192 MB" in str(caught.value)


def test_allow_risk_still_respects_the_proxy_bound() -> None:
    with pytest.raises(ConcurrencyError) as caught:
        plan(
            Concurrency(enabled=True, workers=4),
            proxies=2,
            available_mb=64 * 1024,
            allow_risk=True,
        )
    assert caught.value.code == E_CONCURRENCY_PROXIES


# ---------------------------------------------------------------- the machine


def test_free_memory_is_measured_and_positive() -> None:
    assert available_memory_mb() > 0


def test_a_measurement_failure_is_a_typed_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken() -> int:
        raise OSError("no counter")

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(concurrency, "_windows_available_mb", broken)
    with pytest.raises(ConcurrencyError) as caught:
        available_memory_mb()
    assert caught.value.code == E_CONCURRENCY_MEMORY
    assert "one worker at a time" in str(caught.value)


# ---------------------------------------------------------------- rendering


def test_the_plan_renders_the_arithmetic() -> None:
    result = plan(Concurrency(enabled=True, workers=4), proxies=10, available_mb=32768)
    text = result.render()
    assert "4 worker(s)" in text
    assert "10 live" in text
    assert "4 x 1200 MB = 4800 MB" in text
    assert "8192 MB reserved" in text
    assert "up to 20 worker(s)" in text


def test_the_disabled_plan_says_one_worker() -> None:
    text = plan(Concurrency(), proxies=3).render()
    assert "off, one worker" in text
    assert "3 live" in text


def test_the_risky_plan_says_so() -> None:
    text = plan(
        Concurrency(enabled=True, workers=2),
        proxies=2,
        available_mb=8192,
        allow_risk=True,
    ).render()
    assert "no reserve (risk accepted)" in text


def test_the_concurrency_codes_exist_in_the_taxonomy() -> None:
    assert lookup(E_CONCURRENCY_PROXIES).code == E_CONCURRENCY_PROXIES
    assert lookup(E_CONCURRENCY_MEMORY).code == E_CONCURRENCY_MEMORY


# ---------------------------------------------------------------- the CLI


def test_the_cli_prints_a_plan_and_starts_nothing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["--worker-plan", "4", "--proxy-count", "10", "--available-mb", "32768"]) == 0
    out = capsys.readouterr().out
    assert "4 worker(s)" in out
    assert "nothing was started" in out


def test_the_cli_refuses_more_workers_than_proxies(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["--worker-plan", "10", "--proxy-count", "4", "--available-mb", "32768"])
    assert code == 3
    err = capsys.readouterr().err
    assert err.startswith(f"{E_CONCURRENCY_PROXIES}:")
    assert "10 workers" in err and "4 proxies" in err


def test_the_cli_refuses_a_worker_count_that_would_swap(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["--worker-plan", "8", "--proxy-count", "10", "--available-mb", "4096"])
    assert code == 3
    err = capsys.readouterr().err
    assert err.startswith(f"{E_CONCURRENCY_MEMORY}:")
    assert "2 worker(s) fit" in err


def test_the_cli_needs_a_typed_confirmation_to_drop_the_reserve(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert (
        worker_plan(
            6,
            proxies=10,
            available_mb=8192,
            allow_risk=True,
            confirm=lambda _: "risk",
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "no reserve" in out
    assert "nothing was started" in out


def test_the_cli_refuses_when_the_confirmation_is_wrong(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = worker_plan(
        6,
        proxies=10,
        available_mb=8192,
        allow_risk=True,
        confirm=lambda _: "yes",
    )
    assert code == 3
    assert "not confirmed" in capsys.readouterr().err


def test_the_cli_still_refuses_above_available_ram_with_allow_risk(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(
        [
            "--worker-plan",
            "8",
            "--proxy-count",
            "10",
            "--available-mb",
            "8192",
            "--allow-memory-risk",
        ]
    )
    assert code == 3
    assert capsys.readouterr().err.startswith(f"{E_CONCURRENCY_MEMORY}:")


def test_a_worker_count_below_one_is_a_usage_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["--worker-plan", "0", "--proxy-count", "1"]) == 2
    assert "at least one" in capsys.readouterr().err


def test_the_worker_flags_alone_are_a_usage_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["--proxy-count", "3"]) == 2
    assert "--worker-plan" in capsys.readouterr().err


def test_available_mb_must_be_a_number(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        main(["--worker-plan", "1", "--available-mb", "lots"])
    assert "invalid int value" in capsys.readouterr().err


def test_the_source_names_the_estimate_in_one_place() -> None:
    """A second hard-coded number would drift from the docs."""
    repo = Path(__file__).resolve().parents[1]
    text = (repo / "src" / "consent_signup" / "concurrency.py").read_text(encoding="utf-8")
    assert text.count("1200") == 1
