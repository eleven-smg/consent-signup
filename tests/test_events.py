"""Event log and the ``Sensitive`` wrapper (issue #10, ``SPEC.md`` section 6)."""

from __future__ import annotations

import json

from consent_signup.events import EventLog, Sensitive
from consent_signup.redact import MASK


def test_event_is_written_as_one_json_line(tmp_path) -> None:
    log = EventLog(tmp_path / "events.jsonl")
    log.write("step.start", step="verify", state="running")

    lines = (tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["event"] == "step.start"
    assert record["step"] == "verify"
    assert record["state"] == "running"
    assert record["at"].endswith("+00:00")


def test_empty_fields_are_omitted(tmp_path) -> None:
    log = EventLog(tmp_path / "events.jsonl")
    log.write("run.start")

    record = json.loads((tmp_path / "events.jsonl").read_text(encoding="utf-8"))
    assert set(record) == {"at", "event"}


def test_detail_is_redacted_before_write(tmp_path) -> None:
    log = EventLog(tmp_path / "events.jsonl")
    log.write(
        "mailbox.poll",
        step="verify",
        detail={"email": "devine@example.com", "code": "483920", "count": 2},
    )

    raw = (tmp_path / "events.jsonl").read_text(encoding="utf-8")
    assert "devine@example.com" not in raw
    assert "483920" not in raw

    record = log.read()[-1]
    assert record["detail"]["email"] == MASK
    assert record["detail"]["code"] == MASK
    assert record["detail"]["count"] == 2


def test_event_names_and_codes_survive(tmp_path) -> None:
    log = EventLog(tmp_path / "events.jsonl")
    log.write("step.fail", step="verify", code="E-OTP-EXPIRED")

    record = log.read()[-1]
    assert record["event"] == "step.fail"
    assert record["code"] == "E-OTP-EXPIRED"


def test_read_of_missing_file_is_empty(tmp_path) -> None:
    assert EventLog(tmp_path / "nothing.jsonl").read() == []


def test_append_does_not_truncate(tmp_path) -> None:
    log = EventLog(tmp_path / "events.jsonl")
    log.write("one")
    log.write("two")
    assert [record["event"] for record in log.read()] == ["one", "two"]


def test_sensitive_hides_itself_in_str_and_repr() -> None:
    secret = Sensitive("hunter2")
    assert str(secret) == MASK
    assert repr(secret) == f"Sensitive({MASK})"
    assert secret.reveal() == "hunter2"
    assert secret == Sensitive("hunter2")


def test_sensitive_in_a_log_line_stays_hidden(tmp_path) -> None:
    log = EventLog(tmp_path / "events.jsonl")
    log.write("vault.read", detail={"note": f"value was {Sensitive('hunter2')}"})
    assert "hunter2" not in (tmp_path / "events.jsonl").read_text(encoding="utf-8")
