"""Redacted event log for a run.

The log exists so that "what happened" can be answered without a screenshot, and so that the
answer can be shared publicly. Every record is redacted before it is written; see
``SPEC.md`` section 6.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, cast

from .redact import MASK, redact_mapping


class Sensitive:
    """A value that must never be printed by accident.

    Wrapping is opt-in, not enforced; the point is that ``f"{value}"`` and ``repr`` both
    produce :data:`MASK`, so a careless log line cannot leak it. Call :meth:`reveal` at the
    one place that genuinely needs the value (typing it into a field).
    """

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        """Return the underlying value. Call sites should be few and obvious."""
        return self._value

    def __str__(self) -> str:
        return MASK

    def __repr__(self) -> str:
        return f"Sensitive({MASK})"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Sensitive):
            return self._value == other._value
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self._value)


def _now() -> str:
    return datetime.now(tz=timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Event:
    """One line of ``events.jsonl``."""

    at: str
    event: str
    step: str | None = None
    state: str | None = None
    code: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)

    def as_record(self) -> dict[str, Any]:
        record = {key: value for key, value in asdict(self).items() if value not in (None, {})}
        return cast(dict[str, Any], redact_mapping(record))


class EventLog:
    """Appends redacted events to a JSONL file, one object per line."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def write(
        self,
        event: str,
        *,
        step: str | None = None,
        state: str | None = None,
        code: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> Event:
        record = Event(
            at=_now(),
            event=event,
            step=step,
            state=state,
            code=code,
            detail=detail or {},
        )
        line = json.dumps(record.as_record(), sort_keys=True, ensure_ascii=False)

        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line + "\n")
        return record

    def read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]
