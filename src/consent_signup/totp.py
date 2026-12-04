"""Optional TOTP enrolment (#41), off by default.

The secret is a password that changes every 30 seconds, so it gets the same handling as the
account password:

* generated locally from :mod:`secrets`, never requested from a service;
* shown once as an ``otpauth://`` URI in the local UI, never written to disk by default;
* stored in the OS keyring under ``consent-signup/accounts/<id>/totp``;
* the account record keeps only ``totp_ref`` and ``twofa``;
* never in a CSV, a log, an event, a checkpoint or the clipboard.

Nothing here launches a browser or calls the network. The enrolment prompt and the QR rendering
belong to the profile step; this module owns the secret, the code check and the storage contract.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import importlib
import io
import secrets
import struct
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote, urlencode

TWOFA_MODES = ("off", "ask", "on")
TwoFactorMode = Literal["off", "ask", "on"]

E_TOTP_INVALID = "E-TOTP-INVALID"
E_TOTP_SECRET = "E-TOTP-SECRET"  # noqa: S105 - an error code, not a credential
E_TOTP_WRONG_CODE = "E-TOTP-WRONG-CODE"
E_TOTP_PAUSED = "E-TOTP-PAUSED"
E_TOTP_NO_KEYRING = "E-TOTP-NO-KEYRING"
E_TOTP_NO_QR = "E-TOTP-NO-QR"

DEFAULT_PERIOD = 30
DEFAULT_DIGITS = 6
DEFAULT_ISSUER = "X"
MAX_ATTEMPTS = 3


class TotpError(RuntimeError):
    """TOTP enrolment cannot proceed."""

    code = E_TOTP_INVALID

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code or type(self).code


class TotpWrongCode(TotpError):
    code = E_TOTP_WRONG_CODE


class TotpPaused(TotpError):
    """Three wrong codes; stop and let the operator look."""

    code = E_TOTP_PAUSED


class TotpUnavailable(TotpError):
    code = E_TOTP_NO_KEYRING


class TotpQrUnavailable(TotpError):
    code = E_TOTP_NO_QR


@dataclass(frozen=True)
class TwoFactorConfig:
    """``twofa.mode``: off by default, as in the issue."""

    mode: TwoFactorMode = "off"

    def __post_init__(self) -> None:
        if self.mode not in TWOFA_MODES:
            raise TotpError(
                f"twofa.mode must be one of {', '.join(TWOFA_MODES)}", code=E_TOTP_INVALID
            )


def generate_secret(*, size: int = 20) -> str:
    """A base32 secret with no padding, as authenticator apps expect."""
    if size < 10:
        raise TotpError("a TOTP secret needs at least 10 bytes", code=E_TOTP_SECRET)
    return base64.b32encode(secrets.token_bytes(size)).decode("ascii").rstrip("=")


def normalize_secret(secret: str) -> str:
    """Accept spaces, hyphens and lower case; return padded upper-case base32."""
    cleaned = "".join(secret.split()).replace("-", "").upper()
    if not cleaned:
        raise TotpError("empty TOTP secret", code=E_TOTP_SECRET)
    padded = cleaned + "=" * (-len(cleaned) % 8)
    try:
        base64.b32decode(padded, casefold=True)
    except Exception as exc:  # noqa: BLE001 - binascii raises its own types
        raise TotpError("TOTP secret is not valid base32", code=E_TOTP_SECRET) from exc
    return padded


def code_at(
    secret: str,
    *,
    at: datetime | None = None,
    period: int = DEFAULT_PERIOD,
    digits: int = DEFAULT_DIGITS,
) -> str:
    """RFC 6238 / RFC 4226 code for the given instant (UTC)."""
    if period < 1:
        raise TotpError("period must be positive", code=E_TOTP_INVALID)
    if not 6 <= digits <= 8:
        raise TotpError("digits must be 6, 7 or 8", code=E_TOTP_INVALID)

    key = base64.b32decode(normalize_secret(secret), casefold=True)
    moment = at or datetime.now(tz=timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    counter = int(moment.timestamp()) // period

    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10**digits)).zfill(digits)


def verify(
    secret: str,
    code: str,
    *,
    at: datetime | None = None,
    period: int = DEFAULT_PERIOD,
    digits: int = DEFAULT_DIGITS,
    window: int = 1,
) -> bool:
    """Check one code, allowing ``window`` steps either side for clock drift."""
    candidate = code.strip().replace(" ", "")
    if not candidate.isdigit() or len(candidate) != digits:
        return False
    moment = at or datetime.now(tz=timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    for offset in range(-window, window + 1):
        shifted = datetime.fromtimestamp(moment.timestamp() + offset * period, tz=timezone.utc)
        if hmac.compare_digest(
            code_at(secret, at=shifted, period=period, digits=digits), candidate
        ):
            return True
    return False


def otpauth_uri(
    secret: str,
    account: str,
    *,
    issuer: str = DEFAULT_ISSUER,
    period: int = DEFAULT_PERIOD,
    digits: int = DEFAULT_DIGITS,
) -> str:
    """The standard enrolment URI. The label is percent-encoded, once."""
    label = quote(f"{issuer}:{account}", safe="")
    query = urlencode(
        {
            "secret": normalize_secret(secret).rstrip("="),
            "issuer": issuer,
            "algorithm": "SHA1",
            "digits": digits,
            "period": period,
        }
    )
    return f"otpauth://totp/{label}?{query}"


def recovery_codes(count: int = 8, *, length: int = 10) -> tuple[str, ...]:
    """Single-use recovery codes, generated locally."""
    if count < 1 or length < 8:
        raise TotpError("invalid recovery-code count or length", code=E_TOTP_INVALID)
    alphabet = "abcdefghijkmnopqrstuvwxyz23456789"
    return tuple("".join(secrets.choice(alphabet) for _ in range(length)) for _ in range(count))


def totp_ref(account_id: str) -> str:
    return f"consent-signup/accounts/{account_id}/totp"


def qr_svg(uri: str) -> str:
    """Render the enrolment URI as an SVG string. Nothing is written to disk.

    Segno is the optional ``[totp]`` extra. Without it the caller gets a typed error rather than a
    plaintext fallback.
    """
    try:
        module: Any = importlib.import_module("segno")
    except Exception as exc:  # noqa: BLE001
        raise TotpQrUnavailable(
            "QR rendering needs segno; install consent-signup[totp]", code=E_TOTP_NO_QR
        ) from exc
    try:
        qr = module.make(uri, error="m")
        buffer: io.BytesIO = io.BytesIO()
        qr.save(buffer, kind="svg", scale=4, border=2)
        return buffer.getvalue().decode("utf-8")
    except Exception as exc:  # noqa: BLE001 - segno raises its own types
        raise TotpError(f"could not render the enrolment QR: {exc}", code=E_TOTP_INVALID) from exc


def export_qr(uri: str, destination: str | Path) -> Path:
    """Write the QR only when the operator explicitly asks for a file."""
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(qr_svg(uri), encoding="utf-8", newline="\n")
    return target


def recovery_ref(account_id: str) -> str:
    return f"consent-signup/accounts/{account_id}/recovery"


@dataclass(frozen=True)
class Enrolment:
    """The result of one enrolment attempt. ``secret`` hides itself in ``repr``."""

    account_id: str
    status: Literal["off", "pending", "enabled", "skipped"]
    secret: str = field(default="", repr=False)
    uri: str = ""
    recovery: tuple[str, ...] = ()
    attempts: int = 0
    totp_ref: str = ""

    def to_record(self) -> dict[str, str]:
        """Only what may be written to the account record."""
        return {"twofa": self.status, "totp_ref": self.totp_ref}


class TotpStore:
    """Storage contract. The keyring implementation is the only production one."""

    def set_secret(self, account_id: str, secret: str) -> str:  # pragma: no cover - protocol
        raise NotImplementedError

    def get_secret(self, account_id: str) -> str:  # pragma: no cover - protocol
        raise NotImplementedError

    def set_recovery(self, account_id: str, codes: tuple[str, ...]) -> str:  # pragma: no cover
        raise NotImplementedError

    def get_recovery(self, account_id: str) -> tuple[str, ...]:  # pragma: no cover
        raise NotImplementedError


class KeyringTotpStore(TotpStore):
    """Store the secret and recovery codes in the OS keyring, never in a file."""

    def __init__(self, service: str = "consent-signup") -> None:
        self.service = service
        try:
            self._module: Any = importlib.import_module("keyring")
            backend = self._module.get_keyring()
        except Exception as exc:  # noqa: BLE001 - any import failure means no keyring
            raise TotpUnavailable(
                "no keyring backend; install it with: pip install -e '.[secrets]' "
                "(see docs/VAULTS.md)",
                code=E_TOTP_NO_KEYRING,
            ) from exc
        if backend is None or type(backend).__name__.endswith("FailKeyring"):
            raise TotpUnavailable(
                "keyring found no usable backend; see docs/VAULTS.md",
                code=E_TOTP_NO_KEYRING,
            )

    def set_secret(self, account_id: str, secret: str) -> str:
        try:
            self._module.set_password(totp_ref(account_id), account_id, secret)
        except Exception as exc:  # noqa: BLE001
            raise TotpUnavailable(
                f"keyring refused the TOTP secret for {account_id}", code=E_TOTP_NO_KEYRING
            ) from exc
        return totp_ref(account_id)

    def get_secret(self, account_id: str) -> str:
        try:
            value = self._module.get_password(totp_ref(account_id), account_id)
        except Exception as exc:  # noqa: BLE001
            raise TotpUnavailable(
                f"keyring could not read the TOTP secret for {account_id}",
                code=E_TOTP_NO_KEYRING,
            ) from exc
        if value is None:
            raise TotpUnavailable(f"no TOTP secret stored for {account_id}", code=E_TOTP_NO_KEYRING)
        return str(value)

    def set_recovery(self, account_id: str, codes: tuple[str, ...]) -> str:
        try:
            self._module.set_password(recovery_ref(account_id), account_id, "\n".join(codes))
        except Exception as exc:  # noqa: BLE001
            raise TotpUnavailable(
                f"keyring refused the recovery codes for {account_id}", code=E_TOTP_NO_KEYRING
            ) from exc
        return recovery_ref(account_id)

    def get_recovery(self, account_id: str) -> tuple[str, ...]:
        try:
            value = self._module.get_password(recovery_ref(account_id), account_id)
        except Exception as exc:  # noqa: BLE001
            raise TotpUnavailable(
                f"keyring could not read the recovery codes for {account_id}",
                code=E_TOTP_NO_KEYRING,
            ) from exc
        return tuple(line for line in str(value or "").splitlines() if line)


class Enroller:
    """Walk one account through ``off`` / ``ask`` / ``on`` without touching the network."""

    def __init__(
        self,
        account_id: str,
        *,
        config: TwoFactorConfig | None = None,
        store: TotpStore | None = None,
        clock: Callable[[], datetime] | None = None,
        forced: bool = False,
    ) -> None:
        self.account_id = account_id
        self.config = config or TwoFactorConfig()
        self.store = store
        self.clock = clock or (lambda: datetime.now(tz=timezone.utc))
        self.attempts = 0
        self._secret = ""
        self._uri = ""
        self._status: Literal["off", "pending", "enabled", "skipped"] = "off"
        self.forced = forced

    @property
    def mode(self) -> TwoFactorMode:
        if self.forced and self.config.mode == "off":
            return "ask"
        return self.config.mode

    def begin(self) -> Enrolment | None:
        """Generate the secret and URI. ``off`` returns ``None`` and does nothing."""
        if self.mode == "off":
            self._status = "off"
            return None

        self._secret = generate_secret()
        self._uri = otpauth_uri(self._secret, self.account_id)
        self._status = "pending"
        return Enrolment(
            account_id=self.account_id,
            status="pending",
            secret=self._secret,
            uri=self._uri,
        )

    def skip(self) -> Enrolment:
        """Skipping is a success; the account stays valid."""
        self._status = "skipped"
        self._secret = ""
        self._uri = ""
        return Enrolment(account_id=self.account_id, status="skipped")

    def submit(self, code: str) -> Enrolment:
        """Verify one code. Three wrong codes pause instead of looping."""
        if self._status != "pending":
            raise TotpError("enrolment has not started", code=E_TOTP_INVALID)

        if not verify(self._secret, code, at=self.clock()):
            self.attempts += 1
            if self.attempts >= MAX_ATTEMPTS:
                self._status = "skipped"
                raise TotpPaused(
                    f"{MAX_ATTEMPTS} wrong TOTP codes for {self.account_id}; "
                    "the step paused, no retry loop"
                )
            raise TotpWrongCode(
                f"wrong TOTP code for {self.account_id} ({self.attempts}/{MAX_ATTEMPTS})"
            )

        if self.store is None:
            raise TotpUnavailable(
                "a TOTP store is required to save the secret", code=E_TOTP_NO_KEYRING
            )

        reference = self.store.set_secret(self.account_id, self._secret)
        codes = recovery_codes()
        self.store.set_recovery(self.account_id, codes)
        self._status = "enabled"
        return Enrolment(
            account_id=self.account_id,
            status="enabled",
            recovery=codes,
            attempts=self.attempts,
            totp_ref=reference,
        )

    def record(self) -> dict[str, str]:
        """The only part that belongs in the account record."""
        return {
            "twofa": self._status,
            "totp_ref": totp_ref(self.account_id) if self._status == "enabled" else "",
        }
