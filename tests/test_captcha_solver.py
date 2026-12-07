"""Persistent CAPTCHA switch, pinning, budgets and redacted accounting (#33)."""

from __future__ import annotations

import json
import os
import socket
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from consent_signup.browser.cli import main as browser_main
from consent_signup.browser.solver import (
    CaptchaRunPolicy,
    require_auto_ready,
    verify_extension,
)
from consent_signup.captcha_policy import (
    CAPTCHA_SETTINGS_SCHEMA,
    E_CAPTCHA_BUDGET,
    E_CAPTCHA_BUSY,
    E_CAPTCHA_FAILED,
    E_CAPTCHA_HEADLESS,
    E_CAPTCHA_KEY,
    E_CAPTCHA_MODE,
    E_CAPTCHA_PIN,
    E_CAPTCHA_SETTINGS,
    CaptchaError,
    CaptchaMode,
    CaptchaSettings,
    SolveAttempt,
    SolveOutcome,
    attempts_cost,
    challenge_reference,
)
from consent_signup.cli import EXIT_OK, EXIT_REFUSED, report
from consent_signup.events import EventLog
from consent_signup.state import Run, RunState

ROOT = Path(__file__).resolve().parents[1]
EXTENSION = ROOT / "extension" / "captcha"
REF = challenge_reference("turnstile frame 120x80 at 640,420")


class RefusingSecrets:
    """A reader that fails the test if a non-auto mode ever touches the vault."""

    def __init__(self) -> None:
        self.calls = 0

    def get_secret(self, ref: str) -> str:
        self.calls += 1
        raise KeyError(ref)


class StaticSecrets:
    def __init__(self, value: str) -> None:
        self.value = value
        self.seen: list[str] = []

    def get_secret(self, ref: str) -> str:
        self.seen.append(ref)
        return self.value


def copy_extension(destination: Path) -> Path:
    destination.mkdir(parents=True)
    for item in EXTENSION.iterdir():
        if item.is_file():
            (destination / item.name).write_bytes(item.read_bytes())
    return destination


def repin(directory: Path) -> None:
    """Rewrite PINNED.json so a deliberate manifest edit passes the checksum step."""
    import hashlib

    files = {
        item.name: hashlib.sha256(item.read_bytes()).hexdigest()
        for item in sorted(directory.iterdir())
        if item.is_file() and item.name != "PINNED.json"
    }
    (directory / "PINNED.json").write_text(
        json.dumps({"schema": 1, "version": "0.1.0", "files": files}, indent=2) + "\n",
        encoding="utf-8",
    )


def run_at_captcha() -> Run:
    run = Run()
    run.start()
    assert run.advance() == "captcha"
    return run


# --------------------------------------------------------------- saved switch


def test_the_default_is_manual_and_the_file_is_absent(tmp_path: Path) -> None:
    settings = CaptchaSettings.load_or_default(tmp_path / "captcha.json")

    assert settings.mode is CaptchaMode.MANUAL
    assert not (tmp_path / "captcha.json").exists()


def test_mode_round_trips_through_the_file(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "captcha.json"

    for mode in (CaptchaMode.OFF, CaptchaMode.MANUAL, CaptchaMode.AUTO):
        saved = CaptchaSettings().with_mode(mode).save(path)
        assert saved == path
        assert CaptchaSettings.load(path).mode is mode


def test_saving_leaves_no_temporary_file(tmp_path: Path) -> None:
    CaptchaSettings().with_mode("auto").save(tmp_path / "captcha.json")

    leftovers = [item.name for item in tmp_path.iterdir() if item.name.startswith(".captcha-")]
    assert leftovers == []


def test_the_setting_contains_no_secret_and_rejects_unknown_fields(tmp_path: Path) -> None:
    path = CaptchaSettings().with_mode("auto").save(tmp_path / "captcha.json")
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert payload == {
        "schema": CAPTCHA_SETTINGS_SCHEMA,
        "captcha": {
            "solve": "auto",
            "max_solves": 3,
            "max_consecutive_failures": 2,
        },
    }

    payload["captcha"]["token"] = "not allowed"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(CaptchaError) as exc:
        CaptchaSettings.load(path)
    assert exc.value.code == E_CAPTCHA_SETTINGS


def test_a_broken_file_names_the_settings_code(tmp_path: Path) -> None:
    path = tmp_path / "captcha.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(CaptchaError) as exc:
        CaptchaSettings.load(path)
    assert exc.value.code == E_CAPTCHA_SETTINGS


def test_budgets_must_be_positive_integers() -> None:
    with pytest.raises(ValueError):
        CaptchaSettings(max_solves=0)
    with pytest.raises(ValueError):
        CaptchaSettings(max_consecutive_failures=0)


def test_auto_stays_auto_until_it_is_changed(tmp_path: Path) -> None:
    path = tmp_path / "captcha.json"
    CaptchaSettings().with_mode("auto").save(path)

    assert CaptchaSettings.load_or_default(path).mode is CaptchaMode.AUTO
    CaptchaSettings.load_or_default(path).with_mode("manual").save(path)
    assert CaptchaSettings.load(path).mode is CaptchaMode.MANUAL


# --------------------------------------------------------- auto prerequisites


def test_off_and_manual_never_touch_the_vault_or_the_extension(tmp_path: Path) -> None:
    secrets = RefusingSecrets()

    for mode in (CaptchaMode.OFF, CaptchaMode.MANUAL):
        assert (
            require_auto_ready(
                CaptchaSettings().with_mode(mode),
                headless=False,
                secrets=secrets,
                extension_dir=tmp_path / "does-not-exist",
            )
            is None
        )

    assert secrets.calls == 0


def test_auto_without_a_vault_key_is_refused_and_the_mode_is_unchanged(
    tmp_path: Path,
) -> None:
    settings = CaptchaSettings().with_mode("auto")
    path = settings.save(tmp_path / "captcha.json")

    with pytest.raises(CaptchaError) as exc:
        require_auto_ready(settings, headless=False, secrets=RefusingSecrets())

    assert exc.value.code == E_CAPTCHA_KEY
    assert "consent-signup/captcha" in str(exc.value)
    assert CaptchaSettings.load(path).mode is CaptchaMode.AUTO


def test_a_blank_vault_value_counts_as_no_key() -> None:
    with pytest.raises(CaptchaError) as exc:
        require_auto_ready(
            CaptchaSettings().with_mode("auto"),
            headless=False,
            secrets=StaticSecrets("   "),
        )

    assert exc.value.code == E_CAPTCHA_KEY


def test_auto_refuses_a_headless_browser_before_reading_a_key() -> None:
    secrets = RefusingSecrets()

    with pytest.raises(CaptchaError) as exc:
        require_auto_ready(
            CaptchaSettings().with_mode("auto"),
            headless=True,
            secrets=secrets,
        )

    assert exc.value.code == E_CAPTCHA_HEADLESS
    assert secrets.calls == 0


def test_auto_with_a_key_and_a_verified_extension_is_ready(tmp_path: Path) -> None:
    directory = copy_extension(tmp_path / "captcha")
    secrets = StaticSecrets("provider-key")

    pinned = require_auto_ready(
        CaptchaSettings().with_mode("auto"),
        headless=False,
        secrets=secrets,
        extension_dir=directory,
    )

    assert pinned is not None
    assert pinned.version == "0.1.0"
    assert secrets.seen == ["consent-signup/captcha"]


# ------------------------------------------------------------- extension pin


def test_the_shipped_extension_verifies() -> None:
    pinned = verify_extension(EXTENSION)

    assert set(pinned.files) == {
        "README.md",
        "content-script.js",
        "manifest.json",
        "service-worker.js",
    }


def test_a_changed_file_is_refused(tmp_path: Path) -> None:
    directory = copy_extension(tmp_path / "captcha")
    (directory / "content-script.js").write_text("// changed", encoding="utf-8")

    with pytest.raises(CaptchaError) as exc:
        verify_extension(directory)
    assert exc.value.code == E_CAPTCHA_PIN
    assert "content-script.js" in str(exc.value)


def test_an_extra_file_is_refused(tmp_path: Path) -> None:
    directory = copy_extension(tmp_path / "captcha")
    (directory / "solver.js").write_text("// not pinned", encoding="utf-8")

    with pytest.raises(CaptchaError) as exc:
        verify_extension(directory)
    assert exc.value.code == E_CAPTCHA_PIN
    assert "solver.js" in str(exc.value)


def test_a_missing_file_is_refused(tmp_path: Path) -> None:
    directory = copy_extension(tmp_path / "captcha")
    (directory / "README.md").unlink()

    with pytest.raises(CaptchaError) as exc:
        verify_extension(directory)
    assert exc.value.code == E_CAPTCHA_PIN


def test_the_extension_may_not_request_permissions(tmp_path: Path) -> None:
    directory = copy_extension(tmp_path / "captcha")
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    manifest["permissions"] = ["cookies"]
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    repin(directory)

    with pytest.raises(CaptchaError) as exc:
        verify_extension(directory)
    assert exc.value.code == E_CAPTCHA_PIN
    assert "permission" in str(exc.value)


def test_the_manifest_must_be_mv3_at_the_pinned_version(tmp_path: Path) -> None:
    directory = copy_extension(tmp_path / "captcha")
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    manifest["manifest_version"] = 2
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    repin(directory)

    with pytest.raises(CaptchaError) as exc:
        verify_extension(directory)
    assert exc.value.code == E_CAPTCHA_PIN


def test_the_extension_has_no_solver_or_network_code() -> None:
    forbidden = ("http://", "https://", "fetch(", "XMLHttpRequest", "WebSocket", "chrome.storage")

    for name in ("content-script.js", "service-worker.js"):
        text = (EXTENSION / name).read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in text, f"{name} contains {token}"


def test_a_linked_file_is_refused_where_links_are_available(tmp_path: Path) -> None:
    directory = copy_extension(tmp_path / "captcha")
    target = tmp_path / "elsewhere.js"
    target.write_text("// linked", encoding="utf-8")
    candidate = directory / "content-script.js"
    candidate.unlink()
    try:
        os.symlink(target, candidate)
    except (OSError, NotImplementedError):
        pytest.skip("links are not permitted for this account")
    repin(directory)

    with pytest.raises(CaptchaError) as exc:
        verify_extension(directory)
    assert exc.value.code == E_CAPTCHA_PIN
    assert "link" in str(exc.value)


def test_off_and_manual_open_no_socket(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("a socket was opened in a mode that must stay offline")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)

    for mode in (CaptchaMode.OFF, CaptchaMode.MANUAL):
        settings = CaptchaSettings().with_mode(mode)
        assert require_auto_ready(settings, headless=False, secrets=None) is None

        run = run_at_captcha()
        policy = CaptchaRunPolicy(run, settings)
        policy.begin_step("captcha")
        with pytest.raises(CaptchaError) as exc:
            policy.start_attempt(REF)
        assert exc.value.code == E_CAPTCHA_MODE


# ------------------------------------------------------------------- policy


def auto_settings(**changes: object) -> CaptchaSettings:
    return replace(CaptchaSettings().with_mode("auto"), **changes)  # type: ignore[arg-type]


def test_the_mode_is_snapshotted_at_a_step_boundary() -> None:
    run = Run()
    run.start()
    policy = CaptchaRunPolicy(run, CaptchaSettings().with_mode("manual"))

    assert policy.begin_step("email") is CaptchaMode.MANUAL
    assert run.captcha_mode == "manual"

    policy.update_settings(CaptchaSettings().with_mode("auto"))
    assert run.captcha_mode == "manual"
    assert policy.begin_step("captcha") is CaptchaMode.AUTO
    assert run.captcha_mode == "auto"


def test_a_change_during_a_call_is_refused() -> None:
    run = run_at_captcha()
    policy = CaptchaRunPolicy(run, auto_settings())
    policy.begin_step("captcha")
    policy.start_attempt(REF)

    with pytest.raises(CaptchaError) as exc:
        policy.begin_step("captcha")
    assert exc.value.code == E_CAPTCHA_BUSY


def test_manual_refuses_before_any_provider_call_and_pauses_the_run() -> None:
    run = run_at_captcha()
    policy = CaptchaRunPolicy(run, CaptchaSettings().with_mode("manual"))
    policy.begin_step("captcha")

    with pytest.raises(CaptchaError) as exc:
        policy.start_attempt(REF)

    assert exc.value.code == E_CAPTCHA_MODE
    assert run.state is RunState.PAUSED
    assert run.captcha_attempts == []


def test_auto_is_allowed_only_at_the_captcha_step() -> None:
    run = Run()
    run.start()
    policy = CaptchaRunPolicy(run, auto_settings())
    policy.begin_step("email")

    with pytest.raises(CaptchaError) as exc:
        policy.start_attempt(REF)
    assert exc.value.code == E_CAPTCHA_MODE


def test_a_headless_start_is_refused() -> None:
    run = run_at_captcha()
    policy = CaptchaRunPolicy(run, auto_settings())
    policy.begin_step("captcha")

    with pytest.raises(CaptchaError) as exc:
        policy.start_attempt(REF, headless=True)

    assert exc.value.code == E_CAPTCHA_HEADLESS
    assert run.state is RunState.PAUSED


def test_a_finished_attempt_is_recorded_once_without_a_token(tmp_path: Path) -> None:
    run = run_at_captcha()
    log = EventLog(tmp_path / "events.jsonl")
    policy = CaptchaRunPolicy(run, auto_settings(), event_log=log)
    policy.begin_step("captcha")

    number = policy.start_attempt(REF)
    attempt = policy.finish_attempt(
        REF,
        provider="test-provider",
        duration_ms=1234,
        outcome=SolveOutcome.SUCCEEDED,
        estimated_cost_usd="0.002",
    )

    assert number == 1
    assert attempt.attempt == 1
    assert run.captcha_attempts == [attempt]
    records = log.read()
    assert len(records) == 1
    assert records[0]["event"] == "captcha.attempt"
    assert records[0]["detail"]["outcome"] == "succeeded"
    assert records[0]["detail"]["estimated_cost_usd"] == "0.002"
    assert "token" not in json.dumps(records)


def test_finishing_an_attempt_that_was_not_started_is_refused() -> None:
    run = run_at_captcha()
    policy = CaptchaRunPolicy(run, auto_settings())
    policy.begin_step("captcha")

    with pytest.raises(CaptchaError) as exc:
        policy.finish_attempt(
            REF,
            provider="test-provider",
            duration_ms=10,
            outcome=SolveOutcome.FAILED,
        )
    assert exc.value.code == E_CAPTCHA_BUSY


def test_the_solve_budget_is_enforced_before_the_next_call() -> None:
    run = run_at_captcha()
    policy = CaptchaRunPolicy(run, auto_settings(max_solves=1))
    policy.begin_step("captcha")
    policy.start_attempt(REF)
    policy.finish_attempt(
        REF, provider="test-provider", duration_ms=5, outcome=SolveOutcome.SUCCEEDED
    )

    with pytest.raises(CaptchaError) as exc:
        policy.start_attempt(challenge_reference("another frame"))
    assert exc.value.code == E_CAPTCHA_BUDGET
    assert run.state is RunState.PAUSED


def test_two_consecutive_failures_stop_the_run() -> None:
    run = run_at_captcha()
    policy = CaptchaRunPolicy(run, auto_settings(max_consecutive_failures=2))
    policy.begin_step("captcha")

    first = challenge_reference("first frame")
    policy.start_attempt(first)
    policy.finish_attempt(
        first, provider="test-provider", duration_ms=5, outcome=SolveOutcome.FAILED
    )

    second = challenge_reference("second frame")
    policy.start_attempt(second)
    with pytest.raises(CaptchaError) as exc:
        policy.finish_attempt(
            second, provider="test-provider", duration_ms=5, outcome=SolveOutcome.FAILED
        )

    assert exc.value.code == E_CAPTCHA_FAILED
    assert len(run.captcha_attempts) == 2
    assert run.state is RunState.PAUSED


def test_the_same_challenge_is_never_retried() -> None:
    run = run_at_captcha()
    policy = CaptchaRunPolicy(run, auto_settings())
    policy.begin_step("captcha")
    policy.start_attempt(REF)
    policy.finish_attempt(REF, provider="test-provider", duration_ms=5, outcome=SolveOutcome.FAILED)

    with pytest.raises(CaptchaError) as exc:
        policy.start_attempt(REF)
    assert exc.value.code == E_CAPTCHA_FAILED


def test_attempt_records_reject_unknown_fields_and_bad_refs() -> None:
    good = {
        "provider": "test-provider",
        "step": "captcha",
        "challenge_ref": REF,
        "attempt": 1,
        "duration_ms": 10,
        "outcome": "succeeded",
        "estimated_cost_usd": "0",
    }
    assert SolveAttempt.from_dict(good).attempt == 1

    with pytest.raises(ValueError):
        SolveAttempt.from_dict({**good, "token": "never"})
    with pytest.raises(ValueError):
        SolveAttempt.from_dict({k: v for k, v in good.items() if k != "provider"})
    with pytest.raises(ValueError):
        SolveAttempt.from_dict({**good, "challenge_ref": "not-a-hash"})


def test_cost_is_summed_as_a_decimal() -> None:
    attempts = [
        SolveAttempt(
            provider="test-provider",
            step="captcha",
            challenge_ref=REF,
            attempt=1,
            duration_ms=1,
            outcome=SolveOutcome.SUCCEEDED,
            estimated_cost_usd="0.001",
        ),
        SolveAttempt(
            provider="test-provider",
            step="captcha",
            challenge_ref=challenge_reference("other"),
            attempt=2,
            duration_ms=1,
            outcome=SolveOutcome.FAILED,
            estimated_cost_usd="0.002",
        ),
    ]

    assert attempts_cost(attempts) == Decimal("0.003")


# ---------------------------------------------------------- checkpoint/report


def test_mode_and_attempts_survive_the_checkpoint(tmp_path: Path) -> None:
    run = run_at_captcha()
    run.captcha_mode = "auto"
    run.captcha_attempts = [
        SolveAttempt(
            provider="test-provider",
            step="captcha",
            challenge_ref=REF,
            attempt=1,
            duration_ms=250,
            outcome=SolveOutcome.SUCCEEDED,
            estimated_cost_usd="0.002",
        )
    ]
    path = run.save(tmp_path / "checkpoint.json")

    restored = Run.load(path, strict=True)

    assert restored.captcha_mode == "auto"
    assert restored.captcha_attempts == run.captcha_attempts


def test_an_old_checkpoint_without_the_new_fields_still_loads(tmp_path: Path) -> None:
    run = Run()
    run.start()
    data = run.to_checkpoint()
    del data["captcha_mode"]
    del data["captcha_attempts"]

    restored = Run.from_checkpoint(data, strict=True)

    assert restored.captcha_mode == "manual"
    assert restored.captcha_attempts == []


def test_an_attempt_with_a_token_field_is_refused_by_the_checkpoint(tmp_path: Path) -> None:
    run = run_at_captcha()
    data = run.to_checkpoint()
    data["captcha_attempts"] = [
        {
            "provider": "test-provider",
            "step": "captcha",
            "challenge_ref": REF,
            "attempt": 1,
            "duration_ms": 10,
            "outcome": "succeeded",
            "estimated_cost_usd": "0",
            "token": "leaked",
        }
    ]

    with pytest.raises(ValueError) as exc:
        Run.from_checkpoint(data, strict=True)
    assert "token" in str(exc.value)


def test_the_report_shows_mode_attempts_and_cost(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run = run_at_captcha()
    run.captcha_mode = "auto"
    run.captcha_attempts = [
        SolveAttempt(
            provider="test-provider",
            step="captcha",
            challenge_ref=REF,
            attempt=1,
            duration_ms=800,
            outcome=SolveOutcome.SUCCEEDED,
            estimated_cost_usd="0.0025",
        )
    ]
    path = run.save(tmp_path / "checkpoint.json")

    assert report(path) == EXIT_OK
    out = capsys.readouterr().out
    assert "solve mode auto" in out
    assert "1 solved" in out
    assert "0.0025" in out

    assert report(path, as_json=True) == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["captcha_policy"]["mode"] == "auto"
    assert payload["captcha_policy"]["estimated_cost_usd"] == "0.0025"
    assert payload["captcha_policy"]["attempts"][0]["provider"] == "test-provider"


def test_a_manual_run_without_attempts_keeps_the_report_quiet(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = Run().save(tmp_path / "checkpoint.json")

    assert report(path, as_json=True) == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert "captcha_policy" not in payload


# ---------------------------------------------------------------------- CLI


def test_the_cli_shows_manual_by_default(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "captcha.json"

    assert browser_main(["captcha-mode", "--settings", str(path)]) == EXIT_OK
    out = capsys.readouterr().out
    assert "captcha.solve  manual" in out
    assert "provider       not wired" in out
    assert not path.exists()


def test_the_cli_saves_a_new_mode(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "captcha.json"

    assert browser_main(["captcha-mode", "--settings", str(path), "--set", "off"]) == EXIT_OK
    assert "captcha.solve  off" in capsys.readouterr().out
    assert CaptchaSettings.load(path).mode is CaptchaMode.OFF


def test_checking_manual_needs_no_key_or_extension(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "captcha.json"

    assert (
        browser_main(
            [
                "captcha-mode",
                "--settings",
                str(path),
                "--check",
                "--extension",
                str(tmp_path / "absent"),
            ]
        )
        == EXIT_OK
    )
    assert "network call needed" in capsys.readouterr().out


def test_checking_auto_without_a_key_refuses_and_keeps_the_setting(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from consent_signup import passwords

    class NoKey:
        def get_secret(self, ref: str) -> str:
            raise KeyError(ref)

    monkeypatch.setattr(passwords, "KeyringStore", NoKey)
    path = tmp_path / "captcha.json"
    directory = copy_extension(tmp_path / "captcha")

    exit_code = browser_main(
        [
            "captcha-mode",
            "--settings",
            str(path),
            "--set",
            "auto",
            "--check",
            "--extension",
            str(directory),
        ]
    )

    assert exit_code == EXIT_REFUSED
    assert E_CAPTCHA_KEY in capsys.readouterr().err
    assert CaptchaSettings.load(path).mode is CaptchaMode.AUTO


def test_checking_auto_with_a_key_and_pinned_extension_is_ready(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from consent_signup import passwords

    class OneKey:
        def get_secret(self, ref: str) -> str:
            assert ref == "consent-signup/captcha"
            return "provider-key"

    monkeypatch.setattr(passwords, "KeyringStore", OneKey)
    path = tmp_path / "captcha.json"
    directory = copy_extension(tmp_path / "captcha")

    exit_code = browser_main(
        [
            "captcha-mode",
            "--settings",
            str(path),
            "--set",
            "auto",
            "--check",
            "--extension",
            str(directory),
        ]
    )

    assert exit_code == EXIT_OK
    out = capsys.readouterr().out
    assert "pinned 0.1.0" in out


def test_the_extension_command_verifies_without_loading(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert browser_main(["captcha-extension", str(EXTENSION)]) == EXIT_OK
    out = capsys.readouterr().out
    assert "verification only" in out
    assert "not loaded" in out


def test_the_extension_command_refuses_a_tampered_copy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = copy_extension(tmp_path / "captcha")
    (directory / "service-worker.js").write_text("// tampered", encoding="utf-8")

    assert browser_main(["captcha-extension", str(directory)]) == EXIT_REFUSED
    assert E_CAPTCHA_PIN in capsys.readouterr().err


# ------------------------------------------------------------------- drive gate


def test_drive_refuses_auto_without_a_key_before_launch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from consent_signup import passwords
    from consent_signup.browser.driver import PlaywrightDriver

    launched: list[int] = []

    def boom(*_args: object, **_kwargs: object) -> None:
        launched.append(1)
        raise AssertionError("launch must not be reached")

    class NoKey:
        def get_secret(self, ref: str) -> str:
            raise KeyError(ref)

    monkeypatch.setattr(PlaywrightDriver, "launch", staticmethod(boom))
    monkeypatch.setattr(passwords, "KeyringStore", NoKey)
    settings = CaptchaSettings().with_mode("auto").save(tmp_path / "captcha.json")

    code = browser_main(
        [
            "drive",
            "--captcha-settings",
            str(settings),
            "--captcha-extension",
            str(tmp_path / "absent"),
            "--root",
            str(tmp_path / "runs"),
            "--run-id",
            "auto-refused",
            "--fill",
            "preview@example.invalid",
        ]
    )

    assert code == EXIT_REFUSED
    assert E_CAPTCHA_KEY in capsys.readouterr().err
    assert launched == []


def test_drive_manual_does_not_read_the_vault_or_the_extension(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from consent_signup import passwords
    from consent_signup.browser.driver import PlaywrightDriver
    from consent_signup.browser.errors import BrowserError

    launched: list[int] = []

    def stop(*_args: object, **_kwargs: object) -> None:
        launched.append(1)
        raise BrowserError("stop after proving the gate let the run through")

    class NoVault:
        def __init__(self) -> None:
            raise AssertionError("manual must not construct the vault")

    monkeypatch.setattr(PlaywrightDriver, "launch", staticmethod(stop))
    monkeypatch.setattr(passwords, "KeyringStore", NoVault)

    code = browser_main(
        [
            "drive",
            "--captcha-settings",
            str(tmp_path / "missing.json"),
            "--captcha-extension",
            str(tmp_path / "absent"),
            "--root",
            str(tmp_path / "runs"),
            "--run-id",
            "manual-allowed",
            "--fill",
            "preview@example.invalid",
        ]
    )

    assert code == EXIT_REFUSED
    assert launched == [1]
    assert "E-CAPTCHA" not in capsys.readouterr().err
