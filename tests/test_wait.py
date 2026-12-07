from __future__ import annotations

import re
from pathlib import Path

import pytest

from consent_signup.clock import FakeClock
from consent_signup.failures import lookup
from consent_signup.wait import WaitTimeout, wait_until

SRC = Path(__file__).resolve().parents[1] / "src" / "consent_signup"


def test_a_true_predicate_returns_without_sleeping() -> None:
    clock = FakeClock()
    assert wait_until(lambda: "ready", timeout=10, reason="the page", clock=clock) == "ready"
    assert clock.sleeps == []


def test_the_wait_polls_until_the_predicate_is_true() -> None:
    clock = FakeClock()
    calls: list[int] = []

    def predicate() -> str | None:
        calls.append(1)
        return "field" if len(calls) == 3 else None

    assert wait_until(predicate, timeout=10, reason="the field", poll=1, clock=clock) == "field"
    assert len(calls) == 3
    assert clock.sleeps == [1, 1]


def test_the_timeout_is_a_typed_error_that_names_the_wait() -> None:
    clock = FakeClock()
    with pytest.raises(WaitTimeout) as caught:
        wait_until(lambda: None, timeout=10, reason="the sign-in field", poll=3, clock=clock)
    error = caught.value
    assert error.code == "E-SESSION-LOST"
    assert "the sign-in field" in str(error)
    assert "did not happen within 10s" in str(error)
    assert lookup("E-SESSION-LOST").recovery in str(error)
    assert clock.monotonic() == 10


def test_a_caller_can_choose_the_failure_code() -> None:
    clock = FakeClock()
    with pytest.raises(WaitTimeout) as caught:
        wait_until(
            lambda: None,
            timeout=5,
            reason="the challenge",
            poll=1,
            clock=clock,
            code="E-CHALLENGE-PRESENT",
        )
    assert caught.value.code == "E-CHALLENGE-PRESENT"


def test_a_browser_selector_wait_never_crashes_on_an_unknown_code() -> None:
    clock = FakeClock()
    with pytest.raises(WaitTimeout) as caught:
        wait_until(
            lambda: None,
            timeout=5,
            reason="the 'Continue' control to enable",
            poll=1,
            clock=clock,
            code="E-BROWSER-SELECTOR",
        )

    assert caught.value.code == "E-BROWSER-SELECTOR"
    assert "did not appear" in str(caught.value)


def test_the_timeout_hook_runs_before_the_error() -> None:
    clock = FakeClock()
    seen: list[str] = []
    with pytest.raises(WaitTimeout):
        wait_until(
            lambda: None,
            timeout=2,
            reason="the page",
            poll=1,
            clock=clock,
            on_timeout=lambda: seen.append("recorded"),
        )
    assert seen == ["recorded"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"timeout": 0, "reason": "x"},
        {"timeout": -1, "reason": "x"},
        {"timeout": 5, "reason": "x", "poll": 0},
        {"timeout": 5, "reason": "x", "poll": -1},
        {"timeout": 5, "reason": "   "},
    ],
)
def test_a_wait_without_a_sane_bound_is_refused(kwargs: dict[str, object]) -> None:
    clock = FakeClock()
    with pytest.raises(ValueError):
        wait_until(lambda: None, clock=clock, **kwargs)  # type: ignore[arg-type]


def test_every_timeout_names_a_known_failure_code() -> None:
    from consent_signup.failures import TIMEOUTS

    for code, waiting, bound, why in TIMEOUTS:
        assert lookup(code).code == code
        assert waiting and bound and why


# ---------------------------------------------------------------- the static rule


def test_no_bare_sleep_outside_the_clock() -> None:
    """A wait that cannot fail is a hang. The clock is the only place allowed to block."""
    pattern = re.compile(r"(?:time\.sleep|(?<![\w.])sleep)\s*\(")
    offenders: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        if path.name == "clock.py":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if pattern.search(line):
                offenders.append(f"{path.relative_to(SRC)}:{number}: {stripped}")
    assert offenders == [], "use clock.sleep() or an injected sleep=, not a bare sleep"


def test_the_scan_would_catch_a_planted_sleep(tmp_path: Path) -> None:
    planted = tmp_path / "planted.py"
    planted.write_text("import time\n\ntime.sleep(5)\n", encoding="utf-8")
    pattern = re.compile(r"(?:time\.sleep|(?<![\w.])sleep)\s*\(")
    assert any(pattern.search(line) for line in planted.read_text(encoding="utf-8").splitlines())
