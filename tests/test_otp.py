from __future__ import annotations

from datetime import timedelta

import pytest

from consent_signup.clock import FakeClock
from consent_signup.failures import lookup
from consent_signup.otp import (
    Code,
    CodeConsumed,
    OtpError,
    OtpExpired,
    OtpTimeout,
    extract_code,
    wait_for_code,
)

TTL = timedelta(minutes=10)


def make(
    clock: FakeClock, value: str = "123456", *, ttl: timedelta = TTL, **kwargs: object
) -> Code:
    received = clock.now()
    return Code(
        value=value,
        received_at=received,
        expires_at=received + ttl,
        **kwargs,  # type: ignore[arg-type]
    )


# ---------------------------------------------------------------- the code object


def test_a_code_masks_its_value_in_every_representation() -> None:
    clock = FakeClock()
    code = make(clock, "864213")
    assert "864213" not in repr(code)
    assert "864213" not in str(code)
    assert code.masked == "\u2022\u2022\u2022\u2022\u2022\u2022"


def test_a_code_is_fresh_inside_its_window_only() -> None:
    clock = FakeClock()
    code = make(clock)
    assert code.fresh(clock.now())
    clock.advance(TTL.total_seconds() - 1)
    assert code.fresh(clock.now())
    clock.advance(1)
    assert not code.fresh(clock.now())


def test_consuming_a_code_works_once() -> None:
    clock = FakeClock()
    code = make(clock, "445566")
    assert code.consume(clock.now()) == "445566"
    with pytest.raises(CodeConsumed) as caught:
        code.consume(clock.now())
    assert caught.value.code == "E-OTP-CONSUMED"


def test_consuming_an_expired_code_is_expired_not_consumed() -> None:
    clock = FakeClock()
    code = make(clock)
    clock.advance(TTL.total_seconds() + 1)
    with pytest.raises(OtpExpired) as caught:
        code.consume(clock.now())
    assert caught.value.code == "E-OTP-EXPIRED"
    assert not code.consumed


def test_a_code_rejects_non_digits_and_bad_lengths() -> None:
    clock = FakeClock()
    with pytest.raises(ValueError):
        make(clock, "12ab56")
    with pytest.raises(ValueError):
        make(clock, "123")
    with pytest.raises(ValueError):
        make(clock, "123456789")


def test_a_code_cannot_expire_before_it_arrives() -> None:
    clock = FakeClock()
    with pytest.raises(ValueError):
        Code(value="123456", received_at=clock.now(), expires_at=clock.now() - timedelta(1))


# ---------------------------------------------------------------- extraction


def test_extract_prefers_a_code_next_to_a_hint() -> None:
    body = "Your order 4821 shipped. Your verification code is 902144. It expires soon."
    assert extract_code(body) == "902144"


def test_extract_ignores_a_bare_year() -> None:
    assert extract_code("Copyright 2026 Example Ltd. All rights reserved.") is None


def test_extract_accepts_a_bare_number_when_nothing_better_exists() -> None:
    assert extract_code("Reference 55219 for your records.") == "55219"


def test_extract_strips_html_tags() -> None:
    html = "<p>Your code is <b>778812</b></p>"
    assert extract_code(html) == "778812"


def test_extract_returns_none_without_a_number() -> None:
    assert extract_code("Welcome aboard, friend.") is None
    assert extract_code("") is None


def test_extract_does_not_take_part_of_a_longer_number() -> None:
    assert extract_code("Card 1234567890123456 was declined.") is None


# ---------------------------------------------------------------- bounded polling


def test_a_waiting_code_is_returned_without_sleeping() -> None:
    clock = FakeClock()
    code = make(clock)
    seen = wait_for_code(
        lambda since: [code],
        since=clock.now(),
        clock=clock,
        timeout=120,
        interval=5,
        attempts=10,
    )
    assert seen is code
    assert clock.sleeps == []


def test_polling_sleeps_the_interval_between_looks() -> None:
    clock = FakeClock()
    calls: list[float] = []

    def fetch(since: object) -> list[Code]:
        calls.append(clock.monotonic())
        return [make(clock)] if len(calls) == 3 else []

    wait_for_code(fetch, since=clock.now(), clock=clock, timeout=60, interval=2, attempts=10)
    assert calls == [0.0, 2.0, 4.0]
    assert clock.sleeps == [2, 2]


def test_the_attempt_bound_ends_the_wait() -> None:
    clock = FakeClock()
    looks = 0

    def fetch(since: object) -> list[Code]:
        nonlocal looks
        looks += 1
        return []

    with pytest.raises(OtpTimeout) as caught:
        wait_for_code(fetch, since=clock.now(), clock=clock, timeout=1000, interval=1, attempts=3)
    assert caught.value.code == "E-OTP-TIMEOUT"
    assert looks == 3
    assert clock.monotonic() == 2


def test_the_timeout_bound_ends_the_wait() -> None:
    clock = FakeClock()
    looks = 0

    def fetch(since: object) -> list[Code]:
        nonlocal looks
        looks += 1
        return []

    with pytest.raises(OtpTimeout):
        wait_for_code(fetch, since=clock.now(), clock=clock, timeout=10, interval=6, attempts=1000)
    assert clock.monotonic() == 10
    assert looks == 3


def test_a_code_from_before_the_step_is_ignored() -> None:
    clock = FakeClock()
    old = make(clock, "111111")
    clock.advance(60)
    step_start = clock.now()

    with pytest.raises(OtpTimeout):
        wait_for_code(
            lambda since: [old],
            since=step_start,
            clock=clock,
            timeout=4,
            interval=2,
            attempts=5,
        )


def test_an_expired_code_is_reported_as_expired() -> None:
    clock = FakeClock()
    code = make(clock, ttl=timedelta(minutes=1))
    clock.advance(120)
    with pytest.raises(OtpExpired) as caught:
        wait_for_code(
            lambda since: [code],
            since=code.received_at,
            clock=clock,
            timeout=10,
            interval=2,
            attempts=5,
        )
    assert caught.value.code == "E-OTP-EXPIRED"
    assert "expired" in str(caught.value)


def test_a_fresh_code_wins_over_an_expired_one() -> None:
    clock = FakeClock()
    expired = make(clock, "111111", ttl=timedelta(minutes=1))
    clock.advance(120)
    fresh = make(clock, "222222")
    seen = wait_for_code(
        lambda since: [expired, fresh],
        since=clock.now(),
        clock=clock,
        timeout=10,
        interval=2,
        attempts=5,
    )
    assert seen is fresh


@pytest.mark.parametrize(
    "kwargs",
    [
        {"timeout": 0},
        {"timeout": -1},
        {"interval": 0},
        {"interval": -1},
        {"attempts": 0},
    ],
)
def test_bad_bounds_are_refused(kwargs: dict[str, float]) -> None:
    clock = FakeClock()
    with pytest.raises(ValueError):
        wait_for_code(
            lambda since: [],
            since=clock.now(),
            clock=clock,
            **kwargs,  # type: ignore[arg-type]
        )


# ---------------------------------------------------------------- taxonomy


def test_every_otp_error_code_exists_in_the_taxonomy() -> None:
    for code in ("E-OTP-EXPIRED", "E-OTP-INVALID", "E-OTP-TIMEOUT", "E-OTP-CONSUMED"):
        assert lookup(code).code == code
    assert issubclass(OtpError, RuntimeError)
