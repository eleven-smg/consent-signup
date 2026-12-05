"""Bounded waits: a wait that cannot fail is a hang with extra steps.

Every wait in this project declares three things: what it is waiting for (a reason a person can
read), how long it will wait, and how often it looks. There is no default of "forever", and there is
no bare :func:`time.sleep` outside the clock.

The timeout is not a guess about the site. It is a promise to the operator: after this long, the
tool stops and says what it was waiting for, in a sentence that names the next action. A page that
is slow is a pause; a page that never arrives is `E-SESSION-LOST`, and the operator looks.

The clock is injected, so a test proves the bound in milliseconds (see ``FakeClock``).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from .clock import Clock, SystemClock
from .failures import lookup

#: How often to look, in seconds, when the caller has no opinion.
DEFAULT_POLL = 0.5

#: The default failure code for a wait that ran out. A browser wait is a lost page until proven
#: otherwise; a caller with a better code passes it.
DEFAULT_CODE = "E-SESSION-LOST"

T = TypeVar("T")


class WaitTimeout(RuntimeError):
    """A bounded wait reached its timeout. ``code`` is the failure-taxonomy code."""

    def __init__(
        self,
        reason: str,
        *,
        timeout: float,
        code: str = DEFAULT_CODE,
    ) -> None:
        failure = lookup(code)
        super().__init__(
            f"{reason} did not happen within {timeout:.0f}s. {failure.message} {failure.recovery}"
        )
        self.reason = reason
        self.timeout = timeout
        self.code = failure.code


def wait_until(
    predicate: Callable[[], T | None],
    *,
    timeout: float,
    reason: str,
    poll: float = DEFAULT_POLL,
    clock: Clock | None = None,
    on_timeout: Callable[[], None] | None = None,
    code: str = DEFAULT_CODE,
) -> T:
    """Call ``predicate`` until it returns something truthy, or raise :class:`WaitTimeout`.

    The first call is immediate. ``timeout`` is measured on the monotonic clock, so a wall-clock
    change cannot extend or shorten it. ``on_timeout`` runs once before the error is raised, for a
    caller that wants to record the page state first.
    """
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    if poll <= 0:
        raise ValueError("poll must be positive")
    if not reason.strip():
        raise ValueError("a wait must say what it is waiting for")

    moment = clock or SystemClock()
    deadline = moment.monotonic() + timeout

    while True:
        result = predicate()
        if result:
            return result
        remaining = deadline - moment.monotonic()
        if remaining <= 0:
            break
        moment.sleep(min(poll, remaining))

    if on_timeout is not None:
        on_timeout()
    raise WaitTimeout(reason, timeout=timeout, code=code)
