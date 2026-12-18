"""Shared test doubles (#12): one page, one driver, no browser anywhere.

``FakePage`` is the page: it owns the URL, whether the field is there, what the control looks
like, and what a click does. ``PageDriver`` adapts it to the same :class:`~consent_signup.browser.
driver.Driver` interface ``PlaywrightDriver`` implements, so the step logic runs unchanged against
a fixture.

``FakeClock`` already lives in :mod:`consent_signup.clock`. There is exactly one in the project,
and this module does not add a second: a wait tested against a different clock than the code uses
would prove nothing.

Nothing here reads a real page, a network or a browser. ``tests/fixtures/README.md`` explains how
to trim a real page into a fixture when one becomes available.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from consent_signup.browser.captcha import CaptchaObservation, ContainerSignal, FrameSignal
from consent_signup.browser.driver import CONTINUE_TEXT, ControlState
from consent_signup.browser.pages import PageSignal

#: The text X's 2026 signup entry shows. It names the state without a URL rule.
ENTRY_TEXT = "Create your account. Phone, email, or username. Date of birth."

#: The second half of the live gate. A human types it, so a stray export cannot start a browser.
LIVE_ACK = "i-am-watching"


def live_ready() -> bool:
    """True only when both halves of the live gate are set."""
    return (
        bool(os.environ.get("CONSENT_LIVE_URL")) and os.environ.get("CONSENT_LIVE_ACK") == LIVE_ACK
    )


@dataclass
class FakePage:
    """A page described by data. Every call that could touch a real page is recorded."""

    url: str = ""
    title: str = "X. It's what's happening / X"
    text: str = ENTRY_TEXT
    field_present: bool = True
    control: ControlState = ControlState.ENABLED
    captcha_frames: list[FrameSignal] = field(default_factory=list)
    captcha_containers: list[ContainerSignal] = field(default_factory=list)
    #: What the page shows after a click. ``None`` keeps ``text`` unchanged.
    after_click: str | None = None
    typed: list[tuple[str, str]] = field(default_factory=list)
    waited: list[str] = field(default_factory=list)
    clicks: list[str] = field(default_factory=list)
    shots: list[Path] = field(default_factory=list)
    closed: bool = False

    def open(self, url: str) -> None:
        self.url = url

    def current_url(self) -> str:
        return self.url

    def read(self) -> PageSignal:
        return PageSignal(url=self.url, title=self.title, text=self.text)

    def wait_for(self, selector: str, *, timeout_ms: int = 15000) -> bool:
        self.waited.append(selector)
        return self.field_present

    def type_into(self, selector: str, value: str) -> None:
        self.typed.append((selector, value))

    def click_text(self, text: str) -> None:
        if self.control is not ControlState.ENABLED:
            raise AssertionError(f"clicked {text!r} while the control was {self.control.value}")
        self.clicks.append(text)
        if self.after_click is not None:
            self.text = self.after_click

    def screenshot(self, path: Path) -> None:
        self.shots.append(path)

    def close(self) -> None:
        self.closed = True


class PageDriver:
    """The driver interface over a :class:`FakePage`. The step code cannot tell the difference."""

    def __init__(self, page: FakePage) -> None:
        self.page = page

    def open(self, url: str) -> None:
        self.page.open(url)

    def signal(self) -> PageSignal:
        return self.page.read()

    def captcha_observation(self, *, timed_out: bool = False) -> CaptchaObservation:
        return CaptchaObservation(
            page=self.page.read(),
            frames=tuple(self.page.captcha_frames),
            containers=tuple(self.page.captcha_containers),
            timed_out=timed_out,
        )

    def wait_for(self, selector: str, *, timeout_ms: int = 15000) -> bool:
        return self.page.wait_for(selector, timeout_ms=timeout_ms)

    def fill(self, selector: str, value: str) -> None:
        self.page.type_into(selector, value)

    def control(self, text: str, *, timeout_ms: int = 15000) -> ControlState:
        if text != CONTINUE_TEXT:
            return ControlState.ABSENT
        return self.page.control

    def click(self, text: str) -> None:
        self.page.click_text(text)

    def settle(self, previous: PageSignal, *, timeout_ms: int = 15000) -> PageSignal:
        return self.page.read()

    def screenshot(self, path: Path) -> None:
        self.page.screenshot(path)

    def close(self) -> None:
        self.page.close()


__all__ = ["ENTRY_TEXT", "LIVE_ACK", "FakePage", "PageDriver", "live_ready"]
