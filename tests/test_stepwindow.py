"""The real Tk window (#6), exercised with the widgets built but not shown.

These tests need Tk and a display. On a headless CI runner or in the dev container they skip, and
the model tests in `test_stepview.py` still cover every rule. The window is built **withdrawn** so a
local run never flashes a window at the operator.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from consent_signup.failures import lookup
from consent_signup.state import Run, RunState
from consent_signup.stepmap import StepMap
from consent_signup.stepview import StepView
from consent_signup.stepwindow import E_UI_NO_TOOLKIT, StepWindow, WindowError, open_window


def make_window(path: Path) -> StepWindow:
    view = StepView(StepMap(checkpoint=path))
    view.command("start")
    # The very first Tk() in a long suite run occasionally fails to find its init scripts on
    # Windows; a second attempt succeeds. Only a persistent failure means "no display here".
    failure: WindowError | None = None
    for _ in range(2):
        try:
            return open_window(view, withdraw=True)
        except WindowError as exc:
            failure = exc
    pytest.skip(f"no Tk or no display here: {failure}")


def test_the_window_shows_the_rows_and_a_take_over_button(tmp_path: Path) -> None:
    window = make_window(tmp_path / "run.json")
    try:
        assert "email.takeover" in window.focus_chain()
        assert "map.close" in window.focus_chain()
    finally:
        window.close()


def test_every_step_from_steps_is_drawn_not_a_hardcoded_list(tmp_path: Path) -> None:
    from consent_signup.stepmap import STEPS

    window = make_window(tmp_path / "run.json")
    try:
        labels = [
            child.cget("text")
            for frame in window.body.winfo_children()
            for child in frame.winfo_children()
            if isinstance(child, window.tk.Label)
        ]
        for step in STEPS:
            assert any(step in str(label) for label in labels), step
    finally:
        window.close()


def test_a_real_button_click_takes_over_and_redraws(tmp_path: Path) -> None:
    window = make_window(tmp_path / "run.json")
    try:
        window._buttons["email.takeover"].invoke()

        assert window.view.map.run.state is RunState.TAKEOVER
        assert "email.handback" in window.focus_chain()
        assert "email.continue" in window.focus_chain()
    finally:
        window.close()


def test_the_continue_button_advances_and_the_buttons_follow(tmp_path: Path) -> None:
    window = make_window(tmp_path / "run.json")
    try:
        window.press("email.takeover")
        window.press("email.continue")

        assert "email" in window.view.map.run.completed
        assert "captcha.takeover" in window.focus_chain()
    finally:
        window.close()


def test_the_keyboard_alone_reaches_the_active_step(tmp_path: Path) -> None:
    from types import SimpleNamespace

    window = make_window(tmp_path / "run.json")
    try:
        window._on_key(SimpleNamespace(keysym="Down", state=0))
        assert window.view.selected == 1
        window._on_key(SimpleNamespace(keysym="Up", state=0))
        assert window.view.selected == 0

        window._on_key(SimpleNamespace(keysym="Return", state=0))
        assert window.view.map.run.state is RunState.TAKEOVER

        window._on_key(SimpleNamespace(keysym="Tab", state=1))
        assert window.view.selected == 0
    finally:
        window.close()


def test_the_close_handler_pauses_and_saves_before_destroying(tmp_path: Path) -> None:
    target = tmp_path / "run.json"
    window = make_window(target)

    message = window.close()

    assert "paused at email" in message
    assert window.view.closed
    assert Run.load(target).state is RunState.PAUSED


def test_closing_twice_does_not_raise(tmp_path: Path) -> None:
    window = make_window(tmp_path / "run.json")

    window.close()
    assert window.close() == "the window is closed; the checkpoint is saved"


def test_the_transcript_is_written_into_the_window(tmp_path: Path) -> None:
    window = make_window(tmp_path / "run.json")
    try:
        window.press("email.takeover")

        text = window.log.get("1.0", "end")
        assert "take over email" in text
    finally:
        window.close()


def test_the_toolkit_code_is_in_the_taxonomy() -> None:
    assert lookup(E_UI_NO_TOOLKIT).code == E_UI_NO_TOOLKIT


def test_a_machine_without_tk_gets_a_refusal_not_a_traceback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("consent_signup.stepwindow.toolkit", lambda: None)
    view = StepView(StepMap(checkpoint=tmp_path / "run.json"))

    with pytest.raises(WindowError) as caught:
        open_window(view)

    assert caught.value.code == E_UI_NO_TOOLKIT
    assert "--map" in str(caught.value)


def test_minimise_and_restore_do_not_stop_the_run(tmp_path: Path) -> None:
    window = make_window(tmp_path / "run.json")
    try:
        window.minimise()
        assert not window.view.closed
        assert window.view.map.run.state is RunState.RUNNING

        window.restore()
        assert not window.view.closed
        assert window.view.map.run.state is RunState.RUNNING
    finally:
        window.close()


def test_the_live_view_shows_a_redacted_thumbnail(tmp_path: Path) -> None:
    import io

    from PIL import Image

    from consent_signup.clock import FakeClock
    from consent_signup.liveview import Frame, Rect

    image = Image.new("RGB", (200, 100), (240, 240, 240))
    out = io.BytesIO()
    image.save(out, format="PNG")
    secret = Rect(x=10, y=10, width=60, height=20)

    window = make_window(tmp_path / "run.json")
    try:
        live = window.attach_live_view(
            lambda: Frame(png=out.getvalue(), regions=(secret,)), clock=FakeClock()
        )

        assert live.frames == 1
        assert window.live_image is not None
        # The input rectangle is painted out in the picture the window is actually holding.
        assert tuple(window.live_image.get(20, 20)) == (17, 17, 17)
        assert tuple(window.live_image.get(150, 50)) == (240, 240, 240)
    finally:
        window.close()


def test_closing_the_window_stops_the_live_view(tmp_path: Path) -> None:
    import io

    from PIL import Image

    from consent_signup.liveview import Frame

    out = io.BytesIO()
    Image.new("RGB", (40, 40), (240, 240, 240)).save(out, format="PNG")

    window = make_window(tmp_path / "run.json")
    live = window.attach_live_view(lambda: Frame(png=out.getvalue()))
    window.close()

    assert not live.running


def test_the_cli_refuses_cleanly_without_a_display(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    from consent_signup.cli import main

    def refuse(view: StepView, **kwargs: object) -> StepWindow:
        raise WindowError("no display", code=E_UI_NO_TOOLKIT)

    monkeypatch.setattr("consent_signup.stepwindow.open_window", refuse)

    assert main(["--map-window", str(tmp_path / "run.json")]) == 3
    assert E_UI_NO_TOOLKIT in capsys.readouterr().err


def test_the_cli_prints_the_closing_message(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    from consent_signup.cli import main

    class FakeWindow:
        def run(self) -> str:
            return "paused at email"

    monkeypatch.setattr(
        "consent_signup.stepwindow.open_window", lambda view, **kwargs: FakeWindow()
    )

    assert main(["--map-window", str(tmp_path / "run.json")]) == 0
    assert "paused at email" in capsys.readouterr().out


def test_importing_the_module_does_not_import_tkinter() -> None:
    """The dev container and CI must be able to import this with no Tk and no display."""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import consent_signup.stepwindow; print('tkinter' in sys.modules)",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"
