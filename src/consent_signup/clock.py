"""A clock the code reads, so a test can prove a wait is bounded.

Nothing in this project may call :func:`time.sleep` or :func:`datetime.now` directly. Both are
injected: a real run gets :class:`SystemClock`, a test gets :class:`FakeClock` and jumps forward
instantly. That is the only way to test "gives up after 120 seconds" without spending 120 seconds.

``FakeClock`` is deliberately part of the package rather than a test helper. The bounded waits in
``otp``, ``mailbox`` and, later, the browser layer all need the same clock, and a second copy in
``tests/`` would drift.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Protocol


class Clock(Protocol):
    """What the rest of the code is allowed to ask about time."""

    def now(self) -> datetime:
        """Wall-clock time, always timezone-aware and in UTC."""

    def monotonic(self) -> float:
        """A counter that only moves forward, in seconds. Use it for deadlines."""

    def sleep(self, seconds: float) -> None:
        """Wait. The only place in the project that is allowed to block on time."""


class SystemClock:
    """The real clock."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)

    def monotonic(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)


class FakeClock:
    """A clock that moves only when told to.

    ``sleep`` advances both the monotonic counter and the wall clock, so a poll loop that sleeps
    sees the same time a real one would. ``advance`` moves time without a caller sleeping, for
    modelling a code that expires between two checks.
    """

    def __init__(self, start: datetime | None = None) -> None:
        self._wall = start or datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
        if self._wall.tzinfo is None:
            raise ValueError("FakeClock needs a timezone-aware start")
        self._mono = 0.0
        self.sleeps: list[float] = []

    def now(self) -> datetime:
        return self._wall

    def monotonic(self) -> float:
        return self._mono

    def sleep(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("cannot sleep for a negative duration")
        self.sleeps.append(seconds)
        self.advance(seconds)

    def advance(self, seconds: float) -> None:
        """Move time forward without recording a sleep."""
        if seconds < 0:
            raise ValueError("time only moves forward")
        self._mono += seconds
        self._wall += timedelta(seconds=seconds)
