"""Tests for the CLI contract (``SPEC.md`` section 9 of the roadmap, issue #19)."""

from __future__ import annotations

import json

import pytest

from consent_signup import __version__
from consent_signup.cli import main
from consent_signup.state import STEPS, Run


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_help_lists_both_commands(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "--dry-run" in out
    assert "--report" in out


def test_dry_run_names_every_step(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    for step in STEPS:
        assert step in out
    assert "no browser will be launched" in out
    assert "done" in out


def test_report_round_trips_a_checkpoint(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    run = Run()
    run.start()
    run.advance()

    path = tmp_path / "run.checkpoint.json"
    path.write_text(json.dumps(run.to_checkpoint()), encoding="utf-8")

    assert main(["--report", str(path)]) == 0
    out = capsys.readouterr().out
    assert run.run_id in out
    assert "running" in out


def test_report_missing_file_is_an_error(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--report", str(tmp_path / "nope.json")]) == 2
    assert "no such checkpoint" in capsys.readouterr().err


def test_report_rejects_a_future_schema(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "run.json"
    path.write_text(json.dumps({"schema": 2}), encoding="utf-8")
    with pytest.raises(ValueError):
        main(["--report", str(path)])
