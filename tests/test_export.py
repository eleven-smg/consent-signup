"""Tests for the redacted JSONL export (#20)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from consent_signup.export import (
    E_EXPORT_BAD_EVENT,
    E_EXPORT_NO_EVENTS,
    E_EXPORT_RESCAN,
    ExportError,
    export_run,
)


def write_events(run_dir: Path, records: list[dict[str, object]]) -> Path:
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / "events.jsonl"
    path.write_text(
        "\n".join(json.dumps(record, sort_keys=True) for record in records) + "\n",
        encoding="utf-8",
    )
    return path


def read_export(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_export_writes_valid_jsonl(tmp_path: Path) -> None:
    events = write_events(
        tmp_path / "run-1",
        [
            {"at": "2026-12-04T01:00:00+00:00", "event": "started", "step": "email"},
            {"at": "2026-12-04T01:00:01+00:00", "event": "advanced", "step": "captcha"},
        ],
    )

    result = export_run("run-1", runs_dir=tmp_path)

    assert result.path == events.parent / "export.jsonl"
    assert result.lines == 2
    assert result.skipped == 0
    rows = read_export(result.path)
    assert [row["event"] for row in rows] == ["started", "advanced"]
    assert all(set(row) <= {"at", "event", "step", "state", "code", "detail"} for row in rows)


def test_a_fake_credential_never_reaches_the_export(tmp_path: Path) -> None:
    secret = "ghp_" + "A" * 36
    otp = "654321"
    email = "devine+x01@gmail.com"
    write_events(
        tmp_path / "run-1",
        [
            {
                "at": "2026-12-04T01:00:00+00:00",
                "event": "signup",
                "detail": {
                    "note": f"token {secret} code {otp} mail {email}",
                    "authorization": f"Bearer {secret}",
                },
            }
        ],
    )

    result = export_run("run-1", runs_dir=tmp_path)
    text = result.path.read_text(encoding="utf-8")

    assert secret not in text
    assert otp not in text
    assert email not in text
    assert "[redacted]" in text


def test_a_failed_rescan_aborts_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_events(
        tmp_path / "run-1",
        [
            {
                "at": "2026-12-04T01:00:00+00:00",
                "event": "signup",
                "detail": {"token": "ghp_" + "B" * 36},
            }
        ],
    )
    import consent_signup.export as module

    # Simulate a future sink that forgot the mapping: the re-scan must catch it.
    monkeypatch.setattr(module, "redact_mapping", lambda value: value)

    with pytest.raises(ExportError) as exc:
        export_run("run-1", runs_dir=tmp_path)

    assert exc.value.code == E_EXPORT_RESCAN
    assert exc.value.line == 1
    assert not (tmp_path / "run-1" / "export.jsonl").exists()


def test_step_and_since_filters(tmp_path: Path) -> None:
    write_events(
        tmp_path / "run-1",
        [
            {"at": "2026-12-04T01:00:00+00:00", "event": "a", "step": "email"},
            {"at": "2026-12-04T02:00:00+00:00", "event": "b", "step": "signup"},
            {"at": "2026-12-04T03:00:00+00:00", "event": "c", "step": "signup"},
        ],
    )

    result = export_run(
        "run-1", runs_dir=tmp_path, step="signup", since="2026-12-04T02:30:00+00:00"
    )

    assert result.lines == 1
    assert result.skipped == 2
    assert read_export(result.path)[0]["event"] == "c"


def test_export_accepts_a_run_directory_or_the_events_file(tmp_path: Path) -> None:
    events = write_events(
        tmp_path / "run-1",
        [{"at": "2026-12-04T01:00:00+00:00", "event": "a"}],
    )

    by_dir = export_run(tmp_path / "run-1", destination=tmp_path / "a.jsonl")
    by_file = export_run(events, destination=tmp_path / "b.jsonl")

    assert by_dir.lines == 1
    assert by_file.lines == 1
    assert (tmp_path / "a.jsonl").read_text(encoding="utf-8") == (tmp_path / "b.jsonl").read_text(
        encoding="utf-8"
    )


def test_missing_event_log_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ExportError) as exc:
        export_run("absent", runs_dir=tmp_path)
    assert exc.value.code == E_EXPORT_NO_EVENTS


def test_invalid_json_names_the_line(tmp_path: Path) -> None:
    run_dir = tmp_path / "run-1"
    run_dir.mkdir()
    (run_dir / "events.jsonl").write_text('{"ok": true}\nnot json\n', encoding="utf-8")

    with pytest.raises(ExportError) as exc:
        export_run("run-1", runs_dir=tmp_path)

    assert exc.value.code == E_EXPORT_BAD_EVENT
    assert exc.value.line == 2


def test_bad_since_is_refused(tmp_path: Path) -> None:
    write_events(tmp_path / "run-1", [{"at": "2026-12-04T01:00:00+00:00", "event": "a"}])
    with pytest.raises(ExportError) as exc:
        export_run("run-1", runs_dir=tmp_path, since="yesterday")
    assert exc.value.code == E_EXPORT_BAD_EVENT
