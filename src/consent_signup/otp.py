"""One-time codes: how long one lives, how long we look for it, and when we stop.

The audited tools either slept for a fixed number of seconds before reading the inbox or retried
until something appeared. Both hide the two facts that matter:

* a code has a lifetime, and a code that arrives after it is not "wrong", it is late;
* looking has to end, and the end has to be a decision with a number behind it.

So a code is an object with a receipt time and an expiry, not a string. Reading is bounded three
ways at once - how often, how long, how many tries - and the three are explicit arguments. The
value is masked in every representation and can be read exactly once, so a retry cannot replay a
code the form already accepted.

Nothing here sleeps for real time: the clock is injected (see :mod:`consent_signup.clock`).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from .clock import Clock

#: How long a code is assumed to be valid. Ten minutes is the common ceiling; a caller that knows
#: better passes its own value.
DEFAULT_TTL = timedelta(minutes=10)

#: How often to look again, in seconds.
DEFAULT_INTERVAL = 2.0

#: How long to keep looking, in seconds.
DEFAULT_TIMEOUT = 120.0

#: How many times to look at all. The lower of this and the timeout wins.
DEFAULT_ATTEMPTS = 60

#: Printed instead of a code, everywhere.
MASK = "\u2022\u2022\u2022\u2022\u2022\u2022"

_DIGITS = re.compile(r"(?<!\d)(\d{4,8})(?!\d)")
_TAG = re.compile(r"<[^>]+>")
_YEAR = re.compile(r"^(?:19|20)\d{2}$")
_HINTS = (
    "code",
    "otp",
    "passcode",
    "verification",
    "verify",
    "confirm",
    "sign in",
    "sign-in",
    "log in",
    "login",
    "security",
)


class OtpError(RuntimeError):
    """A code could not be used. ``code`` is the failure-taxonomy code."""

    code = "E-OTP-INVALID"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code


class OtpExpired(OtpError):
    """A code was found, but its window had already closed."""

    code = "E-OTP-EXPIRED"


class OtpTimeout(OtpError):
    """No code arrived inside the bound."""

    code = "E-OTP-TIMEOUT"


class CodeConsumed(OtpError):
    """The same code was read a second time."""

    code = "E-OTP-CONSUMED"


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@dataclass
class Code:
    """One code and its lifetime.

    ``value`` never appears in ``repr``, ``str`` or a log line. Read it with :meth:`consume`,
    which works once.
    """

    value: str = field(repr=False)
    received_at: datetime
    expires_at: datetime
    source: str = "unknown"
    consumed: bool = False

    def __post_init__(self) -> None:
        self.value = self.value.strip()
        if not self.value.isdigit():
            raise ValueError("a code is digits only")
        if not 4 <= len(self.value) <= 8:
            raise ValueError("a code is between 4 and 8 digits")
        self.received_at = _aware(self.received_at)
        self.expires_at = _aware(self.expires_at)
        if self.expires_at < self.received_at:
            raise ValueError("a code cannot expire before it arrives")

    def __repr__(self) -> str:
        return (
            f"Code(value={MASK!r}, received_at={self.received_at.isoformat()!r}, "
            f"expires_at={self.expires_at.isoformat()!r}, source={self.source!r}, "
            f"consumed={self.consumed!r})"
        )

    @property
    def masked(self) -> str:
        return MASK

    def fresh(self, now: datetime | None = None) -> bool:
        """True while the code is unused and inside its window."""
        if self.consumed:
            return False
        moment = _aware(now) if now is not None else datetime.now(timezone.utc)
        return moment < self.expires_at

    def age(self, now: datetime | None = None) -> timedelta:
        moment = _aware(now) if now is not None else datetime.now(timezone.utc)
        return moment - self.received_at

    def consume(self, now: datetime | None = None) -> str:
        """Return the value once, then refuse.

        Raises :class:`CodeConsumed` on a second read and :class:`OtpExpired` after the window,
        because "already used" and "too late" are different problems with different fixes.
        """
        if self.consumed:
            raise CodeConsumed("this code was already used once")
        if not self.fresh(now):
            raise OtpExpired("this code arrived after its window closed")
        self.consumed = True
        return self.value


def extract_code(text: str) -> str | None:
    """Find the most likely code in a message subject or body.

    A four-digit number is ambiguous - a year, a price and a code all look the same. So a candidate
    next to a hint word ("verification", "code", "log in") wins; a bare year loses; the first
    remaining candidate is the fallback. Returning ``None`` is a normal answer: not every message
    carries a code.
    """
    if not text:
        return None

    plain = _TAG.sub(" ", text)
    plain = re.sub(r"\s+", " ", plain)
    lowered = plain.lower()

    fallback: str | None = None
    best: tuple[int, str] | None = None
    for match in _DIGITS.finditer(plain):
        candidate = match.group(1)
        window_start = max(0, match.start() - 80)
        window = lowered[window_start : match.end() + 80]
        distances: list[int] = []
        for hint in _HINTS:
            position = window.find(hint)
            while position != -1:
                hint_start = window_start + position
                hint_end = hint_start + len(hint)
                if hint_end <= match.start():
                    distances.append(match.start() - hint_end)
                elif hint_start >= match.end():
                    distances.append(hint_start - match.end())
                else:
                    distances.append(0)
                position = window.find(hint, position + 1)
        if distances:
            distance = min(distances)
            if best is None or distance < best[0]:
                best = (distance, candidate)
        elif fallback is None and not _YEAR.match(candidate):
            fallback = candidate
    if best is not None:
        return best[1]
    return fallback


def wait_for_code(
    fetch: Callable[[datetime], Sequence[Code]],
    *,
    since: datetime,
    clock: Clock,
    timeout: float = DEFAULT_TIMEOUT,
    interval: float = DEFAULT_INTERVAL,
    attempts: int = DEFAULT_ATTEMPTS,
) -> Code:
    """Look for a fresh code until one arrives or a bound is reached.

    ``fetch`` receives the step's start time and returns every code it can see. Codes received
    before ``since`` are ignored, so a code from the previous step cannot be mistaken for this one.

    The bounds are all enforced, and the first one reached wins:

    * ``interval`` - seconds between looks;
    * ``timeout`` - total seconds spent looking;
    * ``attempts`` - total number of looks.

    The first look happens immediately: a code that is already waiting is returned without a
    sleep. A code that is present but expired raises :class:`OtpExpired`; an empty inbox that never
    fills raises :class:`OtpTimeout` with the number of looks it made.
    """
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    if interval <= 0:
        raise ValueError("interval must be positive")
    if attempts < 1:
        raise ValueError("attempts must be at least one")

    start = _aware(since)
    deadline = clock.monotonic() + timeout
    looks = 0
    latest_expired: Code | None = None

    while True:
        looks += 1
        for code in fetch(start):
            if code.received_at < start:
                continue
            if code.fresh(clock.now()):
                return code
            if latest_expired is None or code.expires_at > latest_expired.expires_at:
                latest_expired = code

        if latest_expired is not None:
            late = latest_expired.age(clock.now()).total_seconds()
            raise OtpExpired(
                f"the only code found expired {late:.0f}s after it arrived; "
                "ask the site for a new one"
            )

        if looks >= attempts:
            raise OtpTimeout(
                f"no code arrived after {looks} look(s); ask the site to send one again"
            )

        remaining = deadline - clock.monotonic()
        if remaining <= 0:
            raise OtpTimeout(
                f"no code arrived within {timeout:.0f}s after {looks} look(s); "
                "ask the site to send one again"
            )

        clock.sleep(min(interval, remaining))
