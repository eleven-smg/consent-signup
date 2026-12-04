"""Redacted JSONL export for run review (#20).

A run already writes ``events.jsonl`` through :class:`consent_signup.events.EventLog`, which
redacts before writing. The export does the same work again on the way out, then **re-scans its
own output** before reporting success. The second pass is the point: it catches a future sink
that forgot the filter, or an event written by an older revision, instead of shipping it.

The file is written only after every line passes. A failed re-scan raises
:class:`ExportError` naming the offending line and leaves no partial export behind.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .redact import redact, redact_mapping

E_EXPORT_NO_EVENTS = "E-EXPORT-NO-EVENTS"
E_EXPORT_BAD_EVENT = "E-EXPORT-BAD-EVENT"
E_EXPORT_RESCAN = "E-EXPORT-RESCAN"


class ExportError(RuntimeError):
    """An export cannot be produced without leaking or guessing."""

    def __init__(self, message: str, *, code: str, line: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.line = line


@dataclass(frozen=True)
class ExportResult:
    """What an export produced."""

    path: Path
    lines: int
    skipped: int
    run: str


def _parse_at(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _since_cutoff(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = _parse_at(value)
    if parsed is None:
        raise ExportError(
            f"--since is not an ISO timestamp: {value!r}",
            code=E_EXPORT_BAD_EVENT,
        )
    return parsed


def _events_path(run: str | Path, runs_dir: str | Path) -> Path:
    candidate = Path(run)
    if candidate.is_file():
        return candidate
    if candidate.is_dir():
        return candidate / "events.jsonl"
    return Path(runs_dir) / str(run) / "events.jsonl"


def _load_events(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise ExportError(f"no event log at {path}", code=E_EXPORT_NO_EVENTS)

    events: list[dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ExportError(
                f"event log line {number} is not valid JSON: {exc}",
                code=E_EXPORT_BAD_EVENT,
                line=number,
            ) from exc
        if not isinstance(record, dict):
            raise ExportError(
                f"event log line {number} is not a JSON object",
                code=E_EXPORT_BAD_EVENT,
                line=number,
            )
        events.append(record)
    return events


def _kept(
    record: dict[str, Any],
    *,
    cutoff: datetime | None,
    step: str | None,
) -> bool:
    if step and record.get("step") != step:
        return False
    if cutoff is not None:
        at = _parse_at(str(record.get("at", "")))
        if at is None or at < cutoff:
            return False
    return True


def export_run(
    run: str | Path,
    *,
    runs_dir: str | Path = ".runs",
    destination: str | Path | None = None,
    since: str | None = None,
    step: str | None = None,
) -> ExportResult:
    """Write ``export.jsonl`` for one run, filtered and re-scanned.

    ``run`` is a run id under ``runs_dir``, a run directory, or the events file itself.
    """
    events_path = _events_path(run, runs_dir)
    cutoff = _since_cutoff(since)
    records = _load_events(events_path)

    kept = [record for record in records if _kept(record, cutoff=cutoff, step=step)]
    skipped = len(records) - len(kept)

    lines: list[str] = []
    for number, record in enumerate(kept, start=1):
        safe = redact_mapping(record)
        line = json.dumps(safe, sort_keys=True, ensure_ascii=False)

        # Re-scan the exact bytes that will be written. Do not trust the mapping above.
        if redact(line) != line:
            raise ExportError(
                f"export line {number} still contains a credential-shaped value; "
                "refusing to write the file",
                code=E_EXPORT_RESCAN,
                line=number,
            )
        lines.append(line)

    target = Path(destination) if destination is not None else events_path.parent / "export.jsonl"

    # Build the whole file first, then replace, so a refusal cannot leave half an export.
    payload = "\n".join(lines) + ("\n" if lines else "")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(payload, encoding="utf-8", newline="\n")
    temporary.replace(target)

    return ExportResult(
        path=target,
        lines=len(lines),
        skipped=skipped,
        run=events_path.parent.name,
    )
