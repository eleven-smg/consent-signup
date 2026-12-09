"""The live view: redaction before display, one frame a second (#43). No browser, no display."""

from __future__ import annotations

import io
import sys

import pytest

from consent_signup.clock import FakeClock
from consent_signup.failures import lookup
from consent_signup.liveview import (
    E_LIVEVIEW_FRAME,
    E_LIVEVIEW_NO_IMAGING,
    Frame,
    LiveView,
    LiveViewError,
    Rect,
    redact_frame,
)


def picture(width: int = 200, height: int = 100, colour: tuple[int, int, int] = (240, 240, 240)):
    from PIL import Image

    return Image.new("RGB", (width, height), colour)


def png_of(image) -> bytes:
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def pixels(png: bytes):
    from PIL import Image

    return Image.open(io.BytesIO(png)).convert("RGB")


SECRET = Rect(x=10, y=10, width=60, height=20)


def test_an_input_rectangle_is_painted_out_not_blurred() -> None:
    frame = Frame(png=png_of(picture()), regions=(SECRET,))

    redacted = pixels(redact_frame(frame))

    assert redacted.getpixel((20, 20)) == (17, 17, 17)
    assert redacted.getpixel((40, 25)) == (17, 17, 17)
    assert redacted.getpixel((150, 50)) == (240, 240, 240)


def test_redaction_happens_before_downscaling() -> None:
    """Resampling first would smear the secret into the pixels around it."""
    frame = Frame(png=png_of(picture()), regions=(SECRET,))

    redacted = pixels(redact_frame(frame, max_width=100))

    assert redacted.size == (100, 50)
    assert redacted.getpixel((10, 10)) == (17, 17, 17)
    assert redacted.getpixel((90, 40)) == (240, 240, 240)


def test_a_small_frame_is_not_enlarged() -> None:
    frame = Frame(png=png_of(picture(width=120, height=60)))

    assert pixels(redact_frame(frame)).size == (120, 60)


def test_a_frame_with_no_regions_still_downscales() -> None:
    frame = Frame(png=png_of(picture()))

    assert pixels(redact_frame(frame, max_width=50)).size == (50, 25)


def test_a_broken_frame_is_a_typed_refusal() -> None:
    with pytest.raises(LiveViewError) as caught:
        redact_frame(Frame(png=b"not an image"))

    assert caught.value.code == E_LIVEVIEW_FRAME


def test_missing_imaging_is_a_typed_refusal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "PIL", None)
    monkeypatch.setitem(sys.modules, "PIL.Image", None)

    with pytest.raises(LiveViewError) as caught:
        redact_frame(Frame(png=b""))

    assert caught.value.code == E_LIVEVIEW_NO_IMAGING
    assert "profiles" in str(caught.value)


def test_a_bad_width_is_rejected() -> None:
    with pytest.raises(ValueError):
        redact_frame(Frame(png=png_of(picture())), max_width=0)


def test_the_codes_are_in_the_taxonomy() -> None:
    for code in (E_LIVEVIEW_FRAME, E_LIVEVIEW_NO_IMAGING):
        assert lookup(code).code == code


# --------------------------------------------------------------------------- polling


def provider_for(frame: Frame | None):
    calls = {"count": 0}

    def provide() -> Frame | None:
        calls["count"] += 1
        return frame

    return provide, calls


def test_one_frame_per_interval_on_the_shared_clock() -> None:
    clock = FakeClock()
    provide, calls = provider_for(Frame(png=png_of(picture()), regions=(SECRET,)))
    view = LiveView(provide, clock=clock, interval=1.0)

    assert view.tick() is True
    assert view.frames == 1
    assert view.tick() is False
    assert calls["count"] == 1

    clock.advance(0.5)
    assert view.tick() is False
    clock.advance(0.6)
    assert view.tick() is True
    assert view.frames == 2
    assert calls["count"] == 2


def test_no_new_frame_keeps_the_previous_picture() -> None:
    clock = FakeClock()
    provide, _ = provider_for(None)
    view = LiveView(provide, clock=clock)

    assert view.tick() is False
    assert view.png == b""
    assert view.note == "no frame yet"


def test_a_broken_provider_does_not_stop_the_run() -> None:
    def broken():
        raise RuntimeError("the page went away")

    view = LiveView(broken)

    assert view.tick() is False
    assert "unavailable" in view.note
    assert view.running


def test_stop_ends_polling() -> None:
    provide, calls = provider_for(Frame(png=png_of(picture())))
    view = LiveView(provide)
    view.stop()

    assert view.tick() is False
    assert calls["count"] == 0
    assert not view.running


def test_the_stored_picture_is_already_redacted() -> None:
    view = LiveView(provider_for(Frame(png=png_of(picture()), regions=(SECRET,)))[0])
    view.tick()

    assert pixels(view.png).getpixel((20, 20)) == (17, 17, 17)


def test_a_non_positive_interval_is_rejected() -> None:
    with pytest.raises(ValueError):
        LiveView(provider_for(None)[0], interval=0)
