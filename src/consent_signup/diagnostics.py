"""Local diagnostics bundle for a failed or stuck step (#45).

A report that says "it didn't work" cannot be acted on. This module captures the five files that
make a failure reproducible — a screenshot, the page structure, the last console lines, a small
metadata file and a README — into one folder and one zip, under ``.runs/<run_id>/diagnostics/``.

Privacy rules, all enforced here rather than by the caller:

* every ``input`` and ``textarea`` value is blanked, but the fields themselves stay, because
  selector debugging needs the structure and not the secret;
* text and attribute values pass through :func:`consent_signup.redact.redact`;
* the recorded URL keeps scheme, host and path and drops the query string and fragment;
* console lines are capped at 200 and redacted;
* events in ``meta.json`` are capped at 20 and redacted;
* the archive is refused above 10 MB and nothing is uploaded anywhere, ever.

The capture itself (page, console, screenshot) belongs to the browser layer. This module takes the
pieces as arguments, so it is testable with a fixture string and no browser.
"""

from __future__ import annotations

import html as html_module
import json
import re
import shutil
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from .redact import redact, redact_mapping

E_DIAGNOSTICS_INVALID = "E-DIAGNOSTICS-INVALID"
E_DIAGNOSTICS_TOO_BIG = "E-DIAGNOSTICS-TOO-BIG"
E_DIAGNOSTICS_NOT_FOUND = "E-DIAGNOSTICS-NOT-FOUND"

MAX_BUNDLE_BYTES = 10 * 1024 * 1024
MAX_CONSOLE_LINES = 200
MAX_EVENT_LINES = 20
MAX_SCREEN_WIDTH = 1600
BUNDLE_FILES = ("screen.png", "dom.html", "console.txt", "meta.json", "README.txt")

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


class DiagnosticsError(RuntimeError):
    """The bundle cannot be written or found."""

    code = E_DIAGNOSTICS_INVALID

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code or type(self).code


def _safe_name(value: str) -> str:
    cleaned = _SAFE_NAME.sub("_", value.strip()).strip("._")
    return cleaned[:60]


def strip_query(url: str) -> str:
    """Keep scheme, host and path; drop the query string and fragment."""
    if not url:
        return ""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


class _Sanitizer(HTMLParser):
    """Rewrite HTML with form values blanked and text redacted."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.parts: list[str] = []
        self._blank_depth = 0
        self._style_depth = 0

    def _tag(self, tag: str, attrs: list[tuple[str, str | None]], *, closed: bool) -> str:
        pieces = [tag]
        for name, value in attrs:
            if name == "value" and tag in {"input", "textarea"}:
                continue
            if value is None:
                pieces.append(name)
                continue
            safe = value if name in {"style", "class"} else redact(value)
            pieces.append(f'{name}="{html_module.escape(safe, quote=True)}"')
        body = " ".join(pieces)
        return f"<{body} />" if closed else f"<{body}>"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.parts.append(self._tag(tag, attrs, closed=False))
        if tag == "textarea":
            self._blank_depth += 1
        elif tag == "style":
            self._style_depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.parts.append(self._tag(tag, attrs, closed=True))

    def handle_endtag(self, tag: str) -> None:
        if tag == "textarea" and self._blank_depth:
            self._blank_depth -= 1
        elif tag == "style" and self._style_depth:
            self._style_depth -= 1
        self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self._blank_depth:
            return
        # CSS colour literals look like six-digit OTPs; keep style text intact.
        self.parts.append(data if self._style_depth else redact(data))

    def handle_entityref(self, name: str) -> None:
        if not self._blank_depth:
            self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if not self._blank_depth:
            self.parts.append(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        if not self._blank_depth:
            self.parts.append(f"<!--{redact(data)}-->")


def sanitize_html(html: str) -> str:
    """Blank form values, keep the structure, redact text and attributes."""
    parser = _Sanitizer()
    parser.feed(html)
    parser.close()
    return "".join(parser.parts)


def _downscale(png: bytes, max_width: int) -> bytes:
    """Downscale a PNG to at most ``max_width`` pixels. Pillow is optional."""
    from io import BytesIO

    try:
        from PIL import Image
    except Exception as exc:  # noqa: BLE001 - the extra is optional
        raise DiagnosticsError(
            "Pillow is not installed; the screenshot is stored unscaled",
            code=E_DIAGNOSTICS_INVALID,
        ) from exc

    with Image.open(BytesIO(png)) as image:
        if image.width <= max_width:
            return png
        height = max(1, round(image.height * max_width / image.width))
        resized = image.resize((max_width, height))
        buffer = BytesIO()
        resized.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()


@dataclass
class Capture:
    """Everything the browser layer collected at the moment of failure."""

    run_id: str
    step: str
    state: str = "failed"
    url: str = ""
    html: str = ""
    console: Sequence[str] = field(default_factory=tuple)
    screen: bytes | None = None
    selector_version: str = ""
    browser_version: str = ""
    viewport: tuple[int, int] | None = None
    events: Sequence[Mapping[str, Any]] = field(default_factory=tuple)
    at: datetime | None = None


@dataclass(frozen=True)
class DiagnosticsBundle:
    directory: Path
    archive: Path
    files: tuple[str, ...]
    size: int
    screen: str


def _meta(capture: Capture, *, stamp: str, screen: str) -> dict[str, Any]:
    viewport = None
    if capture.viewport is not None:
        width, height = capture.viewport
        viewport = {"width": width, "height": height}

    events = [redact_mapping(dict(item)) for item in list(capture.events)[-MAX_EVENT_LINES:]]
    return {
        "run_id": capture.run_id,
        "step": capture.step,
        "state": capture.state,
        "url": strip_query(capture.url),
        "selector_version": capture.selector_version,
        "browser_version": capture.browser_version,
        "viewport": viewport,
        "timestamp": stamp,
        "screen": screen,
        "events": events,
    }


_README = """This folder is a local diagnostics bundle for one failed or stuck step.

  screen.png   the viewport at the moment of failure, downscaled to 1600 px wide
  dom.html     the page structure with every input and textarea value blanked
  console.txt  the last 200 console messages, redacted
  meta.json    url without its query string, step, state, versions, viewport, last 20 events
  README.txt   this file

Read every file before you share it. Redaction is defence in depth, not a guarantee: the page
structure and the screenshot can still contain personal data. Nothing here was uploaded
automatically, and nothing here should be attached to a public issue without that review.
"""


def write_bundle(
    capture: Capture,
    runs_dir: str | Path = ".runs",
    *,
    max_bytes: int = MAX_BUNDLE_BYTES,
    max_width: int = MAX_SCREEN_WIDTH,
) -> DiagnosticsBundle:
    """Write the five files, then the zip. A screenshot problem never raises."""
    if not capture.run_id.strip():
        raise DiagnosticsError("a bundle needs a run id", code=E_DIAGNOSTICS_INVALID)
    if max_bytes < 1:
        raise DiagnosticsError("max_bytes must be positive", code=E_DIAGNOSTICS_INVALID)

    moment = capture.at or datetime.now(tz=timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    stamp = moment.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    step = _safe_name(capture.step) or "unknown"

    root = Path(runs_dir) / capture.run_id / "diagnostics"
    directory = root / f"{step}-{stamp}"
    directory.mkdir(parents=True, exist_ok=True)

    written: list[str] = []
    screen_status = "unavailable"

    if capture.screen:
        try:
            data = _downscale(capture.screen, max_width)
            (directory / "screen.png").write_bytes(data)
            written.append("screen.png")
            screen_status = "included"
        except Exception:  # noqa: BLE001 - a screenshot must not fail the bundle
            try:
                (directory / "screen.png").write_bytes(capture.screen)
                written.append("screen.png")
                screen_status = "raw"
            except Exception:  # noqa: BLE001
                screen_status = "unavailable"

    (directory / "dom.html").write_text(sanitize_html(capture.html), encoding="utf-8", newline="\n")
    written.append("dom.html")

    console = [redact(line) for line in list(capture.console)[-MAX_CONSOLE_LINES:]]
    (directory / "console.txt").write_text(
        "\n".join(console) + "\n", encoding="utf-8", newline="\n"
    )
    written.append("console.txt")

    meta = _meta(capture, stamp=stamp, screen=screen_status)
    (directory / "meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    written.append("meta.json")

    (directory / "README.txt").write_text(_README, encoding="utf-8", newline="\n")
    written.append("README.txt")

    total = sum(path.stat().st_size for path in directory.iterdir())
    if total > max_bytes:
        shutil.rmtree(directory, ignore_errors=True)
        raise DiagnosticsError(
            f"diagnostics bundle is {total} bytes, above the {max_bytes}-byte cap; "
            "nothing was written",
            code=E_DIAGNOSTICS_TOO_BIG,
        )

    archive = root / f"{step}-{stamp}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name in written:
            bundle.write(directory / name, arcname=name)

    size = archive.stat().st_size
    if size > max_bytes:
        archive.unlink(missing_ok=True)
        shutil.rmtree(directory, ignore_errors=True)
        raise DiagnosticsError(
            f"diagnostics archive is {size} bytes, above the {max_bytes}-byte cap",
            code=E_DIAGNOSTICS_TOO_BIG,
        )

    return DiagnosticsBundle(
        directory=directory,
        archive=archive,
        files=tuple(written),
        size=size,
        screen=screen_status,
    )


def find_bundle(runs_dir: str | Path, run_id: str) -> Path:
    """The newest archive for a run, for ``--diagnose``."""
    root = Path(runs_dir) / run_id / "diagnostics"
    if not root.is_dir():
        raise DiagnosticsError(
            f"no diagnostics for {run_id} under {root}", code=E_DIAGNOSTICS_NOT_FOUND
        )
    candidates = sorted(root.glob("*.zip"), key=lambda path: path.name)
    if not candidates:
        raise DiagnosticsError(
            f"no diagnostics archive for {run_id} under {root}", code=E_DIAGNOSTICS_NOT_FOUND
        )
    return candidates[-1]
