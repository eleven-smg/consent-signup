"""Append-only account record.

One JSON object per line in ``data/accounts.jsonl``. Two record kinds:

* ``create`` — everything known when an account is confirmed.
* ``update`` — a later status, health result or warm-up stage.

The file is append-only on purpose. A crash can leave one partial last line; the reader warns and
skips it, and every earlier row survives. Folding the records gives the current state, while the
history remains auditable.

The record never stores a password or a TOTP secret. It stores a reference such as
``consent-signup/accounts/<id>/password``; the value lives in the OS keyring (#38).
"""

from __future__ import annotations

import contextlib
import csv
import json
import os
import warnings
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

ACCOUNT_SCHEMA = 1
CREATE = "create"
UPDATE = "update"

STATUSES: frozenset[str] = frozenset(
    {"confirmed", "suspended", "protected", "logged-out", "unknown", "skipped"}
)

#: Fields an update record may carry.
UPDATE_FIELDS: frozenset[str] = frozenset(
    {
        "status",
        "health",
        "warmup_stage",
        "twofa",
        "proxy_label",
        "profile_dir",
        "bio",
        "avatar",
    }
)

E_ACCOUNT_CORRUPT = "E-ACCOUNT-CORRUPT"
E_ACCOUNT_DUPLICATE = "E-ACCOUNT-DUPLICATE"
E_ACCOUNT_UNKNOWN = "E-ACCOUNT-UNKNOWN"
E_ACCOUNT_EXPORT_INSIDE_REPO = "E-ACCOUNT-EXPORT-INSIDE-REPO"

CSV_FIELDS: tuple[str, ...] = (
    "account_id",
    "platform",
    "username",
    "display_name",
    "birthdate",
    "bio",
    "avatar",
    "email",
    "alias_used",
    "email_identity",
    "password_ref",
    "password_source",
    "proxy_label",
    "profile_dir",
    "created_at",
    "status",
    "health_score",
    "health_checked_at",
    "warmup_stage",
    "twofa",
)


class AccountError(RuntimeError):
    """A record cannot be read, appended or exported."""

    def __init__(self, message: str, *, code: str = E_ACCOUNT_CORRUPT) -> None:
        super().__init__(message)
        self.code = code


def _utc_now() -> str:
    return datetime.now(tz=timezone.utc).isoformat(timespec="seconds")


def _text(value: str, field_name: str) -> str:
    value = value.strip()
    if not value:
        raise AccountError(f"{field_name} must not be empty")
    return value


@dataclass(frozen=True)
class Account:
    """The folded state of one confirmed account."""

    account_id: str
    platform: str
    username: str
    display_name: str = ""
    birthdate: str = ""
    bio: str = ""
    avatar: str = ""
    email: str = ""
    alias_used: str = ""
    email_identity: str = ""
    password_ref: str = ""
    password_source: str = ""
    proxy_label: str = ""
    profile_dir: str = ""
    created_at: str = ""
    status: str = "confirmed"
    health: dict[str, Any] = field(default_factory=lambda: {"score": None, "checked_at": None})
    warmup_stage: int = 0
    twofa: str = "off"

    def to_dict(self) -> dict[str, Any]:
        return {
            "account_id": self.account_id,
            "platform": self.platform,
            "username": self.username,
            "display_name": self.display_name,
            "birthdate": self.birthdate,
            "bio": self.bio,
            "avatar": self.avatar,
            "email": self.email,
            "alias_used": self.alias_used,
            "email_identity": self.email_identity,
            "password_ref": self.password_ref,
            "password_source": self.password_source,
            "proxy_label": self.proxy_label,
            "profile_dir": self.profile_dir,
            "created_at": self.created_at,
            "status": self.status,
            "health": dict(self.health),
            "warmup_stage": self.warmup_stage,
            "twofa": self.twofa,
        }

    def with_update(self, record: dict[str, Any]) -> Account:
        changes = {key: record[key] for key in UPDATE_FIELDS if key in record}
        if "status" in changes and changes["status"] not in STATUSES:
            raise AccountError(f"unknown status: {changes['status']!r}")
        if "warmup_stage" in changes and not isinstance(changes["warmup_stage"], int):
            raise AccountError("warmup_stage must be an integer")
        return replace(self, **changes)

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> Account:
        health = record.get("health")
        if not isinstance(health, dict):
            health = {"score": None, "checked_at": None}
        return cls(
            account_id=_text(str(record.get("account_id", "")), "account_id"),
            platform=_text(str(record.get("platform", "")), "platform"),
            username=_text(str(record.get("username", "")), "username"),
            display_name=str(record.get("display_name", "")),
            birthdate=str(record.get("birthdate", "")),
            bio=str(record.get("bio", "")),
            avatar=str(record.get("avatar", "")),
            email=str(record.get("email", "")),
            alias_used=str(record.get("alias_used", "")),
            email_identity=str(record.get("email_identity", "")),
            password_ref=str(record.get("password_ref", "")),
            password_source=str(record.get("password_source", "")),
            proxy_label=str(record.get("proxy_label", "")),
            profile_dir=str(record.get("profile_dir", "")),
            created_at=str(record.get("created_at", "")),
            status=str(record.get("status", "confirmed")),
            health=health,
            warmup_stage=int(record.get("warmup_stage", 0)),
            twofa=str(record.get("twofa", "off")),
        )


class AccountStore:
    """Append, fold and export the account record."""

    def __init__(self, path: str | Path = "data/accounts.jsonl") -> None:
        self.path = Path(path)

    # ------------------------------------------------------------------ reading

    def records(self) -> list[dict[str, Any]]:
        """Every complete record, in file order.

        A partial final line is a crashed append. It is skipped with a warning; earlier rows are
        untouched. A corrupt line anywhere else is a hard error, because silently dropping history
        would make the record lie about an account.
        """
        if not self.path.exists():
            return []

        lines = self.path.read_text(encoding="utf-8-sig").splitlines()
        records: list[dict[str, Any]] = []
        for index, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                if self._is_last_content_line(lines, index):
                    warnings.warn(
                        f"skipping a partial final account record at line {index}",
                        RuntimeWarning,
                        stacklevel=2,
                    )
                    break
                raise AccountError(f"corrupt account record at line {index}") from None

            if not isinstance(value, dict):
                raise AccountError(f"account record at line {index} is not an object")
            if value.get("schema") != ACCOUNT_SCHEMA:
                raise AccountError(
                    f"unsupported account schema at line {index}: {value.get('schema')!r}"
                )
            if value.get("kind") not in {CREATE, UPDATE}:
                raise AccountError(f"unknown record kind at line {index}: {value.get('kind')!r}")
            records.append(value)
        return records

    @staticmethod
    def _is_last_content_line(lines: list[str], index: int) -> bool:
        return all(not line.strip() for line in lines[index:])

    def accounts(self) -> dict[str, Account]:
        """Fold the records into the latest state per account id."""
        folded: dict[str, Account] = {}
        for record in self.records():
            if record["kind"] == CREATE:
                account = Account.from_record(record)
                folded[account.account_id] = account
                continue

            account_id = str(record.get("account_id", ""))
            existing = folded.get(account_id)
            if existing is None:
                raise AccountError(
                    f"update for an unknown account: {account_id}", code=E_ACCOUNT_UNKNOWN
                )
            folded[account_id] = existing.with_update(record)
        return folded

    # ------------------------------------------------------------------ writing

    def append_create(
        self,
        *,
        platform: str,
        username: str,
        email: str,
        alias_used: str,
        email_identity: str = "",
        display_name: str = "",
        birthdate: str = "",
        bio: str = "",
        avatar: str = "",
        password_ref: str = "",
        password_source: str = "",
        proxy_label: str = "",
        profile_dir: str = "",
        account_id: str | None = None,
        created_at: str | None = None,
        status: str = "confirmed",
        health: dict[str, Any] | None = None,
        warmup_stage: int = 0,
        twofa: str = "off",
    ) -> Account:
        """Append a confirmed account, refusing duplicates.

        The caller decides *when* this is safe. Per #37, that is after the profile loads and the
        address is verified, never when the form merely submits.
        """
        platform = _text(platform, "platform")
        username = _text(username, "username")
        email = _text(email, "email")
        alias_used = _text(alias_used, "alias_used")
        if status not in STATUSES:
            raise AccountError(f"unknown status: {status!r}")
        if warmup_stage < 0:
            raise AccountError("warmup_stage must not be negative")

        existing = self.accounts()
        account_id = account_id or str(uuid4())
        if account_id in existing:
            raise AccountError(f"account id already exists: {account_id}", code=E_ACCOUNT_DUPLICATE)

        for account in existing.values():
            if (
                account.platform.casefold() == platform.casefold()
                and account.username.casefold() == username.casefold()
            ):
                raise AccountError(
                    f"{platform}/{username} already exists as {account.account_id}",
                    code=E_ACCOUNT_DUPLICATE,
                )
            if account.alias_used.casefold() == alias_used.casefold():
                raise AccountError(
                    f"alias already used by {account.account_id}: {alias_used}",
                    code=E_ACCOUNT_DUPLICATE,
                )

        account = Account(
            account_id=account_id,
            platform=platform,
            username=username,
            display_name=display_name.strip(),
            birthdate=birthdate.strip(),
            bio=bio.strip(),
            avatar=avatar.strip(),
            email=email,
            alias_used=alias_used.lower(),
            email_identity=email_identity.strip().lower(),
            password_ref=password_ref,
            password_source=password_source,
            proxy_label=proxy_label.strip(),
            profile_dir=profile_dir.strip(),
            created_at=created_at or _utc_now(),
            status=status,
            health=health or {"score": None, "checked_at": None},
            warmup_stage=warmup_stage,
            twofa=twofa,
        )
        record: dict[str, Any] = {"kind": CREATE, "schema": ACCOUNT_SCHEMA}
        record.update(account.to_dict())
        self._append(record)
        return account

    def append_update(
        self, account_id: str, *, at: str | None = None, **changes: object
    ) -> Account:
        """Append a status, health or warm-up change."""
        if account_id not in self.accounts():
            raise AccountError(f"unknown account: {account_id}", code=E_ACCOUNT_UNKNOWN)

        unknown = set(changes) - UPDATE_FIELDS
        if unknown:
            raise AccountError(f"unknown update field(s): {', '.join(sorted(unknown))}")
        if "status" in changes and changes["status"] not in STATUSES:
            raise AccountError(f"unknown status: {changes['status']!r}")

        record: dict[str, Any] = {
            "kind": UPDATE,
            "schema": ACCOUNT_SCHEMA,
            "account_id": account_id,
            "at": at or _utc_now(),
        }
        record.update(changes)
        self._append(record)
        return self.accounts()[account_id]

    def _append(self, record: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n"
        descriptor = os.open(self.path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(line)
            handle.flush()
            os.fsync(handle.fileno())
        with contextlib.suppress(OSError):
            os.chmod(self.path, 0o600)

    # ------------------------------------------------------------------ export

    def export_csv(
        self,
        path: str | Path,
        *,
        include_secrets: bool = False,
        secrets_provider: Callable[[Account], str] | None = None,
        forbid_root: Path | None = None,
    ) -> Path:
        """Write a CSV without secrets by default.

        ``include_secrets`` is the explicit bulk path from #37. It refuses to write inside
        ``forbid_root`` (the repository) because a credential dump in a checkout is one ``git add``
        away from a leak.
        """
        destination = Path(path)
        provider: Callable[[Account], str] | None = None
        if include_secrets:
            if secrets_provider is None:
                raise AccountError("include_secrets needs a secrets provider")
            if forbid_root is not None and _is_inside(destination, forbid_root):
                raise AccountError(
                    f"refusing to write secrets inside the repository: {destination}",
                    code=E_ACCOUNT_EXPORT_INSIDE_REPO,
                )
            provider = secrets_provider

        destination.parent.mkdir(parents=True, exist_ok=True)
        fields = list(CSV_FIELDS)
        if include_secrets:
            fields.append("password")

        with destination.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for account in sorted(
                self.accounts().values(), key=lambda item: (item.created_at, item.account_id)
            ):
                record = account.to_dict()
                row: dict[str, Any] = {
                    "account_id": record["account_id"],
                    "platform": record["platform"],
                    "username": record["username"],
                    "display_name": record["display_name"],
                    "birthdate": record["birthdate"],
                    "bio": record["bio"],
                    "avatar": record["avatar"],
                    "email": record["email"],
                    "alias_used": record["alias_used"],
                    "email_identity": record["email_identity"],
                    "password_ref": record["password_ref"],
                    "password_source": record["password_source"],
                    "proxy_label": record["proxy_label"],
                    "profile_dir": record["profile_dir"],
                    "created_at": record["created_at"],
                    "status": record["status"],
                    "health_score": record["health"].get("score"),
                    "health_checked_at": record["health"].get("checked_at"),
                    "warmup_stage": record["warmup_stage"],
                    "twofa": record["twofa"],
                }
                if provider is not None:
                    row["password"] = provider(account)
                writer.writerow(row)
        with contextlib.suppress(OSError):
            os.chmod(destination, 0o600)
        return destination


def _is_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def masked_rows(accounts: Iterable[Account], mask: Callable[[str], str]) -> list[dict[str, Any]]:
    """The table ``--accounts`` prints: addresses masked, no credential reference value."""
    rows: list[dict[str, Any]] = []
    for account in sorted(accounts, key=lambda item: (item.created_at, item.account_id)):
        rows.append(
            {
                "account_id": account.account_id,
                "platform": account.platform,
                "username": account.username,
                "address": mask(account.alias_used or account.email),
                "status": account.status,
                "health": account.health.get("score"),
                "warmup_stage": account.warmup_stage,
            }
        )
    return rows
