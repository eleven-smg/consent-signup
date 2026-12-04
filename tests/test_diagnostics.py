"""Tests for the local diagnostics bundle (#45)."""

from __future__ import annotations

import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import Image

from consent_signup.diagnostics import (
    BUNDLE_FILES,
    E_DIAGNOSTICS_NOT_FOUND,
    E_DIAGNOSTICS_TOO_BIG,
    Capture,
    DiagnosticsError,
    find_bundle,
    sanitize_html,
    strip_query,
    write_bundle,
)

EMAIL = "devine@example.com"
OTP = "493102"
TOKEN = "ghp_" + "a1b2c3d4e5f6g7h8i9j0"  # split so the secret scanner sees no key


def png(width: int = 2000, height: int = 100) -> bytes:
    from io import BytesIO

    buffer = BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def capture(**kwargs: object) -> Capture:
    values: dict[str, object] = {
        "run_id": "run-1",
        "step": "verify",
        "state": "failed",
        "url": f"https://x.com/devine?email={EMAIL}&token={TOKEN}",
        "html": (
            f'<form><input name="email" value="{EMAIL}">'
            f'<textarea name="otp">{OTP}</textarea></form>'
        ),
        "console": [f"Authorization: Bearer {TOKEN}", f"contact {EMAIL}"],
        "events": [{"detail": f"sent to {EMAIL}"}, {"step": "verify"}],
        "at": datetime(2026, 12, 4, 10, 30, tzinfo=timezone.utc),
    }
    values.update(kwargs)
    return Capture(**values)  # type: ignore[arg-type]


def test_strip_query_keeps_path_and_drops_secrets() -> None:
    assert strip_query("https://x.com/devine/status/1?email=a@b.com#top") == (
        "https://x.com/devine/status/1"
    )
    assert strip_query("") == ""


def test_input_values_are_blanked_but_the_fields_stay() -> None:
    cleaned = sanitize_html(
        f'<form><input name="email" value="{EMAIL}">'
        f'<textarea name="otp">{OTP}</textarea>'
        f'<input name="remember" value="1"></form>'
    )

    assert 'name="email"' in cleaned
    assert 'name="otp"' in cleaned
    assert 'name="remember"' in cleaned
    assert "value=" not in cleaned
    assert EMAIL not in cleaned
    assert OTP not in cleaned
    assert "</textarea>" in cleaned


def test_text_and_attributes_are_redacted() -> None:
    cleaned = sanitize_html(
        f'<a href="mailto:{EMAIL}" title="{EMAIL}">write to {EMAIL}</a>'
        f"<style>.x {{ color: #123456; }}</style>"
    )

    assert EMAIL not in cleaned
    assert "#123456" in cleaned
    assert "mailto:" in cleaned


def test_a_bundle_has_all_five_files_and_a_zip(tmp_path: Path) -> None:
    bundle = write_bundle(capture(screen=png()), tmp_path)

    assert bundle.files == BUNDLE_FILES
    assert bundle.screen == "included"
    assert bundle.directory.is_dir()
    assert bundle.archive.exists()
    with zipfile.ZipFile(bundle.archive) as archive:
        assert tuple(sorted(archive.namelist())) == tuple(sorted(BUNDLE_FILES))

    with Image.open(bundle.directory / "screen.png") as image:
        assert image.width == 1600
        assert image.height == 80


def test_no_secret_appears_anywhere_in_the_bundle(tmp_path: Path) -> None:
    bundle = write_bundle(capture(screen=png(100, 100)), tmp_path)

    for name in ("dom.html", "console.txt", "meta.json", "README.txt"):
        text = (bundle.directory / name).read_text(encoding="utf-8")
        assert EMAIL not in text, name
        assert OTP not in text, name
        assert TOKEN not in text, name

    meta = json.loads((bundle.directory / "meta.json").read_text(encoding="utf-8"))
    assert meta["url"] == "https://x.com/devine"
    assert "email" not in meta["url"]
    assert meta["step"] == "verify"
    assert meta["state"] == "failed"
    assert meta["events"][0]["detail"] == "sent to [redacted]"

    with zipfile.ZipFile(bundle.archive) as archive:
        for name in ("dom.html", "console.txt", "meta.json"):
            body = archive.read(name).decode("utf-8")
            assert EMAIL not in body
            assert TOKEN not in body


def test_a_broken_screenshot_does_not_raise(tmp_path: Path) -> None:
    bundle = write_bundle(capture(screen=b"not a png"), tmp_path)

    assert bundle.screen == "raw"
    assert (bundle.directory / "screen.png").read_bytes() == b"not a png"


def test_a_missing_screenshot_is_fine(tmp_path: Path) -> None:
    bundle = write_bundle(capture(), tmp_path)

    assert bundle.screen == "unavailable"
    assert "screen.png" not in bundle.files
    assert len(bundle.files) == 4


def test_an_oversized_bundle_is_refused_and_removed(tmp_path: Path) -> None:
    with pytest.raises(DiagnosticsError) as exc:
        write_bundle(capture(html="x" * 5000), tmp_path, max_bytes=100)

    assert exc.value.code == E_DIAGNOSTICS_TOO_BIG
    assert list((tmp_path / "run-1" / "diagnostics").glob("*.zip")) == []
    assert list((tmp_path / "run-1" / "diagnostics").glob("verify-*")) == []


def test_find_bundle_returns_the_newest(tmp_path: Path) -> None:
    write_bundle(capture(at=datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc)), tmp_path)
    newest = write_bundle(capture(at=datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)), tmp_path)

    assert find_bundle(tmp_path, "run-1") == newest.archive


def test_find_bundle_without_one_is_typed(tmp_path: Path) -> None:
    with pytest.raises(DiagnosticsError) as exc:
        find_bundle(tmp_path, "run-1")
    assert exc.value.code == E_DIAGNOSTICS_NOT_FOUND


def test_an_empty_run_id_is_refused(tmp_path: Path) -> None:
    with pytest.raises(DiagnosticsError):
        write_bundle(capture(run_id=" "), tmp_path)
