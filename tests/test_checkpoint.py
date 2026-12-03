"""Checkpoint persistence (issue #2, ``SPEC.md`` section 7)."""

from __future__ import annotations

import json
import os
import sys

import pytest

from consent_signup.state import Run, RunState


def test_save_then_load_round_trips(tmp_path) -> None:
    run = Run()
    run.start()
    run.advance()

    path = run.save(tmp_path / "checkpoint.json")
    restored = Run.load(path)

    assert restored.run_id == run.run_id
    assert restored.state is RunState.RUNNING
    assert restored.step == run.step
    assert restored.completed == run.completed


def test_save_creates_parent_directories(tmp_path) -> None:
    run = Run()
    path = run.save(tmp_path / "a" / "b" / "checkpoint.json")
    assert path.exists()


def test_save_leaves_no_temporary_file(tmp_path) -> None:
    run = Run()
    run.save(tmp_path / "checkpoint.json")
    leftovers = [item.name for item in tmp_path.iterdir() if item.name.startswith(".checkpoint-")]
    assert leftovers == []


def test_save_is_atomic_and_leaves_old_file_on_failure(tmp_path, monkeypatch) -> None:
    path = tmp_path / "checkpoint.json"
    run = Run()
    run.save(path)
    before = path.read_text(encoding="utf-8")

    def explode(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", explode)

    with pytest.raises(OSError):
        run.save(path)

    assert path.read_text(encoding="utf-8") == before
    assert not [item for item in tmp_path.iterdir() if item.name.startswith(".checkpoint-")]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits only")
def test_checkpoint_is_owner_only(tmp_path) -> None:
    run = Run()
    path = run.save(tmp_path / "checkpoint.json")
    assert path.stat().st_mode & 0o777 == 0o600


def test_checkpoint_contains_no_credentials(tmp_path) -> None:
    run = Run()
    run.start()
    run.advance()
    text = run.save(tmp_path / "checkpoint.json").read_text(encoding="utf-8").lower()

    for banned in ("password", "otp", "auth_token", "cookie", "bearer", "@"):
        assert banned not in text


def test_strict_mode_rejects_an_unknown_field(tmp_path) -> None:
    run = Run()
    path = run.save(tmp_path / "checkpoint.json")

    data = json.loads(path.read_text(encoding="utf-8"))
    data["origin"] = "a future version"
    path.write_text(json.dumps(data), encoding="utf-8")

    assert Run.load(path).state is RunState.IDLE
    with pytest.raises(ValueError, match="unexpected checkpoint field"):
        Run.load(path, strict=True)


def test_load_propagates_a_bad_schema(tmp_path) -> None:
    path = tmp_path / "checkpoint.json"
    path.write_text(json.dumps({"schema": 2}), encoding="utf-8")
    with pytest.raises(ValueError, match="unsupported checkpoint schema"):
        Run.load(path)
