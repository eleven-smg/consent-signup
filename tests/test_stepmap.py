"""Tests for the terminal step map (#6): rows, take-over, skip, enter and checkpoints."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from consent_signup.state import STEPS, Run, RunState, TransitionError
from consent_signup.stepmap import RowStatus, StepMap, run_console


def started() -> StepMap:
    map_state = StepMap()
    map_state.apply("start")
    return map_state


def test_rows_come_from_the_step_map_and_start_pending() -> None:
    rows = StepMap().rows()

    assert [row.step for row in rows] == list(STEPS)
    assert all(row.status is RowStatus.PENDING for row in rows)


def test_start_makes_the_first_row_active() -> None:
    map_state = started()

    rows = map_state.rows()
    assert rows[0].status is RowStatus.ACTIVE
    assert map_state.run.step == STEPS[0]


def test_done_walks_the_whole_map() -> None:
    map_state = started()
    for _ in STEPS:
        map_state.apply("done")

    assert map_state.run.state is RunState.DONE
    assert all(row.status is RowStatus.DONE for row in map_state.rows())
    assert map_state.apply("done")[0].startswith("cannot finish")


def test_takeover_waits_on_the_same_row_and_handback_returns_to_it() -> None:
    map_state = started()
    map_state.apply("done")
    step = map_state.run.step

    map_state.apply("takeover")
    assert map_state.run.state is RunState.TAKEOVER
    waiting = {row.step: row for row in map_state.rows()}
    assert waiting[step].status is RowStatus.WAITING

    map_state.apply("handback")
    assert map_state.run.state is RunState.RUNNING
    assert map_state.run.step == step
    assert {row.step: row for row in map_state.rows()}[step].status is RowStatus.ACTIVE


def test_continue_after_takeover_starts_at_the_next_step() -> None:
    map_state = started()
    map_state.apply("done")  # email done, captcha active
    assert map_state.run.step == "captcha"

    map_state.apply("takeover")
    map_state.apply("continue")

    assert map_state.run.step == "signup"
    assert map_state.run.completed == ["email", "captcha"]
    assert map_state.run.state is RunState.RUNNING


def test_continue_at_the_last_step_finishes_the_run() -> None:
    map_state = started()
    for _ in STEPS[:-1]:
        map_state.apply("done")
    map_state.apply("takeover")
    map_state.apply("continue")

    assert map_state.run.state is RunState.DONE
    assert map_state.run.step is None


def test_skip_advances_without_marking_the_step_done() -> None:
    map_state = started()

    map_state.apply("skip")

    assert map_state.run.step == "captcha"
    assert map_state.run.completed == []
    assert map_state.rows()[0].status is RowStatus.SKIPPED


def test_enter_records_the_entry_point_and_skips_earlier_rows() -> None:
    map_state = StepMap()

    map_state.apply("enter verify")

    assert map_state.run.step == "verify"
    assert map_state.run.state is RunState.RUNNING
    statuses = {row.step: row.status for row in map_state.rows()}
    assert statuses["email"] is RowStatus.SKIPPED
    assert statuses["verify"] is RowStatus.ACTIVE
    assert map_state.run.history[-1]["step"] == "verify"


def test_enter_needs_a_known_step() -> None:
    map_state = StepMap()

    assert "enter needs a step" in map_state.apply("enter")[0]
    assert "unknown step" in map_state.apply("enter launch")[0]
    assert map_state.run.state is RunState.IDLE


def test_stuck_hands_the_row_to_the_operator() -> None:
    map_state = started()
    map_state.apply("done")

    message, _ = map_state.apply("stuck unusual page")

    assert "stuck" in message
    assert map_state.run.state is RunState.TAKEOVER
    assert {row.step: row for row in map_state.rows()}["captcha"].status is RowStatus.STUCK


def test_save_and_reload_keep_the_position_and_derive_skips(tmp_path: Path) -> None:
    path = tmp_path / "map.json"
    map_state = StepMap(checkpoint=path)
    map_state.apply("start")
    map_state.apply("skip")
    map_state.apply("save")

    reloaded = StepMap.load_or_new(path)

    assert reloaded.run.step == "captcha"
    assert reloaded.run.completed == []
    assert reloaded.rows()[0].status is RowStatus.SKIPPED


def test_eof_pauses_and_saves(tmp_path: Path) -> None:
    path = tmp_path / "map.json"
    sink = io.StringIO()

    assert run_console(StepMap(checkpoint=path), io.StringIO("start\n"), sink) == 0

    assert "paused at email" in sink.getvalue()
    restored = Run.load(path)
    assert restored.state is RunState.PAUSED
    assert restored.step == "email"


def test_quit_pauses_and_saves(tmp_path: Path) -> None:
    path = tmp_path / "map.json"
    sink = io.StringIO()

    run_console(StepMap(checkpoint=path), io.StringIO("start\nquit\n"), sink)

    assert "paused at email" in sink.getvalue()
    assert Run.load(path).state is RunState.PAUSED


def test_a_finished_run_reloads_as_done(tmp_path: Path) -> None:
    path = tmp_path / "map.json"
    map_state = StepMap(checkpoint=path)
    map_state.apply("start")
    for _ in STEPS:
        map_state.apply("done")
    map_state.apply("save")

    restored = StepMap.load_or_new(path)

    assert restored.run.state is RunState.DONE
    assert all(row.status is RowStatus.DONE for row in restored.rows())
    assert "finished" in restored.finish()


def test_an_unknown_command_changes_nothing() -> None:
    map_state = started()
    before = map_state.run.to_checkpoint()

    message, keep_going = map_state.apply("launch")

    assert "unknown command" in message
    assert keep_going is True
    assert map_state.run.to_checkpoint() == before


def test_done_before_start_is_refused() -> None:
    message, _ = StepMap().apply("done")

    assert message.startswith("cannot finish")


def test_the_console_prints_the_map_and_each_result() -> None:
    sink = io.StringIO()

    run_console(StepMap(), io.StringIO("start\ndone\nmap\nquit\n"), sink)

    output = sink.getvalue()
    assert "consent-signup step map" in output
    assert "started at email" in output
    assert "email done; next captcha" in output
    assert "paused at captcha" in output


def test_run_skip_and_enter_guards() -> None:
    run = Run()
    with pytest.raises(TransitionError):
        run.skip()
    with pytest.raises(TransitionError):
        run.enter("launch")

    run.start()
    with pytest.raises(TransitionError):
        run.enter("verify")

    assert run.skip() == "captcha"
    assert run.completed == []


def test_cli_map_reads_stdin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from consent_signup.cli import main as cli_main

    monkeypatch.setattr("sys.stdin", io.StringIO("start\ndone\nquit\n"))

    assert cli_main(["--map", str(tmp_path / "map.json")]) == 0

    out = capsys.readouterr().out
    assert "email done; next captcha" in out
    assert "paused at captcha" in out
