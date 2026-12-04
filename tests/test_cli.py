"""Tests for the CLI contract (``docs/CLI.md``)."""

from __future__ import annotations

import json
from pathlib import Path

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


# ---------------------------------------------------------------------- accounts and passwords


def make_accounts(tmp_path: Path) -> Path:
    from consent_signup.accounts import AccountStore

    store = AccountStore(tmp_path / "accounts.jsonl")
    store.append_create(
        platform="x",
        username="devine_x",
        email="devine@gmail.com",
        alias_used="devine+x01@gmail.com",
        email_identity="devine@gmail.com",
        password_ref="consent-signup/accounts/demo/password",
        password_source="generated",
    )
    return tmp_path / "accounts.jsonl"


def test_accounts_report_masks_addresses(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    path = make_accounts(tmp_path)

    assert main(["--accounts", str(path)]) == EXIT_OK
    out = capsys.readouterr().out
    assert "devine_x" in out
    assert "d*********@gmail.com" in out
    assert "devine+x01" not in out


def test_accounts_json_is_masked(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    path = make_accounts(tmp_path)

    assert main(["--accounts", str(path), "--json"]) == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["accounts"][0]["username"] == "devine_x"
    assert "devine+x01" not in json.dumps(payload)


def test_accounts_missing_file_is_empty_not_an_error(
    tmp_path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--accounts", str(tmp_path / "none.jsonl")]) == EXIT_OK
    assert "count      0" in capsys.readouterr().out


def test_default_export_has_no_password_column(
    tmp_path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = make_accounts(tmp_path)
    destination = tmp_path / "accounts.csv"

    assert main(["--export", str(destination), "--accounts", str(path)]) == EXIT_OK
    import csv

    with destination.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["username"] == "devine_x"
    assert "password" not in rows[0]


def test_export_with_secrets_refuses_inside_the_repository(
    tmp_path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from consent_signup import cli

    path = make_accounts(tmp_path)
    monkeypatch.setattr(cli, "_repo_root", lambda: tmp_path)
    monkeypatch.setattr(
        cli,
        "KeyringStore",
        lambda: type("_Store", (), {"get_password": lambda self, _id: "EXAMPLE-ONLY"})(),
    )

    code = main(
        ["--export", str(tmp_path / "inside.csv"), "--accounts", str(path), "--with-secrets"]
    )
    assert code == EXIT_REFUSED
    assert "refusing to write secrets inside the repository" in capsys.readouterr().err


def test_reveal_needs_a_matching_confirmation(
    tmp_path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from consent_signup import cli

    path = make_accounts(tmp_path)
    monkeypatch.setattr(cli, "KeyringStore", lambda: object())
    monkeypatch.setattr("builtins.input", lambda _prompt: "wrong")

    assert main(["--reveal", "demo", "--accounts", str(path)]) == EXIT_USAGE
    assert "no such account" in capsys.readouterr().err

    account_id = json.loads(path.read_text(encoding="utf-8").splitlines()[0])["account_id"]
    assert main(["--reveal", account_id, "--accounts", str(path)]) == EXIT_REFUSED
    assert "confirmation did not match" in capsys.readouterr().err


def test_with_secrets_requires_export(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--with-secrets"]) == EXIT_USAGE
    assert "only applies to --export" in capsys.readouterr().err


def test_help_lists_the_new_commands(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == EXIT_OK
    out = capsys.readouterr().out
    for flag in (
        "--accounts",
        "--export",
        "--with-secrets",
        "--reveal",
        "--usernames",
        "--profile-preview",
    ):
        assert flag in out


# ---------------------------------------------------------------------- usernames


def test_usernames_report_lists_statuses(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    from consent_signup.usernames import UsernameVault

    source = tmp_path / "usernames.txt"
    source.write_text("devine\ndevine_x\n", encoding="utf-8")
    vault = UsernameVault(source, tmp_path / "state.json")
    vault.next_username()
    vault.mark_taken("devine")

    assert main(["--usernames", str(source)]) == EXIT_OK
    out = capsys.readouterr().out
    assert "devine_x" in out
    assert "taken" in out
    assert "cursor" in out


def test_usernames_json_is_parseable(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "usernames.txt"
    source.write_text("devine\n", encoding="utf-8")

    assert main(["--usernames", str(source), "--json"]) == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["usernames"][0]["username"] == "devine"


def test_usernames_missing_file_is_usage_error(
    tmp_path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--usernames", str(tmp_path / "none.txt")]) == EXIT_USAGE
    assert "no such username vault" in capsys.readouterr().err


# ---------------------------------------------------------------------- profiles


def test_profile_preview_is_deterministic(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    data = tmp_path / "data"
    data.mkdir()
    (data / "names.txt").write_text("Example Person\n", encoding="utf-8")

    assert main(["--profile-preview", "account-1", "--data-dir", str(data)]) == EXIT_OK
    first = capsys.readouterr().out
    assert "Example Person" in first
    assert "seed" in first

    assert main(["--profile-preview", "account-1", "--data-dir", str(data)]) == EXIT_OK
    assert capsys.readouterr().out == first


def test_profile_preview_json_is_parseable(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        main(["--profile-preview", "account-1", "--data-dir", str(tmp_path), "--json"]) == EXIT_OK
    )
    payload = json.loads(capsys.readouterr().out)
    assert set(payload) == {
        "display_name",
        "birthdate",
        "bio",
        "avatar",
        "seed",
        "skipped",
        "age",
    }


# ----------------------------------------------------------------------- export


def make_run(tmp_path: Path) -> Path:
    run_dir = tmp_path / ".runs" / "run-1"
    run_dir.mkdir(parents=True)
    (run_dir / "events.jsonl").write_text(
        '{"at": "2026-12-04T01:00:00+00:00", "event": "started", "step": "email"}\n'
        '{"at": "2026-12-04T01:00:01+00:00", "event": "advanced", "step": "captcha"}\n',
        encoding="utf-8",
    )
    return run_dir


def test_export_command_writes_jsonl(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    run_dir = make_run(tmp_path)

    assert main(["export", "run-1", "--runs-dir", str(tmp_path / ".runs")]) == EXIT_OK
    out = capsys.readouterr().out
    assert "exported 2 event(s)" in out
    assert "read it before sharing" in out

    rows = [
        json.loads(line)
        for line in (run_dir / "export.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert [row["event"] for row in rows] == ["started", "advanced"]


def test_export_command_needs_a_run_id(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["export"]) == EXIT_USAGE
    assert "needs a run id" in capsys.readouterr().err


def test_export_command_refuses_a_missing_run(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["export", "absent", "--runs-dir", str(tmp_path)]) == EXIT_REFUSED
    assert "E-EXPORT-NO-EVENTS" in capsys.readouterr().err


def test_export_only_flags_are_not_silently_ignored(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["--dry-run", "--out", "x.jsonl"]) == EXIT_USAGE
    assert "only apply to the export command" in capsys.readouterr().err


# ----------------------------------------------------------------------- egress


def test_egress_report_shows_account_to_label(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    from consent_signup.egress import Allocation

    allocation = Allocation(
        assignments={"account-0": "http://127.0.0.1:8000", "account-1": "http://127.0.0.1:8001"},
        share=1,
        proxy_count=2,
        dropped=0,
        mode="proxy",
    )
    path = allocation.save(tmp_path / "egress.state.json")

    assert main(["--egress", str(path)]) == EXIT_OK
    out = capsys.readouterr().out
    assert "account-0" in out
    assert "http://127.0.0.1:8000" in out
    assert "share      1" in out


def test_egress_json_is_parseable(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    from consent_signup.egress import Allocation

    path = Allocation(assignments={"a": "http://h:1"}, share=1, proxy_count=1).save(
        tmp_path / "s.json"
    )

    assert main(["--egress", str(path), "--json"]) == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["assignments"] == {"a": "http://h:1"}


def test_egress_missing_state_is_usage_error(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--egress", str(tmp_path / "none.json")]) == EXIT_USAGE
    assert "E-EGRESS-STATE" in capsys.readouterr().err


# ------------------------------------------------------------------- diagnostics


def test_diagnose_prints_the_newest_bundle(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    from datetime import datetime, timezone

    from consent_signup.diagnostics import Capture, write_bundle

    bundle = write_bundle(
        Capture(
            run_id="run-1",
            step="verify",
            at=datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc),
        ),
        tmp_path,
    )

    assert main(["--diagnose", "run-1", "--runs-dir", str(tmp_path)]) == EXIT_OK
    out = capsys.readouterr().out
    assert str(bundle.archive) in out
    assert "review every file" in out


def test_diagnose_without_a_bundle_is_usage_error(
    tmp_path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--diagnose", "missing", "--runs-dir", str(tmp_path)]) == EXIT_USAGE
    assert "E-DIAGNOSTICS-NOT-FOUND" in capsys.readouterr().err
