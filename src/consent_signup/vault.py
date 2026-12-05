"""File-backed email vault.

The operator owns a list of addresses — the base Gmail address plus the plus-aliases and
dot-streaks that reach the same inbox. This module is the queue over that list: it decides which
address is next, remembers what happened to each one, and never hands the same spelling out twice.

Two files, on purpose:

* ``data/emails.txt`` — the operator's list, read-only. One address per line, ``#`` comments.
* ``data/emails.state.json`` — the tool's memory. Atomic writes, owner-only permissions.

Why the state is a sidecar instead of a rewrite of the list: the operator must be able to edit the
list without the tool fighting them, and a crash must not lose the record of which address was
already used.

Deduplication is by **spelling**, not by mailbox. ``devine+x01@gmail.com`` and
``devine+x02@gmail.com`` are the same inbox and different accounts to the platform; collapsing them
would defeat the whole point of aliasing. Gmail's delivery identity is exposed by
``aliases.GmailAddress.identity`` for the places that need it.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .aliases import AliasGenerator

VAULT_SCHEMA = 1
RESERVE_TTL_SECONDS = 600

_ADDRESS = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

AVAILABLE = "available"
RESERVED = "reserved"
USED = "used"
FAILED = "failed"

#: How many generated aliases to try before giving up. The generator already refuses to repeat a
#: spelling; this bound is about a caller that keeps asking after the space is genuinely empty.
GENERATE_ATTEMPTS = 50

E_EMAIL_EMPTY = "E-VAULT-EMAIL-EMPTY"
E_EMAIL_EXHAUSTED = "E-VAULT-EMAIL-EXHAUSTED"


class VaultBusy(RuntimeError):
    """Another process holds the vault lock. Refusing is safer than racing it."""


class AddressUnavailable(RuntimeError):
    """The address exists but is not available to reserve."""


class VaultExhausted(RuntimeError):
    """No usable address is left, including generated ones.

    Carries the failure ``code`` and the number of candidates ``tried`` so the caller can report
    something more useful than "failed".
    """

    code = E_EMAIL_EXHAUSTED

    def __init__(self, message: str, *, tried: int) -> None:
        super().__init__(message)
        self.tried = tried


def normalise(raw: str) -> str:
    """The vault key for an address: trimmed and lowercased, spelling otherwise intact."""
    return raw.strip().lower()


def valid(raw: str) -> bool:
    return bool(_ADDRESS.match(normalise(raw)))


def _utc(now: datetime | None = None) -> datetime:
    return now or datetime.now(tz=timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


@dataclass
class Entry:
    """What the vault remembers about one address."""

    address: str
    status: str = AVAILABLE
    source: str = "vault"
    account: str | None = None
    at: str | None = None
    reserved_until: str | None = None
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"status": self.status, "source": self.source}
        if self.account:
            data["account"] = self.account
        if self.at:
            data["at"] = self.at
        if self.reserved_until:
            data["reserved_until"] = self.reserved_until
        if self.reason:
            data["reason"] = self.reason
        return data

    @classmethod
    def from_dict(cls, address: str, data: dict[str, Any]) -> Entry:
        return cls(
            address=address,
            status=str(data.get("status", AVAILABLE)),
            source=str(data.get("source", "vault")),
            account=data.get("account"),
            at=data.get("at"),
            reserved_until=data.get("reserved_until"),
            reason=data.get("reason"),
        )


@dataclass
class EmailVault:
    """A queue of addresses with durable state."""

    source: Path
    state_path: Path
    reserve_ttl: int = RESERVE_TTL_SECONDS
    entries: dict[str, Entry] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)

    def __init__(
        self,
        source: str | Path,
        state_path: str | Path | None = None,
        *,
        reserve_ttl: int = RESERVE_TTL_SECONDS,
    ) -> None:
        self.source = Path(source)
        self.state_path = Path(state_path) if state_path else self.source.with_suffix(".state.json")
        self.reserve_ttl = reserve_ttl
        self.entries = {}
        self.order = []
        self.reload()

    # ------------------------------------------------------------------ loading

    def reload(self) -> None:
        """Read the source list and merge it with the saved state."""
        saved = self._read_state()
        self.entries = {}
        self.order = []

        for raw in self._read_source():
            address = normalise(raw)
            entry = saved.get(address) or Entry(address=address)
            self.entries[address] = entry
            self.order.append(address)

        # State entries for addresses the operator removed stay known, so a generated alias is
        # never silently reused, but they are not part of the queue.
        for address, entry in saved.items():
            if address not in self.entries:
                self.entries[address] = entry

    def _read_source(self) -> list[str]:
        if not self.source.exists():
            return []

        seen: set[str] = set()
        addresses: list[str] = []
        # utf-8-sig: Notepad and PowerShell write a BOM, and a BOM on the first address turns it
        # into a different string that no longer matches the operator's inbox.
        for line in self.source.read_text(encoding="utf-8-sig").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            address = normalise(stripped)
            if address in seen or not valid(address):
                continue
            seen.add(address)
            addresses.append(address)
        return addresses

    def _read_state(self) -> dict[str, Entry]:
        if not self.state_path.exists():
            return {}
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"vault state is not valid JSON: {exc}") from exc

        schema = data.get("schema") if isinstance(data, dict) else None
        if not isinstance(data, dict) or schema != VAULT_SCHEMA:
            raise ValueError(f"unsupported vault schema: {schema!r}")

        raw_entries = data.get("entries", {})
        if not isinstance(raw_entries, dict):
            raise ValueError("vault state has no entries object")
        return {
            normalise(address): Entry.from_dict(normalise(address), value)
            for address, value in raw_entries.items()
            if isinstance(value, dict)
        }

    # ------------------------------------------------------------------ saving

    def save(self) -> Path:
        """Write the state atomically, owner-readable only."""
        payload = {
            "schema": VAULT_SCHEMA,
            "entries": {
                address: entry.to_dict() for address, entry in sorted(self.entries.items())
            },
        }
        text = json.dumps(payload, indent=2, sort_keys=True) + "\n"

        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            dir=self.state_path.parent, prefix=".vault-", suffix=".tmp"
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, self.state_path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
        return self.state_path

    # ------------------------------------------------------------------ queue

    @property
    def addresses(self) -> list[str]:
        """The queue, in file order."""
        return list(self.order)

    @property
    def known(self) -> frozenset[str]:
        """Every spelling the vault has seen, including generated ones."""
        return frozenset(self.entries)

    def status(self, address: str) -> str | None:
        entry = self.entries.get(normalise(address))
        return entry.status if entry else None

    def next_address(self, now: datetime | None = None) -> str | None:
        """First usable address: available, or reserved by a run that has since died."""
        moment = _utc(now)
        for address in self.order:
            entry = self.entries[address]
            if entry.status == AVAILABLE:
                return address
            if (
                entry.status == RESERVED
                and entry.reserved_until
                and _parse(entry.reserved_until) <= moment
            ):
                return address
        return None

    def reserve(
        self, address: str, *, account: str | None = None, now: datetime | None = None
    ) -> Entry:
        """Claim an address for a run. Reservation expires, so a crash does not burn it.

        The read-check-write happens under an exclusive lock file, and the state is re-read inside
        it, so two runs cannot reserve the same address by racing. A lock that is already held is a
        refusal (:class:`VaultBusy`), never a wait: waiting turns a stuck run into a hung UI.
        """
        key = normalise(address)
        with self._locked():
            self.reload()
            entry = self.entries.get(key)
            if entry is None:
                raise KeyError(f"address not in vault: {address}")

            moment = _utc(now)
            if entry.status not in {AVAILABLE, RESERVED}:
                raise AddressUnavailable(f"address is {entry.status}: {address}")
            if (
                entry.status == RESERVED
                and entry.reserved_until
                and _parse(entry.reserved_until) > moment
            ):
                raise AddressUnavailable(
                    f"address is reserved until {entry.reserved_until}: {address}"
                )

            entry.status = RESERVED
            entry.account = account or entry.account
            entry.at = _iso(moment)
            entry.reserved_until = _iso(moment + timedelta(seconds=self.reserve_ttl))
            self.save()
            return entry

    @contextmanager
    def _locked(self) -> Iterator[None]:
        """Hold ``<state>.lock`` for one read-modify-write cycle."""
        lock_path = self.state_path.with_name(self.state_path.name + ".lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as exc:
            raise VaultBusy(f"vault is locked by another run: {lock_path}") from exc

        try:
            os.write(descriptor, str(os.getpid()).encode("ascii"))
            os.close(descriptor)
            yield
        finally:
            lock_path.unlink(missing_ok=True)

    def next_generated(
        self,
        base: str,
        *,
        tags: Iterable[str] = (),
        attempts: int = GENERATE_ATTEMPTS,
        now: datetime | None = None,
    ) -> str:
        """Add and return a fresh alias when the operator's list is empty.

        Raises :class:`VaultExhausted` with ``tried`` set when ``attempts`` candidates were all
        rejected or the generator ran out. That count is the difference between a useful error and
        "it did not work".
        """
        generator = AliasGenerator(base, tags=tuple(tags), exclude=self.known)
        tried = 0
        while tried < attempts:
            candidate = generator.next_alias()
            if candidate is None:
                break
            tried += 1
            key = normalise(candidate)
            if key in self.entries:
                continue
            self.add_generated(key, now=now)
            return key

        raise VaultExhausted(f"no generated alias left after {tried} candidate(s)", tried=tried)

    def next_address_or_generate(
        self,
        base: str,
        *,
        tags: Iterable[str] = (),
        attempts: int = GENERATE_ATTEMPTS,
        now: datetime | None = None,
    ) -> str:
        """The queue if it has anything left, otherwise a generated alias."""
        address = self.next_address(now=now)
        if address is not None:
            return address
        return self.next_generated(base, tags=tags, attempts=attempts, now=now)

    def mark_used(
        self, address: str, *, account: str | None = None, now: datetime | None = None
    ) -> Entry:
        return self._finish(address, USED, account=account, now=now)

    def mark_failed(
        self,
        address: str,
        *,
        reason: str | None = None,
        account: str | None = None,
        now: datetime | None = None,
    ) -> Entry:
        return self._finish(address, FAILED, reason=reason, account=account, now=now)

    def _finish(
        self,
        address: str,
        status: str,
        *,
        reason: str | None = None,
        account: str | None,
        now: datetime | None,
    ) -> Entry:
        key = normalise(address)
        entry = self.entries.get(key)
        if entry is None:
            raise KeyError(f"address not in vault: {address}")

        entry.status = status
        entry.reason = reason if status == FAILED else None
        entry.account = account or entry.account
        entry.at = _iso(_utc(now))
        entry.reserved_until = None
        self.save()
        return entry

    def add_generated(self, address: str, *, now: datetime | None = None) -> Entry:
        """Record an alias from ``AliasGenerator`` and put it at the back of the queue."""
        key = normalise(address)
        if not valid(key):
            raise ValueError(f"not an email address: {address!r}")
        if key in self.entries:
            return self.entries[key]

        entry = Entry(
            address=key,
            status=AVAILABLE,
            source="generated",
            at=_iso(_utc(now)),
        )
        self.entries[key] = entry
        self.order.append(key)
        self.save()
        return entry

    # ------------------------------------------------------------------ report

    def summary(self) -> dict[str, int]:
        counts = {AVAILABLE: 0, RESERVED: 0, USED: 0, FAILED: 0}
        for address in self.order:
            counts[self.entries[address].status] = counts.get(self.entries[address].status, 0) + 1
        return counts
