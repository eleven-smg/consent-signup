"""The step-map window's logic (#6). No toolkit, no display, no browser."""

from __future__ import annotations

from pathlib import Path

import pytest

from consent_signup.state import STEPS, Run, RunState
from consent_signup.stepmap import StepMap
from consent_signup.stepview import CLOSE_COMMAND, StepView, row_buttons


def fresh(path: Path | None = None) -> StepView:
    return StepView(StepMap(checkpoint=path))


def started(path: Path | None = None) -> StepView:
    view = fresh(path)
    view.command("start")
    return view


def test_a_fresh_map_offers_the_steps_and_the_global_buttons() -> None:
    view = fresh()
    rows = view.rows()

    assert len(rows) == len(STEPS) == 8
    assert rows[0].status == "pending"
    assert [button.id for button in view.global_buttons()] == [
        "map.start",
        "map.save",
        "map.close",
    ]


def test_only_the_selected_row_is_actionable() -> None:
    view = fresh()

    assert view.rows()[0].buttons
    assert all(not row.buttons for row in view.rows()[1:])


def test_start_makes_the_first_row_active_with_a_take_over_button() -> None:
    view = started()

    current = view.current
    assert current.status == "active"
    assert [button.command for button in current.buttons] == ["takeover", "skip"]


def test_take_over_offers_handback_and_continue_but_not_skip() -> None:
    view = started()
    view.press("email.takeover")

    assert view.map.run.state is RunState.TAKEOVER
    commands = [button.command for button in view.current.buttons]
    assert commands == ["handback", "continue"]
    assert "skip" not in commands


def test_handback_returns_to_the_same_step() -> None:
    view = started()
    view.press("email.takeover")
    message = view.press("email.handback")

    assert view.map.run.state is RunState.RUNNING
    assert view.map.run.step == "email"
    assert "same step" in message


def test_continue_marks_the_row_done_and_moves_on() -> None:
    view = started()
    view.press("email.takeover")
    view.press("email.continue")

    assert "email" in view.map.run.completed
    assert view.map.run.step == "captcha"


def test_a_pending_row_can_be_entered() -> None:
    view = fresh()
    view.select_step("profile")

    message = view.press("profile.enter")

    assert view.map.run.step == "profile"
    assert "entered at profile" in message


def test_a_button_on_another_row_is_not_reachable() -> None:
    view = fresh()
    view.select(0)

    assert view.press("profile.enter") == "no button profile.enter on this row"
    assert view.map.run.state is RunState.IDLE


def test_an_unknown_button_does_nothing() -> None:
    view = started()

    assert view.press("nonsense") == "no button nonsense on this row"
    assert view.map.run.state is RunState.RUNNING


# --------------------------------------------------------------------------- keyboard


def test_the_arrow_keys_move_the_selection_and_stay_inside_the_map() -> None:
    view = fresh()

    view.key("Up")
    assert view.selected == 0
    view.key("Down")
    view.key("Down")
    assert view.selected == 2
    view.key("Up")
    assert view.selected == 1
    view.key("End")
    assert view.selected == len(STEPS) - 1
    view.key("Down")
    assert view.selected == len(STEPS) - 1
    view.key("Home")
    assert view.selected == 0


def test_tab_and_shift_tab_move_in_opposite_directions() -> None:
    view = fresh()

    view.key("Tab")
    assert view.selected == 1
    view.key("ISO_Left_Tab")
    assert view.selected == 0


def test_return_presses_the_selected_row_first_button() -> None:
    view = started()

    message = view.key("Return")

    assert view.map.run.state is RunState.TAKEOVER
    assert "take over" in message


def test_return_on_a_row_with_nothing_to_do_says_so() -> None:
    view = started()
    view.press("email.takeover")
    view.press("email.continue")
    view.select_step("email")

    assert view.key("Return") == "nothing to do on this row"


def test_letter_shortcuts_use_the_same_words_as_the_terminal() -> None:
    view = started()

    view.key("t")
    assert view.map.run.state is RunState.TAKEOVER
    view.key("h")
    assert view.map.run.state is RunState.RUNNING
    view.key("s")
    assert view.map.run.step == "captcha"


def test_an_unbound_key_is_ignored() -> None:
    view = started()

    assert view.key("z") == ""
    assert view.map.run.state is RunState.RUNNING


# --------------------------------------------------------------------------- close


def test_closing_pauses_a_live_run_and_saves_the_checkpoint(tmp_path: Path) -> None:
    target = tmp_path / "run.json"
    view = started(target)

    message = view.close()

    assert view.closed
    assert "paused at email" in message
    saved = Run.load(target)
    assert saved.state is RunState.PAUSED


def test_closing_is_idempotent_and_blocks_further_actions(tmp_path: Path) -> None:
    view = started(tmp_path / "run.json")

    view.close()
    again = view.close()

    assert again == "the window is closed; the checkpoint is saved"
    assert view.press("email.takeover") == again
    assert view.key("t") == again


def test_escape_closes_the_window(tmp_path: Path) -> None:
    view = started(tmp_path / "run.json")

    view.key("Escape")

    assert view.closed
    assert Run.load(tmp_path / "run.json").state is RunState.PAUSED


def test_closing_a_run_that_never_started_still_reports(tmp_path: Path) -> None:
    view = fresh(tmp_path / "run.json")

    assert "paused at none" in view.close()


def test_close_is_the_same_decision_as_quit(tmp_path: Path) -> None:
    by_button = started(tmp_path / "one.json")
    by_command = started(tmp_path / "two.json")

    by_button.close()
    by_command.command(CLOSE_COMMAND)

    assert by_button.map.run.state is by_command.map.run.state is RunState.PAUSED
    assert Run.load(tmp_path / "one.json").state is RunState.PAUSED
    assert Run.load(tmp_path / "two.json").state is RunState.PAUSED


# --------------------------------------------------------------------------- rendering


def test_render_shows_the_state_the_rows_and_the_transcript() -> None:
    view = started()
    view.press("email.takeover")

    text = view.render()

    assert "state takeover" in text
    assert "email" in text
    assert "[Hand back]" in text
    assert "take over email" in text


def test_a_paused_row_offers_resume(tmp_path: Path) -> None:
    view = started(tmp_path / "run.json")
    view.close()
    resumed = StepView(StepMap.load_or_new(tmp_path / "run.json"))

    assert [button.command for button in resumed.current.buttons] == ["resume"]


def test_a_captcha_pause_offers_its_own_confirmation() -> None:
    view = started()
    view.command("done")
    view.command("captcha")

    assert view.map.run.step == "captcha"
    commands = [button.command for button in view.current.buttons]
    assert commands == ["solved"]


def test_row_buttons_cover_every_status() -> None:
    from consent_signup.stepmap import RowStatus

    for status in RowStatus:
        assert isinstance(row_buttons("email", status), tuple)


@pytest.mark.parametrize("state", [RunState.TAKEOVER, RunState.PAUSED])
def test_a_waiting_row_never_offers_a_command_the_map_would_refuse(state: RunState) -> None:
    view = started()
    if state is RunState.TAKEOVER:
        view.command("takeover")
    else:
        view.map.run.transition(RunState.PAUSED)

    for button in view.current.buttons:
        message = view.press(button.id)
        assert not message.startswith("refused"), message
