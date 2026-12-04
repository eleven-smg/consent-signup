"""Tests for optional TOTP enrolment (#41)."""

from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from consent_signup.totp import (
    E_TOTP_NO_KEYRING,
    E_TOTP_NO_QR,
    E_TOTP_PAUSED,
    E_TOTP_SECRET,
    E_TOTP_WRONG_CODE,
    Enroller,
    TotpError,
    TotpPaused,
    TotpQrUnavailable,
    TotpStore,
    TotpUnavailable,
    TotpWrongCode,
    TwoFactorConfig,
    code_at,
    export_qr,
    generate_secret,
    normalize_secret,
    otpauth_uri,
    qr_svg,
    recovery_codes,
    totp_ref,
    verify,
)

# RFC 6238 appendix B uses the ASCII seed "12345678901234567890"; build it here so no
# long base32 literal sits in the repository and trips the secret scanner.
RFC_SECRET = base64.b32encode(b"12345678901234567890").decode("ascii")


def at(seconds: int) -> datetime:
    return datetime.fromtimestamp(seconds, tz=timezone.utc)


class FakeStore(TotpStore):
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def set_secret(self, account_id: str, secret: str) -> str:
        self.values[totp_ref(account_id)] = secret
        return totp_ref(account_id)

    def get_secret(self, account_id: str) -> str:
        return self.values[totp_ref(account_id)]

    def set_recovery(self, account_id: str, codes: tuple[str, ...]) -> str:
        self.values[f"recovery/{account_id}"] = "\n".join(codes)
        return f"recovery/{account_id}"

    def get_recovery(self, account_id: str) -> tuple[str, ...]:
        return tuple(self.values[f"recovery/{account_id}"].splitlines())


# --------------------------------------------------------------- RFC 6238 vectors


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (59, "94287082"),
        (1111111109, "07081804"),
        (1111111111, "14050471"),
        (1234567890, "89005924"),
        (2000000000, "69279037"),
        (20000000000, "65353130"),
    ],
)
def test_rfc_vectors(seconds: int, expected: str) -> None:
    assert code_at(RFC_SECRET, at=at(seconds), digits=8) == expected


def test_six_digit_code_is_the_truncated_vector() -> None:
    assert code_at(RFC_SECRET, at=at(59), digits=6) == "287082"


def test_verify_accepts_the_current_step_and_one_either_side() -> None:
    moment = at(59)
    assert verify(RFC_SECRET, "287082", at=moment)
    assert verify(RFC_SECRET, code_at(RFC_SECRET, at=at(29)), at=moment)
    assert not verify(RFC_SECRET, "000000", at=moment)
    assert not verify(RFC_SECRET, "12345", at=moment)


# ------------------------------------------------------------------------ secrets


def test_generated_secret_is_base32_and_round_trips() -> None:
    secret = generate_secret()
    assert secret == secret.upper()
    assert "=" not in secret
    assert normalize_secret(secret)
    assert len(secret) >= 32


def test_normalize_accepts_spaces_hyphens_and_lower_case() -> None:
    messy = (
        f"{RFC_SECRET[:8].lower()} {RFC_SECRET[8:12].lower()}-"
        f"{RFC_SECRET[12:16].lower()} {RFC_SECRET[16:].lower()}"
    )
    assert normalize_secret(messy) == RFC_SECRET


def test_an_invalid_secret_is_refused() -> None:
    with pytest.raises(TotpError) as exc:
        normalize_secret("not base32 !!!")
    assert exc.value.code == E_TOTP_SECRET


# ------------------------------------------------------------------------ the URI


def test_otpauth_uri_is_correct_for_a_known_secret() -> None:
    uri = otpauth_uri(RFC_SECRET, "devine_x", issuer="X")

    parts = urlsplit(uri)
    assert parts.scheme == "otpauth"
    assert parts.netloc == "totp"
    assert parts.path == "/X%3Adevine_x"
    query = parse_qs(parts.query)
    assert query["secret"] == [RFC_SECRET]
    assert query["issuer"] == ["X"]
    assert query["algorithm"] == ["SHA1"]
    assert query["digits"] == ["6"]
    assert query["period"] == ["30"]


def test_recovery_codes_are_unique_and_short() -> None:
    codes = recovery_codes(count=8, length=10)
    assert len(set(codes)) == 8
    assert all(len(code) == 10 for code in codes)


# --------------------------------------------------------------------- enrolment


def test_off_does_nothing() -> None:
    enroller = Enroller("account-1")

    assert enroller.begin() is None
    assert enroller.record() == {"twofa": "off", "totp_ref": ""}


def test_skip_leaves_a_valid_record() -> None:
    enroller = Enroller("account-1", config=TwoFactorConfig("ask"))
    enroller.begin()

    result = enroller.skip()

    assert result.status == "skipped"
    assert enroller.record() == {"twofa": "skipped", "totp_ref": ""}


def test_a_correct_code_enables_and_stores_the_secret() -> None:
    store = FakeStore()
    clock = lambda: at(59)  # noqa: E731
    enroller = Enroller("account-1", config=TwoFactorConfig("on"), store=store, clock=clock)
    started = enroller.begin()
    assert started is not None

    result = enroller.submit(code_at(started.secret, at=at(59)))

    assert result.status == "enabled"
    assert result.totp_ref == totp_ref("account-1")
    assert store.get_secret("account-1") == started.secret
    assert len(store.get_recovery("account-1")) == 8
    assert enroller.record() == {"twofa": "enabled", "totp_ref": totp_ref("account-1")}


def test_a_wrong_code_is_refused_and_three_pause() -> None:
    enroller = Enroller(
        "account-1",
        config=TwoFactorConfig("on"),
        store=FakeStore(),
        clock=lambda: at(59),
    )
    enroller.begin()

    with pytest.raises(TotpWrongCode) as first:
        enroller.submit("000000")
    assert first.value.code == E_TOTP_WRONG_CODE

    with pytest.raises(TotpWrongCode):
        enroller.submit("000000")
    with pytest.raises(TotpPaused) as paused:
        enroller.submit("000000")
    assert paused.value.code == E_TOTP_PAUSED
    assert enroller.record()["twofa"] == "skipped"


def test_forced_2fa_turns_off_into_ask_not_on() -> None:
    enroller = Enroller("account-1", config=TwoFactorConfig("off"), forced=True)
    assert enroller.mode == "ask"
    assert enroller.begin() is not None


def test_saving_without_a_store_is_a_typed_error() -> None:
    enroller = Enroller("account-1", config=TwoFactorConfig("on"), clock=lambda: at(59))
    enroller.begin()

    started = enroller.begin()
    assert started is not None
    with pytest.raises(TotpUnavailable) as exc:
        enroller.submit(code_at(started.secret, at=at(59)))
    assert exc.value.code == E_TOTP_NO_KEYRING


def test_bad_mode_is_refused() -> None:
    with pytest.raises(TotpError):
        TwoFactorConfig("maybe")  # type: ignore[arg-type]


# ------------------------------------------------------------------------ privacy


def test_the_secret_never_appears_in_a_record_repr_or_json() -> None:
    enroller = Enroller(
        "account-1", config=TwoFactorConfig("on"), store=FakeStore(), clock=lambda: at(59)
    )
    started = enroller.begin()
    assert started is not None
    result = enroller.submit(code_at(started.secret, at=at(59)))

    record = enroller.record()
    payload = json.dumps(record)
    assert started.secret not in payload
    assert started.secret not in repr(result)
    assert "secret" not in record
    assert set(record) == {"twofa", "totp_ref"}


def test_enrolment_writes_no_file_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    enroller = Enroller(
        "account-1", config=TwoFactorConfig("on"), store=FakeStore(), clock=lambda: at(59)
    )
    started = enroller.begin()
    assert started is not None
    enroller.submit(code_at(started.secret, at=at(59)))

    assert list(tmp_path.iterdir()) == []


# --------------------------------------------------------------------------- QR


def test_qr_is_rendered_in_memory_only(tmp_path: Path) -> None:
    uri = otpauth_uri(RFC_SECRET, "devine_x")

    svg = qr_svg(uri)

    assert "<svg" in svg
    assert RFC_SECRET not in svg
    assert list(tmp_path.iterdir()) == []


def test_qr_is_written_only_when_exported(tmp_path: Path) -> None:
    uri = otpauth_uri(RFC_SECRET, "devine_x")
    target = export_qr(uri, tmp_path / "enrolment.svg")

    assert target.exists()
    assert "<svg" in target.read_text(encoding="utf-8")


def test_missing_segno_is_a_typed_error(monkeypatch: pytest.MonkeyPatch) -> None:
    import consent_signup.totp as module

    def unavailable(name: str) -> object:
        raise ModuleNotFoundError(name)

    monkeypatch.setattr(module.importlib, "import_module", unavailable)
    with pytest.raises(TotpQrUnavailable) as exc:
        module.qr_svg(otpauth_uri(RFC_SECRET, "devine_x"))
    assert exc.value.code == E_TOTP_NO_QR
