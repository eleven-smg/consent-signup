"""The live view: one small picture of the page a second, with input values blanked (#43).

Unattended does not mean invisible. The operator may minimise the window, but the map keeps showing
what the browser is doing, and it must never become a second place where a password or a one-time
code is displayed. So the frame is redacted **here**, before it reaches the window, the log or a
file: the rectangles the driver reports as input fields are painted over, and only then is the
picture downscaled.

Two rules shape the code:

* **Redaction happens before resizing.** Resampling first would smear the secret into neighbouring
  pixels instead of removing it.
* **No imaging library, no live view.** Pillow is an optional extra, so a missing one is a typed
  refusal (:data:`E_LIVEVIEW_NO_IMAGING`), not a traceback and not an unredacted fallback.

The provider is a callable supplied by the browser layer. Nothing here opens a browser, reads a
page or takes a screenshot; that keeps the whole component testable against a fixture image.
"""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .clock import Clock, SystemClock
from .failures import lookup

E_LIVEVIEW_NO_IMAGING = "E-LIVEVIEW-NO-IMAGING"
E_LIVEVIEW_FRAME = "E-LIVEVIEW-FRAME"

#: One frame per second is enough to see what is happening, and cheap enough to leave on.
DEFAULT_INTERVAL = 1.0

#: The panel is a thumbnail, not a second monitor.
MAX_WIDTH = 480


class LiveViewError(RuntimeError):
    """A live-view refusal with a taxonomy code."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = lookup(code).code

    def __str__(self) -> str:
        return f"{self.code}: {super().__str__()}"


@dataclass(frozen=True)
class Rect:
    """An input field's rectangle in page coordinates, as the driver reports it."""

    x: int
    y: int
    width: int
    height: int

    def box(self) -> tuple[int, int, int, int]:
        return (self.x, self.y, self.x + self.width, self.y + self.height)


@dataclass(frozen=True)
class Frame:
    """One screenshot and the rectangles that must not be shown."""

    png: bytes
    regions: tuple[Rect, ...] = ()


#: What the browser layer supplies. Returning ``None`` means "no new frame".
Provider = Callable[[], Frame | None]


def _imaging() -> Any:
    try:
        from PIL import Image, ImageDraw  # noqa: PLC0415 - an optional extra, imported on demand
    except ImportError as exc:
        raise LiveViewError(
            'the live view needs Pillow: pip install -e ".[profiles]"',
            code=E_LIVEVIEW_NO_IMAGING,
        ) from exc
    return Image, ImageDraw


def redact_frame(frame: Frame, *, max_width: int = MAX_WIDTH) -> bytes:
    """Paint over every input rectangle, then downscale. Returns PNG bytes."""
    Image, ImageDraw = _imaging()
    if max_width < 1:
        raise ValueError("max_width must be positive")
    try:
        image = Image.open(io.BytesIO(frame.png))
        image.load()
    except Exception as exc:  # noqa: BLE001 - Pillow raises several types for a broken image
        raise LiveViewError(
            "the frame is not a readable image; the live view shows nothing rather than guessing",
            code=E_LIVEVIEW_FRAME,
        ) from exc

    canvas = image.convert("RGB")
    draw = ImageDraw.Draw(canvas)
    for region in frame.regions:
        # Solid fill, deliberately not a blur: a blurred secret is still readable.
        draw.rectangle(region.box(), fill=(17, 17, 17))

    if canvas.width > max_width:
        height = max(1, round(canvas.height * max_width / canvas.width))
        canvas = canvas.resize((max_width, height))

    out = io.BytesIO()
    canvas.save(out, format="PNG")
    return out.getvalue()


class LiveView:
    """Poll a provider on the shared clock and keep the latest redacted frame."""

    def __init__(
        self,
        provider: Provider,
        *,
        clock: Clock | None = None,
        interval: float = DEFAULT_INTERVAL,
        max_width: int = MAX_WIDTH,
    ) -> None:
        if interval <= 0:
            raise ValueError("the live-view interval must be positive")
        self.provider = provider
        self.clock = clock or SystemClock()
        self.interval = interval
        self.max_width = max_width
        self.png = b""
        self.note = "no frame yet"
        self.frames = 0
        self._last_poll: float | None = None
        self._running = True

    def stop(self) -> None:
        self._running = False

    @property
    def running(self) -> bool:
        return self._running

    def tick(self, *, force: bool = False) -> bool:
        """Fetch at most one frame per interval. Returns True when the picture changed."""
        if not self._running:
            return False
        now = self.clock.monotonic()
        if not force and self._last_poll is not None and now - self._last_poll < self.interval:
            return False
        self._last_poll = now
        try:
            frame = self.provider()
        except Exception as exc:  # noqa: BLE001 - a broken provider must not stop the run
            self.note = f"live view unavailable: {type(exc).__name__}"
            return False
        if frame is None:
            return False
        self.png = redact_frame(frame, max_width=self.max_width)
        self.frames += 1
        self.note = f"frame {self.frames}"
        return True


__all__ = [
    "DEFAULT_INTERVAL",
    "E_LIVEVIEW_FRAME",
    "E_LIVEVIEW_NO_IMAGING",
    "MAX_WIDTH",
    "Frame",
    "LiveView",
    "LiveViewError",
    "Provider",
    "Rect",
    "redact_frame",
]
