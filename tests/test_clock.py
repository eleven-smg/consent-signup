from __future__ import annotations

import pytest

from consent_signup.clock import FakeClock


def test_fake_clock_starts_at_a_known_time() -> None:
    clock = FakeClock()
    assert clock.now().isoformat().startswith("2026-12-05T12:00:00")
    assert clock.monotonic() == 0.0


def test_sleep_moves_both_clocks() -> None:
    clock = FakeClock()
    before = clock.now()
    clock.sleep(7)
    assert clock.sleeps == [7]
    assert clock.monotonic() == 7
    assert (clock.now() - before).total_seconds() == 7


def test_advance_moves_time_without_recording_a_sleep() -> None:
    clock = FakeClock()
    clock.advance(90)
    assert clock.monotonic() == 90
    assert clock.sleeps == []


def test_negative_time_is_refused() -> None:
    clock = FakeClock()
    with pytest.raises(ValueError):
        clock.sleep(-1)
    with pytest.raises(ValueError):
        clock.advance(-1)


def test_naive_start_is_refused() -> None:
    from datetime import datetime

    with pytest.raises(ValueError):
        FakeClock(datetime(2026, 12, 5, 12, 0))
