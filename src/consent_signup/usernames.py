"""Username queue and generator.

Two pieces, one shape:

* ``UsernameVault`` — ``data/usernames.txt`` in order, with a state sidecar that remembers
  ``taken`` / ``used`` / ``invalid`` and a cursor that is the **last attempted name**, not a line
  number. Deleting a line therefore cannot shift every status onto the wrong entry.
* ``UsernameGenerator`` — when the list runs out, build ``base``, ``base`` + a short token, then a
  longer token, staying inside X's 15-character rule.

Both validate before anything is typed: 1–15 characters, letters, digits and underscore only, no
leading or trailing underscore, not purely numeric.

No network call and no browser: the caller passes an availability check, this module only produces
candidates and records what happened to them.
"""

from __future__ import annotations

import contextlib
import json
import os
import random
import secrets
import tempfile
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

USERNAME_SCHEMA = 1
MAX_LENGTH = 15
MIN_LENGTH = 1

AVAILABLE = "available"
TAKEN = "taken"
USED = "used"
FAILED = "failed"
INVALID = "invalid"
STATUSES: frozenset[str] = frozenset({AVAILABLE, TAKEN, USED, FAILED, INVALID})

#: Statuses that must never be proposed again.
SETTLED: frozenset[str] = frozenset({TAKEN, USED, INVALID})

E_USERNAME_EMPTY = "E-VAULT-USERNAME-EMPTY"
E_USERNAME_EXHAUSTED = "E-VAULT-USERNAME-EXHAUSTED"
E_USERNAME_INVALID = "E-VAULT-USERNAME-INVALID"

#: Digits are allowed anywhere except as the first character of the whole name.
ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"
FIRST = "abcdefghijklmnopqrstuvwxyz"


class UsernameError(ValueError):
    """A username is invalid, exhausted or cannot be recorded."""

    code = E_USERNAME_INVALID

    def __init__(self, message: str, *, code: str | None = None, attempts: int = 0) -> None:
        super().__init__(message)
        self.code = code or type(self).code
        self.attempts = attempts


class UsernameExhausted(UsernameError):
    code = E_USERNAME_EXHAUSTED


def _utc_now() -> str:
    return datetime.now(tz=timezone.utc).isoformat(timespec="seconds")


def normalise(name: str) -> str:
    """Trim and lowercase. X treats names case-insensitively."""
    return name.strip().lower()


def validate(name: str) -> str:
    """Return the normalised name, or raise ``UsernameError`` with ``E-USERNAME-INVALID``."""
    value = normalise(name)
    if not (MIN_LENGTH <= len(value) <= MAX_LENGTH):
        raise UsernameError(f"username must be {MIN_LENGTH}-{MAX_LENGTH} characters: {name!r}")
    if not all(character in ALPHABET + "_" for character in value):
        raise UsernameError(f"username may only contain letters, digits and underscore: {name!r}")
    if value.startswith("_") or value.endswith("_"):
        raise UsernameError(f"username must not start or end with underscore: {name!r}")
    if value.isdigit():
        raise UsernameError(f"username must not be only digits: {name!r}")
    if value[0] not in FIRST:
        raise UsernameError(f"username must start with a letter: {name!r}")
    return value


@dataclass(frozen=True)
class Entry:
    status: str
    at: str = ""
    account: str = ""
    source: str = ""


class UsernameVault:
    """Read the list, remember what happened, and hand out the next candidate."""

    def __init__(
        self,
        source: str | Path = "data/usernames.txt",
        state_path: str | Path | None = None,
    ) -> None:
        self.source = Path(source)
        self.state_path = Path(state_path) if state_path else self.source.with_suffix(".state.json")
        self.names: list[str] = []
        self.entries: dict[str, Entry] = {}
        self.cursor: str = ""
        self.reload()

    # ------------------------------------------------------------------ loading

    def reload(self) -> None:
        self.names = self._read_source()
        saved = self._read_state()
        raw_entries = saved.get("entries", {})
        entries: dict[str, Entry] = {}
        if isinstance(raw_entries, dict):
            for name, value in raw_entries.items():
                if not isinstance(value, dict):
                    continue
                status = str(value.get("status", AVAILABLE))
                if status not in STATUSES:
                    continue
                entries[normalise(str(name))] = Entry(
                    status=status,
                    at=str(value.get("at", "")),
                    account=str(value.get("account", "")),
                    source=str(value.get("source", "")),
                )
        self.entries = entries
        self.cursor = normalise(str(saved.get("cursor", "")))

    def _read_source(self) -> list[str]:
        if not self.source.exists():
            return []
        seen: set[str] = set()
        values: list[str] = []
        for line_number, line in enumerate(
            self.source.read_text(encoding="utf-8-sig").splitlines(), start=1
        ):
            value = normalise(line)
            if not value or value.startswith("#"):
                continue
            if value in seen:
                warnings.warn(
                    f"duplicate username at line {line_number} ignored",
                    RuntimeWarning,
                    stacklevel=2,
                )
                continue
            seen.add(value)
            values.append(value)
        return values

    def _read_state(self) -> dict[str, Any]:
        if not self.state_path.exists():
            return {}
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise UsernameError(f"username state is not valid JSON: {exc}") from exc
        if not isinstance(data, dict) or data.get("schema") != USERNAME_SCHEMA:
            raise UsernameError("unsupported username state schema")
        return data

    # ------------------------------------------------------------------ saving

    def save(self) -> Path:
        payload = {
            "schema": USERNAME_SCHEMA,
            "cursor": self.cursor,
            "entries": {
                name: {
                    "status": entry.status,
                    "at": entry.at,
                    **({"account": entry.account} if entry.account else {}),
                    **({"source": entry.source} if entry.source else {}),
                }
                for name, entry in sorted(self.entries.items())
            },
        }
        text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            dir=self.state_path.parent, prefix=".usernames-", suffix=".tmp"
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            with contextlib.suppress(OSError):
                os.chmod(temporary, 0o600)
            os.replace(temporary, self.state_path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
        return self.state_path

    @contextmanager
    def _locked(self) -> Iterator[None]:
        lock_path = self.state_path.with_name(self.state_path.name + ".lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as exc:
            raise UsernameError(f"username vault is locked: {lock_path}") from exc
        try:
            os.write(descriptor, str(os.getpid()).encode("ascii"))
            os.close(descriptor)
            yield
        finally:
            lock_path.unlink(missing_ok=True)

    # ------------------------------------------------------------------ queue

    @property
    def known(self) -> frozenset[str]:
        """Every name already settled, plus every source name, so a generator never repeats one."""
        return frozenset(self.entries) | frozenset(self.names)

    def next_username(self) -> str | None:
        """The next candidate after the cursor, skipping settled names.

        Invalid entries are marked ``invalid`` and skipped, not returned. Exhaustion returns
        ``None``; the caller hands off to ``UsernameGenerator``.
        """
        if not self.names:
            return None

        with self._locked():
            self.reload()
            start = 0
            if self.cursor in self.names:
                start = self.names.index(self.cursor) + 1

            for offset in range(len(self.names)):
                name = self.names[(start + offset) % len(self.names)]
                entry = self.entries.get(name)
                if entry is not None and entry.status in SETTLED:
                    continue
                try:
                    validate(name)
                except UsernameError:
                    self.entries[name] = Entry(status=INVALID, at=_utc_now())
                    continue
                self.cursor = name
                self.save()
                return name
            self.save()
            return None

    def mark_taken(self, name: str, *, at: str | None = None) -> Entry:
        return self._mark(name, TAKEN, at=at)

    def mark_used(self, name: str, *, account: str = "", at: str | None = None) -> Entry:
        return self._mark(name, USED, at=at, account=account)

    def mark_failed(self, name: str, *, at: str | None = None) -> Entry:
        return self._mark(name, FAILED, at=at)

    def mark_invalid(self, name: str, *, at: str | None = None) -> Entry:
        return self._mark(name, INVALID, at=at)

    def _mark(self, name: str, status: str, *, at: str | None = None, account: str = "") -> Entry:
        value = normalise(name)
        if status not in STATUSES:
            raise UsernameError(f"unknown username status: {status!r}")
        with self._locked():
            self.reload()
            previous = self.entries.get(value)
            entry = Entry(
                status=status,
                at=at or _utc_now(),
                account=account or (previous.account if previous else ""),
                source=previous.source if previous else "",
            )
            self.entries[value] = entry
            self.cursor = value
            self.save()
            return entry

    def add_generated(self, name: str, *, account: str = "", at: str | None = None) -> Entry:
        """Record a generated name in the same state file, with ``source: generated``."""
        value = validate(name)
        with self._locked():
            self.reload()
            entry = Entry(
                status=USED if account else AVAILABLE,
                at=at or _utc_now(),
                account=account,
                source="generated",
            )
            self.entries[value] = entry
            self.cursor = value
            self.save()
            return entry

    def summary(self) -> dict[str, int]:
        counts = {status: 0 for status in sorted(STATUSES)}
        for name in self.names:
            entry = self.entries.get(name)
            status = entry.status if entry else AVAILABLE
            counts[status] = counts.get(status, 0) + 1
        for name, entry in self.entries.items():
            if name not in self.names:
                counts[entry.status] = counts.get(entry.status, 0) + 1
        counts["total"] = len(self.names) + sum(
            1 for name in self.entries if name not in self.names
        )
        return counts


@dataclass
class UsernameGenerator:
    """Build candidates from a base name, inside the platform rules."""

    base: str
    exclude: frozenset[str] = frozenset()
    max_attempts: int = 25
    rng: random.Random = field(default_factory=secrets.SystemRandom)

    def __post_init__(self) -> None:
        value = validate(self.base)
        if len(value) > MAX_LENGTH:
            raise UsernameError(f"base name is longer than {MAX_LENGTH} characters")
        self.base = value
        self.exclude = frozenset(normalise(name) for name in self.exclude)

    def _token(self, length: int) -> str:
        body = "".join(self.rng.choice(ALPHABET) for _ in range(length))
        room_for_underscore = len(self.base) + length + 1 <= MAX_LENGTH
        if room_for_underscore and length >= 3 and self.rng.random() < 0.35:
            return "_" + body
        return body

    def candidates(self) -> Iterator[str]:
        """The order: base alone, then short tokens, then longer tokens."""
        if self.base not in self.exclude:
            yield self.base
        length = 2
        while True:
            yield self.base + self._token(length)
            length = 2 if length >= 8 else length + 1

    def generate(self) -> str:
        """The first unused candidate, or ``UsernameExhausted`` after ``max_attempts``."""
        attempts = 0
        for candidate in self.candidates():
            if attempts >= self.max_attempts:
                break
            attempts += 1
            if candidate in self.exclude:
                continue
            try:
                value = validate(candidate)
            except UsernameError:
                continue
            return value
        raise UsernameExhausted(
            f"no free username after {attempts} attempt(s) from base {self.base!r}",
            attempts=attempts,
        )
