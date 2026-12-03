"""Tests for the CLI contract (``docs/CLI.md``)."""

from __future__ import annotations

import json

import pytest

from consent_signup import __version__
from consent_signup.cli import EXIT_OK, EXIT_REFUSED, EXIT_USAGE, main
from consent_signup.state import STEPS, Run
from consent_signup.vault import EmailVault


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_no_arguments_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == EXIT_OK
    out = capsys.readouterr().out
    assert "--dry-run" in out
    assert "--report" in out
    assert "--vault" in out
    assert "--json" in out


def test_dry_run_names_every_step(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--dry-run"]) == EXIT_OK
    out = capsys.readouterr().out
    for step in STEPS:
        assert step in out
    assert "no browser will be launched" in out
    assert "done" in out


def test_dry_run_json_is_parseable(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--dry-run", "--json"]) == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["version"] == __version__
    assert [entry["step"] for entry in payload["steps"]] == list(STEPS)
    assert payload["final_state"] == "done"


def test_report_round_trips_a_checkpoint(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    run = Run()
    run.start()
    run.advance()
    path = run.save(tmp_path / "checkpoint.json")

    assert main(["--report", str(path)]) == EXIT_OK
    out = capsys.readouterr().out
    assert run.run_id in out
    assert "running" in out


def test_report_json_is_redacted(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    run = Run()
    path = run.save(tmp_path / "checkpoint.json")

    assert main(["--report", str(path), "--json"]) == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "idle"


def test_report_missing_file_is_usage_error(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--report", str(tmp_path / "nope.json")]) == EXIT_USAGE
    assert "no such checkpoint" in capsys.readouterr().err


def test_report_bad_json_is_usage_error(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    assert main(["--report", str(path)]) == EXIT_USAGE
    assert "not valid JSON" in capsys.readouterr().err


def test_report_future_schema_is_refused(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "future.json"
    path.write_text(json.dumps({"schema": 2}), encoding="utf-8")
    assert main(["--report", str(path)]) == EXIT_REFUSED
    assert "refusing" in capsys.readouterr().err


def test_report_strict_rejects_unknown_field(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "extra.json"
    path.write_text(
        json.dumps(
            {
                "schema": 1,
                "run_id": "x",
                "state": "idle",
                "step": None,
                "completed": [],
                "history": [],
                "surprise": True,
            }
        ),
        encoding="utf-8",
    )

    assert main(["--report", str(path)]) == EXIT_OK
    capsys.readouterr()
    assert main(["--report", str(path), "--strict"]) == EXIT_REFUSED
    assert "unexpected checkpoint field" in capsys.readouterr().err


def test_vault_report_counts_and_masks(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "emails.txt"
    source.write_text("devine+x01@gmail.com\ndevine+x02@gmail.com\n", encoding="utf-8")

    vault = EmailVault(source)
    vault.mark_used("devine+x01@gmail.com", account="x01")

    assert main(["--vault", str(source)]) == EXIT_OK
    out = capsys.readouterr().out
    assert "available" in out and "used" in out
    assert "d*********@gmail.com" in out
    assert "devine" not in out
    assert "x01" in out


def test_vault_json_is_masked(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "emails.txt"
    source.write_text("devine@gmail.com\n", encoding="utf-8")

    assert main(["--vault", str(source), "--json"]) == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["counts"]["available"] == 1
    assert payload["addresses"][0]["address"] == "d*****@gmail.com"


def test_vault_missing_file_is_usage_error(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--vault", str(tmp_path / "nope.txt")]) == EXIT_USAGE
    assert "no such vault" in capsys.readouterr().err
