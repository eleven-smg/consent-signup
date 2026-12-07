"""Structural capture of the pages an operator reaches (#14, #12).

The recorder is the tool that turns a live pass into *facts*: for each page the operator arrives
at, which inputs and buttons are on screen, what stable attributes they carry, and which CSS
candidate the registry could adopt. It never types, never clicks and never saves a value.

Three rules keep a capture safe to commit:

* **no values** - an input's ``value`` is never read, so a typed address cannot reach disk;
* **no page text** - only the page-state *reason* (a fixed sentence) is stored, never the body;
* **no query string** - the URL is cut at ``?`` and ``#``, because a flow URL can carry a token.

A candidate is only proposed when it is unambiguous on that page and stable by nature. An
autocomplete token or a ``data-testid`` is trusted; an ``id`` is flagged as fragile because X
generates them per render.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from ..clock import Clock, SystemClock
from .pages import PageSignal, classify

#: Longest page title kept. A title can contain an account name; it is bounded, not ignored.
TITLE_LIMIT = 120

#: Attributes that survive a re-render. A candidate is only proposed from these.
STABLE_ATTRIBUTES: tuple[str, ...] = ("data-testid", "name", "autocomplete")

#: A slug is what the capture file is named after, so it must be filesystem-safe.
SLUG = re.compile(r"[^a-z0-9]+")


class PageReader(Protocol):
    """What the recorder needs from a browser: one structural snapshot, no actions."""

    def snapshot(self) -> dict[str, Any]: ...


@dataclass(frozen=True)
class FieldFact:
    """One input, textarea or select, described without its contents."""

    tag: str
    type: str
    name: str
    element_id: str
    autocomplete: str
    testid: str
    aria_label: str
    placeholder: str
    label: str
    visible: bool
    position: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "tag": self.tag,
            "type": self.type,
            "name": self.name,
            "element_id": self.element_id,
            "autocomplete": self.autocomplete,
            "data_testid": self.testid,
            "aria_label": self.aria_label,
            "placeholder": self.placeholder,
            "label": self.label,
            "visible": self.visible,
            "position": self.position,
        }

    def candidates(self) -> tuple[str, ...]:
        """CSS candidates in preference order, stable attributes first.

        An ``id`` is never proposed, even when it looks readable: X and React generate them per
        render, so a capture that trusted one would produce a selector that works once. The id is
        still recorded in the fact, so a human can weigh it deliberately.
        """
        out: list[str] = []
        if self.testid:
            out.append(f'[data-testid="{self.testid}"]')
        if self.name:
            out.append(f'{self.tag}[name="{self.name}"]')
        if self.autocomplete:
            out.append(f'input[autocomplete="{self.autocomplete}"]')
        if self.label:
            out.append(f'[aria-label="{self.label}"]')
        return tuple(out)


@dataclass(frozen=True)
class ButtonFact:
    """One button or role=button, described by the text a human reads."""

    tag: str
    text: str
    role: str
    aria_label: str
    testid: str
    visible: bool
    disabled: bool
    in_button: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "tag": self.tag,
            "text": self.text,
            "role": self.role,
            "aria_label": self.aria_label,
            "data_testid": self.testid,
            "visible": self.visible,
            "disabled": self.disabled,
        }

    def candidates(self) -> tuple[str, ...]:
        out: list[str] = []
        if self.testid:
            out.append(f'[data-testid="{self.testid}"]')
        if self.text:
            out.append(f"text={self.text}")
        if self.aria_label:
            out.append(f'[aria-label="{self.aria_label}"]')
        return tuple(out)


@dataclass(frozen=True)
class PageCapture:
    """One settled page: where it was, what it looked like, and what could be adopted."""

    url: str
    title: str
    page: str
    reason: str
    fields: tuple[FieldFact, ...]
    buttons: tuple[ButtonFact, ...]
    fingerprint: str
    taken_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "title": self.title,
            "page": self.page,
            "reason": self.reason,
            "fingerprint": self.fingerprint,
            "taken_at": self.taken_at,
            "fields": [item.to_dict() for item in self.fields],
            "buttons": [item.to_dict() for item in self.buttons],
            "candidates": {
                f"field-{item.position}": list(item.candidates()) for item in self.fields
            },
            "button_candidates": {
                f"button-{index}": list(item.candidates())
                for index, item in enumerate(self.buttons)
            },
        }

    @property
    def slug(self) -> str:
        """A short, filesystem-safe label derived from the classified page."""
        cleaned = SLUG.sub("-", self.page.lower()).strip("-")
        return cleaned or "page"


def strip_query(url: str) -> str:
    """Drop the query and fragment. A flow URL can carry a token; a capture never keeps one."""
    return url.split("#", 1)[0].split("?", 1)[0]


def _text(value: object, limit: int = 200) -> str:
    return str(value or "")[:limit].strip()


def _field(raw: dict[str, Any], position: int) -> FieldFact:
    return FieldFact(
        tag=_text(raw.get("tag"), 20).lower(),
        type=_text(raw.get("type"), 40).lower(),
        name=_text(raw.get("name")),
        element_id=_text(raw.get("element_id")),
        autocomplete=_text(raw.get("autocomplete"), 80),
        testid=_text(raw.get("data_testid")),
        aria_label=_text(raw.get("aria_label")),
        placeholder=_text(raw.get("placeholder")),
        label=_text(raw.get("label")),
        visible=bool(raw.get("visible", True)),
        position=position,
    )


def _button(raw: dict[str, Any]) -> ButtonFact:
    return ButtonFact(
        tag=_text(raw.get("tag"), 20).lower(),
        text=_text(raw.get("text")),
        role=_text(raw.get("role"), 40),
        aria_label=_text(raw.get("aria_label")),
        testid=_text(raw.get("data_testid")),
        visible=bool(raw.get("visible", True)),
        disabled=bool(raw.get("disabled", False)),
    )


def fingerprint(url: str, fields: tuple[FieldFact, ...], buttons: tuple[ButtonFact, ...]) -> str:
    """A stable hash of the structure, so a poll only saves a page once."""
    parts = [strip_query(url)]
    parts.extend(
        "|".join(
            (
                item.tag,
                item.type,
                item.name,
                item.element_id,
                item.autocomplete,
                item.testid,
                item.aria_label,
                item.label,
                str(item.visible),
            )
        )
        for item in fields
    )
    parts.extend(
        "|".join((item.tag, item.text, item.role, item.aria_label, item.testid, str(item.disabled)))
        for item in buttons
    )
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:16]


def capture(raw: dict[str, Any], *, taken_at: str) -> PageCapture:
    """Turn one raw browser snapshot into a value-only capture.

    An unexpected shape is refused, never half-read: a partial capture would silently become a
    selector that was never really seen.
    """
    if not isinstance(raw, dict):
        raise ValueError("the browser returned an invalid page snapshot")
    fields_raw = raw.get("fields")
    buttons_raw = raw.get("buttons")
    if not isinstance(fields_raw, list) or not isinstance(buttons_raw, list):
        raise ValueError("a page snapshot needs a fields list and a buttons list")

    fields = tuple(
        _field(item, position) for position, item in enumerate(fields_raw) if isinstance(item, dict)
    )
    buttons = tuple(_button(item) for item in buttons_raw if isinstance(item, dict))
    url = strip_query(_text(raw.get("url"), 500))
    title = _text(raw.get("title"), TITLE_LIMIT)
    page_text = _text(raw.get("text"), 4000)
    if url or title or page_text:
        verdict = classify(PageSignal(url=_text(raw.get("url"), 500), title=title, text=page_text))
        state, reason = verdict.state.value, verdict.reason
    else:
        # A blank page is not an error: a fresh tab before navigation looks exactly like this.
        state, reason = "unknown", "the page is blank; nothing has been drawn yet"

    return PageCapture(
        url=url,
        title=title,
        page=state,
        reason=reason,
        fields=fields,
        buttons=buttons,
        fingerprint=fingerprint(url, fields, buttons),
        taken_at=taken_at,
    )


def write_capture(directory: Path, capture_value: PageCapture, index: int) -> Path:
    """Write one capture as ``capture-NN-<page>.json`` and return the path."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"capture-{index:02d}-{capture_value.slug}.json"
    path.write_text(
        json.dumps(capture_value.to_dict(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return path


@dataclass
class RecordResult:
    """What a recording run produced, for the CLI and for a test."""

    captures: list[PageCapture] = field(default_factory=list)
    paths: list[Path] = field(default_factory=list)
    polls: int = 0

    @property
    def count(self) -> int:
        return len(self.captures)


def run_recorder(
    reader: PageReader,
    directory: Path,
    *,
    minutes: float,
    poll: float = 1.5,
    settle: int = 2,
    clock: Clock | None = None,
) -> RecordResult:
    """Poll until the budget runs out, saving each settled page once.

    A page counts as settled when ``settle`` consecutive polls agree on its structure. Requiring
    agreement is what stops a half-drawn page from becoming a selector: X paints the form in
    pieces and the Continue control swaps from a div to a button once the field has a value.
    """
    if minutes <= 0 or poll <= 0 or settle < 1:
        raise ValueError("a recording needs minutes > 0, poll > 0 and settle >= 1")

    tick = clock or SystemClock()
    deadline = tick.monotonic() + minutes * 60
    result = RecordResult()
    last_fingerprint = ""
    pending = ""
    agreed = 0
    index = 0

    while tick.monotonic() < deadline:
        raw = reader.snapshot()
        stamp = tick.now().isoformat(timespec="seconds")
        current = capture(raw, taken_at=stamp)
        result.polls += 1
        if current.fingerprint == pending:
            agreed += 1
        else:
            pending = current.fingerprint
            agreed = 1
        if agreed >= settle and current.fingerprint != last_fingerprint:
            index += 1
            result.paths.append(write_capture(directory, current, index))
            result.captures.append(current)
            last_fingerprint = current.fingerprint
        if tick.monotonic() < deadline:
            tick.sleep(poll)
    return result


def render_record(result: RecordResult, directory: Path) -> str:
    """A short report: how many pages, where they were, and what each one offered."""
    lines = [f"captured {result.count} page(s) in {directory} after {result.polls} poll(s)"]
    if not result.count:
        lines.append("no page settled; keep the window open longer or move through the flow")
        return "\n".join(lines)
    for number, item in enumerate(result.captures, 1):
        lines.append(f"{number}. {item.page}  {item.url}")
        lines.append(f"   {len(item.fields)} field(s), {len(item.buttons)} control(s)")
        for value in item.fields:
            proposed = value.candidates()
            best = proposed[0] if proposed else "no stable candidate; needs a hand"
            lines.append(f"   field  {value.type or value.tag:<10} {best}")
        for control in item.buttons:
            proposed = control.candidates()
            best = proposed[0] if proposed else "no stable candidate"
            state = "disabled" if control.disabled else "enabled"
            lines.append(f"   button {control.text[:24]:<24} {state:<8} {best}")
    return "\n".join(lines)
