"""The visible browser driver (#6).

One headed window, one profile, one page. It does exactly what the caller asks: open a URL, fill
a field, and press a named control. It never submits on its own.

The decision layer stays pure. :func:`choose_control` takes the facts a page reports and returns
one of three states; the Playwright adapter only supplies those facts. That is how the rule is
tested without opening a window.

Two rules from the live pass are encoded here:

* a control is **enabled** only when its visible text sits inside a ``<button>``. X renders the
  disabled Continue as a styled ``div`` and swaps in a real ``button`` when the field has a value.
  A driver that clicked the text would click a dead element and hang;
* two visible matches are never resolved by preference. They raise ``E-SELECTOR-MOVED`` and the
  operator finishes the page by hand.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import Any, Protocol, cast

from ..consent import Action, ActionKind, ConsentGate
from ..state import Run
from ..wait import WaitTimeout, wait_until
from .captcha import CaptchaObservation, detect_captcha
from .errors import E_BROWSER_NO_DRIVER, E_BROWSER_SELECTOR, E_HEADLESS, BrowserError
from .fields import FieldMoved
from .pages import BLOCKING_STATES, PageSignal, PageState, classify
from .selectors import SELECTORS, require_ready

#: Where the tool starts. A caller may pass another URL.
SIGNUP_URL = "https://x.com/i/flow/signup"

#: The visible control that accepts the address on X's entry page.
CONTINUE_TEXT = "Continue"

#: How long the driver waits for a field or a control before it hands the step over.
DEFAULT_TIMEOUT_MS = 15_000


class ControlState(str, Enum):
    """What a named control is doing right now."""

    ENABLED = "enabled"
    DISABLED = "disabled"
    ABSENT = "absent"


@dataclass(frozen=True)
class ControlFact:
    """What a page reports about one text match. No interpretation, no clicking."""

    visible: bool
    in_button: bool


class Driver(Protocol):
    """The five page operations the email step needs. A fake implements this in tests."""

    def open(self, url: str) -> None: ...

    def signal(self) -> PageSignal: ...

    def captcha_observation(self, *, timed_out: bool = False) -> CaptchaObservation: ...

    def wait_for(self, selector: str, *, timeout_ms: int = DEFAULT_TIMEOUT_MS) -> bool: ...

    def fill(self, selector: str, value: str) -> None: ...

    def control(self, text: str, *, timeout_ms: int = DEFAULT_TIMEOUT_MS) -> ControlState: ...

    def click(self, text: str) -> None: ...

    def settle(
        self, previous: PageSignal, *, timeout_ms: int = DEFAULT_TIMEOUT_MS
    ) -> PageSignal: ...

    def screenshot(self, path: Path) -> None: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class StepResult:
    """What one step did, in a form the map and the CLI can render."""

    step: str
    page: str
    reason: str
    filled: bool
    control: str
    submitted: bool
    note: str
    screenshot: str = ""

    @property
    def ready(self) -> bool:
        """The step reached an enabled control and did not land on a blocking page."""
        if self.control != ControlState.ENABLED.value:
            return False
        try:
            state = PageState(self.page)
        except ValueError:
            return True
        return state not in BLOCKING_STATES

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "page": self.page,
            "reason": self.reason,
            "filled": self.filled,
            "control": self.control,
            "submitted": self.submitted,
            "note": self.note,
            "screenshot": self.screenshot,
        }


def choose_control(
    facts: list[ControlFact] | tuple[ControlFact, ...], *, text: str
) -> ControlState:
    """Decide one control's state from what the page reported.

    Zero visible matches is ``absent``. One visible match is ``enabled`` only when it sits inside
    a button. Two visible matches is a refusal, never a guess.
    """
    visible = [fact for fact in facts if fact.visible]
    if len(visible) > 1:
        raise FieldMoved(
            f"{len(visible)} visible controls match {text!r}; the page needs a hand and the "
            "registry needs a narrower rule"
        )
    if not visible:
        return ControlState.ABSENT
    return ControlState.ENABLED if visible[0].in_button else ControlState.DISABLED


def selector_value(name: str) -> str:
    """The recorded value for one checklist entry, refusing an unverified one."""
    for selector in SELECTORS:
        if selector.name == name:
            if not selector.ready:
                raise BrowserError(
                    f"selector {name!r} is not verified yet; record it on a live page before "
                    "driving (#14)",
                    code=E_BROWSER_SELECTOR,
                )
            return selector.value
    raise BrowserError(f"no selector named {name!r} in the checklist", code=E_BROWSER_SELECTOR)


def run_email_step(
    driver: Driver,
    *,
    url: str = SIGNUP_URL,
    address: str = "",
    submit: bool = False,
    run: Run | None = None,
    gate: ConsentGate | None = None,
    action: Action | None = None,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
) -> StepResult:
    """Open the page, fill the address and stop before submit unless consent was issued.

    A take-over state, a missing field or a control that never enables is a ``waiting`` result,
    not an exception. The operator looks at the page; the driver does not guess.
    """
    require_ready("email")
    if submit and not address.strip():
        raise ValueError("a submit needs an address to submit")
    if submit and (run is None or gate is None or action is None):
        raise ValueError("a submit needs a run, a consent gate and an issued action")

    field_selector = selector_value("email_input")
    driver.open(url)

    # Wait for the field before naming the page. X shows a spinner for several seconds on a cold
    # profile; classifying that spinner would hand every run over before it started. If a challenge
    # replaces the field, the wait ends and the classification below names it.
    appeared = driver.wait_for(field_selector, timeout_ms=timeout_ms)
    observation = driver.captcha_observation(timed_out=not appeared)
    challenge = detect_captcha(observation)
    verdict = classify(observation.page)
    if challenge.present:
        return StepResult(
            step="email",
            page="challenge",
            reason=challenge.reason,
            filled=False,
            control=ControlState.ABSENT.value,
            submitted=False,
            note=(
                "the operator has the page; check the visible challenge, then resume. "
                "Nothing inside it was clicked"
            ),
        )
    if verdict.needs_takeover or verdict.is_unknown:
        return StepResult(
            step="email",
            page=verdict.state.value,
            reason=verdict.reason,
            filled=False,
            control=ControlState.ABSENT.value,
            submitted=False,
            note="the operator has the page; finish it by hand, then resume",
        )
    if verdict.stops:
        return StepResult(
            step="email",
            page=verdict.state.value,
            reason=verdict.reason,
            filled=False,
            control=ControlState.ABSENT.value,
            submitted=False,
            note=(
                "the page stops the run; nothing was filled or clicked, and the run does not "
                "report success"
            ),
        )

    if address:
        driver.fill(field_selector, address)

    control = driver.control(CONTINUE_TEXT, timeout_ms=timeout_ms)
    if control is not ControlState.ENABLED:
        return StepResult(
            step="email",
            page=verdict.state.value,
            reason=verdict.reason,
            filled=bool(address),
            control=control.value,
            submitted=False,
            note=(
                f"the {CONTINUE_TEXT!r} control is {control.value}; "
                "take over if the page looks stuck"
            ),
        )

    if not submit:
        return StepResult(
            step="email",
            page=verdict.state.value,
            reason=verdict.reason,
            filled=bool(address),
            control=control.value,
            submitted=False,
            note="the address is in the field and the control is enabled; submit withheld",
        )

    # The gate is the last check, not the first: a disabled control never reaches it, and a
    # missing or stale action raises instead of clicking.
    assert run is not None and gate is not None and action is not None
    gate.require(action, run=run, step="email", kind=ActionKind.SUBMIT)
    driver.click(CONTINUE_TEXT)

    # X's onboarding is a single-page app: the click returns before the page changes and the
    # refusal or code screen arrives about a second later. Wait, bounded, for the page to leave
    # the state it was in before the click instead of naming the stale form as the result.
    after = classify(driver.settle(observation.page, timeout_ms=timeout_ms))
    if after.stops:
        note = "submitted once; the page stopped the signup and the run does not report success"
    elif after.needs_takeover or after.is_unknown:
        note = "submitted once; the operator has the page"
    else:
        note = "submitted once, with the operator's action; the page was re-read afterwards"
    return StepResult(
        step="email",
        page=after.state.value,
        reason=after.reason,
        filled=True,
        control=control.value,
        submitted=True,
        note=note,
    )


class PlaywrightDriver:
    """The real headed adapter. Playwright is imported only when a window is actually opened."""

    def __init__(
        self,
        context: Any,
        page: Any,
        *,
        channel: str,
        version: str,
        playwright: Any,
    ) -> None:
        self._context = context
        self.page = page
        self.channel = channel
        self.version = version
        self._playwright = playwright

    @classmethod
    def launch(
        cls,
        *,
        profile_dir: str | Path,
        headless: bool = False,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        proxy: dict[str, str] | None = None,
        record_video_dir: str | Path | None = None,
    ) -> PlaywrightDriver:
        """Open one headed window, bundled Chromium first and installed Chrome second.

        ``proxy`` is the context-level shape from
        :meth:`consent_signup.egress_health.EgressChoice.playwright_proxy`; it is ``None`` for a
        direct route, and system proxy settings are never touched.

        ``record_video_dir`` records the page into WebM files inside that directory. It is the
        evidence switch for a live pass (#14): the video stays local under ``.runs/`` and is never
        committed. The recording is flushed when the context closes, which ``close()`` already does.

        A headless request is refused before Playwright is imported, so there is no path to an
        invisible browser even if a caller passes ``headless=True`` by mistake.
        """
        if headless:
            raise BrowserError(
                "this tool never runs headless: the window must stay visible so you can see and "
                "stop what is happening (see #43)",
                code=E_HEADLESS,
            )
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # pragma: no cover - the extra is optional
            raise BrowserError(
                'the browser extra is not installed: pip install -e ".[browser]"',
                code=E_BROWSER_NO_DRIVER,
            ) from exc

        target = Path(profile_dir)
        target.mkdir(parents=True, exist_ok=True)
        playwright = sync_playwright().start()
        failures: list[str] = []

        for channel in (None, "chrome"):
            try:
                context = playwright.chromium.launch_persistent_context(
                    user_data_dir=str(target),
                    headless=headless,
                    channel=channel,
                    viewport={"width": 1280, "height": 900},
                    timeout=timeout_ms,
                    proxy=cast(Any, proxy),
                    record_video_dir=(
                        str(record_video_dir) if record_video_dir is not None else None
                    ),
                )
            except Exception as exc:  # noqa: BLE001 - each channel is tried once
                failures.append(f"{channel or 'bundled'}: {str(exc).splitlines()[0]}")
                continue
            page = context.pages[0] if context.pages else context.new_page()
            version = ""
            try:
                version = context.browser.version if context.browser else ""
            except Exception:  # noqa: BLE001 - version is informational only
                version = ""
            return cls(
                context,
                page,
                channel=channel or "bundled",
                version=version,
                playwright=playwright,
            )

        playwright.stop()
        raise BrowserError(
            "no browser could be opened; install one with `playwright install chromium` or "
            "install Chrome. Tried: " + "; ".join(failures),
            code=E_BROWSER_NO_DRIVER,
        )

    # ------------------------------------------------------------------ page

    def open(self, url: str) -> None:
        self.page.goto(url, wait_until="domcontentloaded", timeout=DEFAULT_TIMEOUT_MS)

    def alive(self) -> bool:
        """True while the window still has a page.

        The operator closing the window is the normal way a debug open ends, so this returns
        ``False`` rather than raising when the context is already gone.
        """
        try:
            return bool(self._context.pages)
        except Exception:  # noqa: BLE001 - a closed context is simply not alive
            return False

    def signal(self) -> PageSignal:
        text = self.page.evaluate("() => (document.body ? document.body.innerText : '')")
        return PageSignal(url=self.page.url, title=self.page.title(), text=str(text)[:4000])

    def captcha_observation(self, *, timed_out: bool = False) -> CaptchaObservation:
        """Read semantic frame/container facts; never enter a frame or read its source URL."""
        raw = self.page.evaluate(
            """() => {
                const visible = (el) => {
                    const style = getComputedStyle(el);
                    const box = el.getBoundingClientRect();
                    return !!(
                        (el.offsetWidth || el.offsetHeight || el.getClientRects().length) &&
                        style.visibility !== 'hidden' && style.display !== 'none' &&
                        style.opacity !== '0' && box.width > 0 && box.height > 0
                    );
                };
                const frames = [...document.getElementsByTagName('iframe')].map((el) => ({
                    role: el.getAttribute('role') || '',
                    name: el.getAttribute('aria-label') || el.getAttribute('title') || '',
                    visible: visible(el),
                }));
                const containers = [
                    ...document.querySelectorAll(
                        '[role], [aria-label], [title], [id], [data-testid]'
                    )
                ].filter((el) => el.tagName !== 'IFRAME').slice(0, 1000).map((el) => ({
                    role: el.getAttribute('role') || '',
                    name: el.getAttribute('aria-label') || el.getAttribute('title') ||
                        el.getAttribute('data-testid') || el.id || '',
                    text: (el.innerText || '').slice(0, 500),
                    visible: visible(el),
                }));
                return {frames, containers};
            }"""
        )
        if not isinstance(raw, dict):  # pragma: no cover - protects the browser boundary
            raise ValueError("the browser returned an invalid CAPTCHA observation")
        return CaptchaObservation.from_dict(
            {
                **self.signal().to_dict(),
                "frames": raw.get("frames", []),
                "containers": raw.get("containers", []),
                "timed_out": timed_out,
            }
        )

    def snapshot(self) -> dict[str, Any]:
        """Read the structure of the page: fields, controls and a signal. Never a value.

        ``value`` is deliberately absent from the returned object. The recorder is the only
        caller, and it must not be able to persist what the operator typed.
        """
        try:
            raw = self.page.evaluate(
                """() => {
                const visible = (el) => {
                    const style = getComputedStyle(el);
                    const box = el.getBoundingClientRect();
                    return !!(
                        (el.offsetWidth || el.offsetHeight || el.getClientRects().length) &&
                        style.visibility !== 'hidden' && style.display !== 'none' &&
                        style.opacity !== '0' && box.width > 0 && box.height > 0
                    );
                };
                const labelOf = (el) => {
                    const labels = el.labels ? [...el.labels] : [];
                    if (labels.length) {
                        return labels.map((item) => (item.innerText || '').trim()).join(' ');
                    }
                    if (el.id) {
                        const byFor = document.querySelector('label[for="' + el.id + '"]');
                        if (byFor) return (byFor.innerText || '').trim();
                    }
                    const ids = (el.getAttribute('aria-labelledby') || '').split(/\\s+/);
                    return ids
                        .map((id) => {
                            const node = id ? document.getElementById(id) : null;
                            return node ? (node.innerText || '').trim() : '';
                        })
                        .join(' ')
                        .trim();
                };
                const fields = [...document.querySelectorAll('input, textarea, select')].map(
                    (el) => ({
                        tag: el.tagName,
                        type: el.getAttribute('type') || '',
                        name: el.getAttribute('name') || '',
                        element_id: el.id || '',
                        autocomplete: el.getAttribute('autocomplete') || '',
                        data_testid: el.getAttribute('data-testid') || '',
                        aria_label: el.getAttribute('aria-label') || '',
                        placeholder: el.getAttribute('placeholder') || '',
                        label: labelOf(el),
                        visible: visible(el),
                    })
                );
                const buttons = [
                    ...document.querySelectorAll('button, [role="button"], [role="link"]')
                ].map((el) => ({
                    tag: el.tagName,
                    text: (el.innerText || el.textContent || '').trim().slice(0, 80),
                    role: el.getAttribute('role') || '',
                    aria_label: el.getAttribute('aria-label') || '',
                    data_testid: el.getAttribute('data-testid') || '',
                    visible: visible(el),
                    disabled: !!el.disabled || el.getAttribute('aria-disabled') === 'true',
                }));
                return {
                    url: location.href,
                    title: document.title,
                    text: document.body ? document.body.innerText : '',
                    fields,
                    buttons,
                };
            }"""
            )
        except Exception as exc:  # noqa: BLE001 - the window may have been closed
            raise BrowserError(
                "the window was closed or the page was lost while reading it",
                code=E_BROWSER_NO_DRIVER,
            ) from exc
        if not isinstance(raw, dict):  # pragma: no cover - protects the browser boundary
            raise ValueError("the browser returned an invalid page snapshot")
        return cast(dict[str, Any], raw)

    def wait_for(self, selector: str, *, timeout_ms: int = DEFAULT_TIMEOUT_MS) -> bool:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

        try:
            self.page.wait_for_selector(selector, state="visible", timeout=timeout_ms)
        except PlaywrightTimeoutError:
            return False
        return True

    def fill(self, selector: str, value: str) -> None:
        matches = self.page.locator(selector)
        count = matches.count()
        if count != 1:
            raise FieldMoved(
                f"{count} inputs match {selector!r}; the page needs a hand and the registry "
                "needs a narrower rule"
            )
        matches.first.fill(value)

    def _facts(self, text: str) -> list[ControlFact]:
        raw = self.page.evaluate(
            """(text) => {
                const nodes = [...document.querySelectorAll('p, span')].filter(
                    (el) => (el.textContent || '').trim() === text
                );
                return nodes.map((el) => {
                    const style = getComputedStyle(el);
                    const box = el.getBoundingClientRect();
                    const visible =
                        !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length) &&
                        style.visibility !== 'hidden' &&
                        style.opacity !== '0' &&
                        box.width > 0 && box.height > 0;
                    return { visible, in_button: !!el.closest('button') };
                });
            }""",
            text,
        )
        return [
            ControlFact(visible=bool(item["visible"]), in_button=bool(item["in_button"]))
            for item in raw
        ]

    def control(self, text: str, *, timeout_ms: int = DEFAULT_TIMEOUT_MS) -> ControlState:
        """Wait for the control to enable, then report the last state it reached."""
        holder: dict[str, ControlState] = {"last": ControlState.ABSENT}

        def poll() -> ControlState | None:
            state = choose_control(self._facts(text), text=text)
            holder["last"] = state
            return state if state is ControlState.ENABLED else None

        try:
            return wait_until(
                poll,
                timeout=timeout_ms / 1000,
                reason=f"the {text!r} control to enable",
                poll=0.25,
                code=E_BROWSER_SELECTOR,
            )
        except WaitTimeout:
            return holder["last"]

    def click(self, text: str) -> None:
        matches = self.page.get_by_text(text, exact=True)
        visible = [
            matches.nth(index)
            for index in range(matches.count())
            if matches.nth(index).is_visible()
        ]
        if len(visible) != 1:
            raise FieldMoved(
                f"{len(visible)} visible controls match {text!r}; the page needs a hand"
            )
        target = visible[0]
        if target.evaluate("(el) => !el.closest('button')"):
            raise FieldMoved(
                f"the visible {text!r} control is not inside a button; refusing to click a dead "
                "element"
            )
        target.click()

    def settle(self, previous: PageSignal, *, timeout_ms: int = DEFAULT_TIMEOUT_MS) -> PageSignal:
        """Wait, bounded, for the page to leave the state it was in before the click."""
        before = classify(previous).state
        holder: dict[str, PageSignal] = {"last": previous}

        def poll() -> PageSignal | None:
            current = self.signal()
            holder["last"] = current
            return current if classify(current).state is not before else None

        try:
            return wait_until(
                poll,
                timeout=timeout_ms / 1000,
                reason="the page to change after the click",
                poll=0.25,
                code=E_BROWSER_SELECTOR,
            )
        except WaitTimeout:
            return holder["last"]

    def screenshot(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.page.screenshot(path=str(path))

    def close(self) -> None:
        """Close the window, tolerating a browser the operator already closed."""
        try:
            self._context.close()
        except Exception:  # noqa: BLE001, S110 - a closed window is not a failure to report
            pass
        finally:
            self._playwright.stop()


def render_step(result: StepResult) -> str:
    """A short report for the CLI and the tour."""
    lines = [
        f"step {result.step}  page {result.page}",
        f"  {result.reason}",
        f"  address filled: {'yes' if result.filled else 'no'}",
        f"  control: {result.control}",
        f"  submitted: {'yes' if result.submitted else 'no'}",
        f"  {result.note}",
    ]
    if result.screenshot:
        lines.append(f"  screenshot: {result.screenshot}")
    return "\n".join(lines)


def with_screenshot(result: StepResult, path: str) -> StepResult:
    """Attach the screenshot path to a result without mutating the frozen object."""
    return replace(result, screenshot=path)
