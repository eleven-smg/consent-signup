"""Tests for the offline browser layer (#6, #14): states, selectors and rehearsal."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from consent_signup.browser.cli import main as browser_main
from consent_signup.browser.errors import (
    E_BROWSER_SELECTOR,
    BrowserError,
)
from consent_signup.browser.pages import (
    PageSignal,
    PageState,
    classify,
    render_verdict,
)
from consent_signup.browser.rehearse import (
    STEP_ACTIONS,
    Observation,
    RehearsalScript,
    render_report,
    run_rehearsal,
)
from consent_signup.browser.selectors import (
    SELECTORS,
    Selector,
    ready_count,
    require_ready,
    selectors_for,
    unverified,
)
from consent_signup.state import STEPS


def clean_script() -> RehearsalScript:
    observations = (
        Observation(
            "email",
            PageSignal(url="https://example.test/", text="Happening now. Sign in."),
        ),
        Observation(
            "captcha",
            PageSignal(url="https://example.test/", text="Sign in. Create account."),
        ),
        Observation(
            "verify",
            PageSignal(text="We sent a security code to your email. Enter the code."),
        ),
        Observation(
            "birthday",
            PageSignal(text="When's your birthday? Month, Day and Year."),
        ),
        Observation(
            "signup",
            PageSignal(text="Set up your account. Name. Username. Password."),
        ),
        Observation(
            "profile",
            PageSignal(text="Set a profile picture. Skip for now."),
        ),
        Observation(
            "notifications",
            PageSignal(text="Never miss a moment. Enable Notifications. Not Now."),
        ),
        Observation("review", PageSignal(url="https://example.test/home")),
    )
    return RehearsalScript(observations=observations)


# ------------------------------------------------------------------ page states


@pytest.mark.parametrize(
    ("signal", "expected"),
    [
        (PageSignal(text="Verify you are human"), PageState.CHALLENGE),
        (PageSignal(text="We need to confirm it is you"), PageState.CHECKPOINT),
        (PageSignal(text="Too many requests. Try again later."), PageState.RATE_LIMITED),
        (PageSignal(text="Enter the code we sent you"), PageState.VERIFY_CODE),
        (
            PageSignal(text="We sent a security code to your email"),
            PageState.VERIFY_CODE,
        ),
        (PageSignal(text="When's your birthday?"), PageState.BIRTHDAY_FORM),
        (PageSignal(text="Create your account"), PageState.SIGNUP_FORM),
        (PageSignal(text="Set up your account. Name. Username. Password."), PageState.SIGNUP_FORM),
        (PageSignal(text="Privacy preferences"), PageState.SIGNUP_FORM),
        (
            PageSignal(text="Never miss a moment. Enable Notifications. Not Now."),
            PageState.NOTIFICATIONS_PROMPT,
        ),
        (PageSignal(text="Your account is suspended"), PageState.SUSPENDED),
        (
            PageSignal(
                text=(
                    "Sorry, something is not right. Please try using a different method to sign up."
                )
            ),
            PageState.ADDRESS_REFUSED,
        ),
        (
            PageSignal(
                url="https://x.com/i/jf/onboarding/web?mode=signup",
                text=(
                    "See what's happening\nSelect an option below:\nContinue with phone\n"
                    "Continue with Google\nEmail or username\nContinue"
                ),
            ),
            PageState.SIGNUP_FORM,
        ),
        (PageSignal(text="Edit profile"), PageState.PROFILE_FORM),
        (PageSignal(text="Sign in to your account"), PageState.LOGIN_FORM),
        (PageSignal(url="https://example.test/explore"), PageState.LOGGED_IN),
        (PageSignal(text="Happening now. Join today."), PageState.LOGGED_OUT),
        (PageSignal(text="nothing familiar here"), PageState.UNKNOWN),
    ],
)
def test_classify_names_the_state(signal: PageSignal, expected: PageState) -> None:
    assert classify(signal).state is expected


def test_a_challenge_over_a_logged_in_page_still_wins() -> None:
    verdict = classify(PageSignal(url="https://example.test/home", text="Verify you are human"))

    assert verdict.state is PageState.CHALLENGE
    assert verdict.needs_takeover is True
    assert verdict.marker == "verify you are human"


def test_an_unknown_page_is_not_a_guess() -> None:
    verdict = classify(PageSignal(url="https://example.test/settings"))

    assert verdict.state is PageState.UNKNOWN
    assert verdict.is_unknown is True
    assert verdict.marker == ""


def test_a_signal_needs_at_least_one_field() -> None:
    with pytest.raises(ValueError):
        PageSignal()
    with pytest.raises(ValueError):
        PageSignal.from_dict({"url": 3})


def test_verdict_renders_the_takeover_instruction() -> None:
    rendered = render_verdict(classify(PageSignal(text="Verify you are human")))

    assert "challenge" in rendered
    assert "take over" in rendered


def test_a_suspension_notice_beats_the_logged_in_home_rule() -> None:
    verdict = classify(
        PageSignal(url="https://example.test/home", text="Your account is suspended")
    )

    assert verdict.state is PageState.SUSPENDED
    assert verdict.stops is True
    assert verdict.needs_takeover is False


def test_verdict_renders_the_stop_instruction() -> None:
    rendered = render_verdict(classify(PageSignal(text="Your account is suspended")))

    assert "suspended" in rendered
    assert "stop:" in rendered
    assert "does not report success" in rendered


def test_a_face_liveness_page_is_a_human_challenge_not_a_signup_form() -> None:
    verdict = classify(
        PageSignal(
            url="https://x.com/i/jf/onboarding/web?mode=signup#/s/face_liveness/r-uguy4",
            title="(1) X - The Everything App / X",
            text=(
                "To view keyboard shortcuts, press question mark View keyboard shortcuts "
                "(1) X - The Everything App / X Confirm you're a human Before signing into X, "
                "we need to verify that you're a real person Your browser may prompt you to "
                "allow camera permissions. Your photo will never be stored or used to identify "
                "you. This check flashes different colors. Use caution if you are photosensitive. "
                "Confirm with Face"
            ),
        )
    )

    assert verdict.state is PageState.CHALLENGE
    assert verdict.needs_takeover is True
    assert verdict.stops is False
    rendered = render_verdict(verdict)
    assert "challenge" in rendered
    assert "take over" in rendered


def test_the_face_liveness_challenge_beats_signup_text_on_the_same_page() -> None:
    verdict = classify(
        PageSignal(
            url="https://x.com/i/jf/onboarding/web?mode=signup",
            text=(
                "See what's happening Select an option below: Continue with phone "
                "Continue with Google Continue with Apple or Email or username Continue "
                "Confirm you're a human Confirm with Face"
            ),
        )
    )

    assert verdict.state is PageState.CHALLENGE


def test_an_existing_account_prompt_is_the_sign_in_form() -> None:
    verdict = classify(
        PageSignal(
            url="https://x.com/i/jf/onboarding/web?mode=signup",
            title="X - The Everything App / X",
            text=(
                "Use password Confirm your account Enter the information associated with your "
                "account. Username Continue"
            ),
        )
    )

    assert verdict.state is PageState.LOGIN_FORM


def test_the_liveness_fixture_classifies_every_page() -> None:
    path = Path(__file__).resolve().parent / "fixtures" / "liveness-2026-12-18.json"
    payload = json.loads(path.read_text(encoding="utf-8"))

    for page in payload["pages"]:
        verdict = classify(PageSignal(url=page["url"], title=page["title"], text=page["text"]))
        assert verdict.state.value == page["expected"], page


def test_an_address_refusal_beats_the_signup_form_rule_and_stops() -> None:
    verdict = classify(
        PageSignal(
            url="https://x.com/i/jf/onboarding/web",
            text=(
                "See what's happening. Select an option below: Continue with phone. "
                "Sorry, something is not right. Please try using a different method to sign up."
            ),
        )
    )

    assert verdict.state is PageState.ADDRESS_REFUSED
    assert verdict.stops is True
    assert verdict.needs_takeover is False
    rendered = render_verdict(verdict)
    assert "address-refused" in rendered
    assert "stop:" in rendered


def test_the_refusal_fixture_from_the_live_runs_classifies_and_stops() -> None:
    path = Path(__file__).resolve().parent / "fixtures" / "refusal-2026-12-18.json"
    payload = json.loads(path.read_text(encoding="utf-8"))

    for page in payload["pages"]:
        verdict = classify(PageSignal(url=page["url"], title=page["title"], text=page["text"]))
        assert verdict.state.value == page["expected"], page
        assert verdict.stops is True


# ------------------------------------------------------------------- selectors


def test_every_step_has_a_selector_and_only_the_live_pass_is_verified() -> None:
    for step in STEPS:
        assert selectors_for(step)

    ready, total = ready_count()
    assert total == len(SELECTORS)
    # The #14 live pass recorded the two email-step selectors on X's real entry page.
    assert ready == 2
    assert {selector.name for selector in SELECTORS if selector.ready} == {
        "email_input",
        "email_continue",
    }
    assert len(unverified()) == total - 2


def test_the_live_email_step_is_ready_and_the_rest_is_not() -> None:
    require_ready("email")

    assert [selector.ready for selector in selectors_for("email")] == [True, True]
    assert all(not selector.ready for selector in selectors_for("signup"))


def test_a_live_driver_refuses_an_unverified_selector() -> None:
    with pytest.raises(BrowserError) as exc:
        require_ready("signup")

    assert exc.value.code == E_BROWSER_SELECTOR
    assert "signup" in str(exc.value)


def test_an_unknown_step_is_refused() -> None:
    with pytest.raises(BrowserError):
        selectors_for("launch")


def test_a_selector_cannot_claim_verification_without_a_value() -> None:
    with pytest.raises(ValueError):
        Selector("signup", "x", "css", "a field", verified=True)

    assert Selector(
        "signup", "x", "css", "a field", value="#x", verified=True, last_verified="2026-12-06"
    ).ready


def test_a_verified_selector_needs_the_date_it_was_seen() -> None:
    with pytest.raises(ValueError, match="date it was seen"):
        Selector("signup", "x", "css", "a field", value="#x", verified=True)

    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        Selector(
            "signup",
            "x",
            "css",
            "a field",
            value="#x",
            verified=True,
            last_verified="6 December 2026",
        )


def test_a_selector_validates_its_step_and_kind() -> None:
    with pytest.raises(ValueError):
        Selector("nope", "x", "css", "a field")
    with pytest.raises(ValueError):
        Selector("signup", "x", "xpath", "a field")


# ------------------------------------------------------------------ rehearsal


def test_a_clean_script_walks_every_step() -> None:
    report = run_rehearsal(clean_script())

    assert report.ok is True
    assert report.stopped_at is None
    assert report.final_state == PageState.LOGGED_IN.value
    assert [record.step for record in report.records] == list(STEPS)
    assert all(not record.takeover for record in report.records)


def test_a_challenge_pauses_then_resumes_at_the_same_step() -> None:
    script = RehearsalScript(
        observations=(
            Observation("email", PageSignal(text="Sign in. Create account.")),
            Observation("captcha", PageSignal(text="Verify you are human")),
            Observation("captcha", PageSignal(text="Sign in. Create account.")),
            Observation("verify", PageSignal(text="We sent a security code")),
            Observation("birthday", PageSignal(text="When's your birthday?")),
            Observation("signup", PageSignal(text="Set up your account")),
            Observation("profile", PageSignal(text="Set a profile picture")),
            Observation("notifications", PageSignal(text="Never miss a moment")),
            Observation("review", PageSignal(url="https://example.test/home")),
        )
    )

    report = run_rehearsal(script)

    assert report.ok is True
    assert report.paused is True
    assert [record.takeover for record in report.records] == [
        False,
        True,
        False,
        False,
        False,
        False,
        False,
        False,
        False,
    ]


def test_a_second_challenge_on_the_same_step_is_not_retried() -> None:
    script = RehearsalScript(
        observations=(
            Observation("email", PageSignal(text="Sign in.")),
            Observation("captcha", PageSignal(text="Verify you are human")),
            Observation("captcha", PageSignal(text="Verify you are human")),
            Observation("verify", PageSignal(text="We sent a security code")),
        )
    )

    report = run_rehearsal(script)

    assert report.ok is False
    assert report.stopped_at == "captcha"
    assert "refusing to retry" in report.stop_reason


def test_an_unknown_page_is_a_fail_safe_challenge_then_resumes() -> None:
    script = RehearsalScript(
        observations=(
            Observation("email", PageSignal(text="Sign in.")),
            Observation("captcha", PageSignal(text="a page we do not know")),
            Observation("captcha", PageSignal(text="Sign in. Create account.")),
            Observation("verify", PageSignal(text="We sent a security code")),
            Observation("birthday", PageSignal(text="When's your birthday?")),
            Observation("signup", PageSignal(text="Set up your account")),
            Observation("profile", PageSignal(text="Set a profile picture")),
            Observation("notifications", PageSignal(text="Never miss a moment")),
            Observation("review", PageSignal(url="https://example.test/home")),
        )
    )

    report = run_rehearsal(script)

    assert report.ok is True
    assert report.paused is True
    assert report.records[1].state == "challenge"
    assert "unrecognised" in report.records[1].reason


def test_a_suspended_account_stops_the_walk_and_is_not_ok() -> None:
    script = RehearsalScript(
        observations=(
            *clean_script().observations[:-1],
            Observation(
                "review",
                PageSignal(url="https://example.test/home", text="Your account is suspended"),
            ),
        )
    )

    report = run_rehearsal(script)

    assert report.ok is False
    assert report.paused is False
    assert report.final_state == "suspended"
    assert report.stopped_at == "review"
    assert "suspended" in report.stop_reason
    assert "does not report success" in report.stop_reason
    rendered = render_report(report)
    assert "stopped at review" in rendered
    assert "suspended" in rendered


def test_a_script_that_ends_outside_the_app_is_not_ok() -> None:
    script = RehearsalScript(
        observations=(
            Observation("email", PageSignal(text="Sign in.")),
            Observation("captcha", PageSignal(text="Sign in.")),
            Observation("verify", PageSignal(text="We sent a security code")),
            Observation("birthday", PageSignal(text="When's your birthday?")),
            Observation("signup", PageSignal(text="Set up your account")),
            Observation("profile", PageSignal(text="Set a profile picture")),
            Observation("notifications", PageSignal(text="Never miss a moment")),
            Observation("review", PageSignal(text="Set a profile picture")),
        )
    )

    report = run_rehearsal(script)

    assert report.ok is False
    assert "not the signed-in page" in report.stop_reason


def test_a_missing_step_is_reported() -> None:
    script = RehearsalScript(
        observations=(
            Observation("email", PageSignal(text="Sign in.")),
            Observation("captcha", PageSignal(text="Sign in.")),
            Observation("birthday", PageSignal(text="When's your birthday?")),
            Observation("signup", PageSignal(text="Set up your account")),
            Observation("profile", PageSignal(text="Set a profile picture")),
            Observation("notifications", PageSignal(text="Never miss a moment")),
            Observation("review", PageSignal(url="https://example.test/home")),
        )
    )

    report = run_rehearsal(script)

    assert report.ok is False
    assert report.missing == ("verify",)


def test_a_script_cannot_move_backwards() -> None:
    with pytest.raises(ValueError):
        RehearsalScript(
            observations=(
                Observation("signup", PageSignal(text="Create your account")),
                Observation("email", PageSignal(text="Sign in.")),
            )
        )


def test_an_empty_or_unknown_script_is_refused() -> None:
    with pytest.raises(ValueError):
        RehearsalScript(observations=())
    with pytest.raises(ValueError):
        RehearsalScript.from_dict({"observations": [{"step": "launch"}]})
    with pytest.raises(ValueError):
        RehearsalScript.from_dict({"observations": []})


def test_script_round_trips_and_report_serialises() -> None:
    script = clean_script()

    restored = RehearsalScript.from_dict(json.loads(json.dumps(script.to_dict())))

    assert restored == script
    payload = run_rehearsal(restored).to_dict()
    assert payload["ok"] is True
    assert len(payload["records"]) == len(STEPS)


def test_the_report_says_how_many_selectors_are_verified() -> None:
    rendered = render_report(run_rehearsal(clean_script()))

    ready, total = ready_count()
    assert ready == 2
    assert f"{ready} of {total} verified" in rendered
    assert "rehearsal uses names only" in rendered


def test_the_recording_fixture_matches_the_step_order_and_states() -> None:
    path = Path(__file__).resolve().parent / "fixtures" / "recording-2026-12-17-pages.json"
    payload = json.loads(path.read_text(encoding="utf-8"))

    seen: list[str] = []
    for page in payload["pages"]:
        verdict = classify(PageSignal(url=page["url"], title=page["title"], text=page["text"]))
        assert verdict.state.value == page["expected"], page
        if verdict.state.value != "unknown":
            seen.append(page["step"])

    indexes = [STEPS.index(step) for step in seen]
    assert indexes == sorted(indexes), "the recording must not move backwards in the step map"
    assert set(seen) == set(STEPS) - {"email", "captcha"}


def test_every_step_has_an_action() -> None:
    assert set(STEP_ACTIONS) == set(STEPS)


# ------------------------------------------------------------------------ CLI


def test_cli_steps_lists_the_unverified_checklist(capsys: pytest.CaptureFixture[str]) -> None:
    assert browser_main(["steps"]) == 0
    out = capsys.readouterr().out
    assert "unverified" in out
    ready, total = ready_count()
    assert f"{ready} of {total} verified" in out
    email_row = next(line for line in out.splitlines() if line.startswith("email "))
    assert email_row.split()[:3] == ["email", "2", "2"]
    assert "signup" in out


def test_cli_steps_json(capsys: pytest.CaptureFixture[str]) -> None:
    assert browser_main(["steps", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    ready, total = ready_count()
    assert payload["ready"] == ready == 2
    assert payload["total"] == total == len(SELECTORS)
    ready_names = [item["name"] for item in payload["steps"][0]["selectors"]]
    assert ready_names == ["email_input", "email_continue"]
    assert [item["step"] for item in payload["steps"]] == list(STEPS)


def test_cli_steps_refuses_when_a_selector_is_unverified(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert browser_main(["steps", "--require-ready"]) == 3
    captured = capsys.readouterr()
    ready, total = ready_count()
    assert f"{ready} of {total} verified" in captured.out
    assert captured.err.startswith("E-BROWSER-SELECTOR:")
    assert "captcha" in captured.err
    assert "record them on a live page" in captured.err


def test_cli_classify_reads_a_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "signal.json"
    path.write_text(json.dumps({"text": "Verify you are human"}), encoding="utf-8")

    assert browser_main(["classify", str(path)]) == 3
    assert "challenge" in capsys.readouterr().out

    path.write_text(json.dumps({"url": "https://example.test/home"}), encoding="utf-8")
    assert browser_main(["classify", str(path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "logged-in"
    assert payload["takeover"] is False
    assert payload["stops"] is False

    path.write_text(
        json.dumps({"url": "https://example.test/home", "text": "Your account is suspended"}),
        encoding="utf-8",
    )
    assert browser_main(["classify", str(path), "--json"]) == 3
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "suspended"
    assert payload["stops"] is True

    path.write_text(
        json.dumps({"text": "Sorry, something is not right. Please try using a different method."}),
        encoding="utf-8",
    )
    assert browser_main(["classify", str(path), "--json"]) == 3
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "address-refused"
    assert payload["stops"] is True


def test_cli_classify_refuses_bad_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "signal.json"
    path.write_text("{oops", encoding="utf-8")

    assert browser_main(["classify", str(path)]) == 2
    assert "not valid JSON" in capsys.readouterr().err


def test_cli_rehearse_ok_and_blocked(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = tmp_path / "good.json"
    good.write_text(json.dumps(clean_script().to_dict()), encoding="utf-8")

    assert browser_main(["rehearse", str(good)]) == 0
    assert "walk complete" in capsys.readouterr().out

    blocked = tmp_path / "blocked.json"
    blocked.write_text(
        json.dumps(
            {
                "observations": [
                    {"step": "email", "text": "Sign in."},
                    {"step": "captcha", "text": "Verify you are human"},
                    {"step": "captcha", "text": "Verify you are human"},
                ]
            }
        ),
        encoding="utf-8",
    )
    assert browser_main(["rehearse", str(blocked)]) == 3
    assert "refusing to retry" in capsys.readouterr().out


def test_cli_drive_needs_an_address_to_submit(capsys: pytest.CaptureFixture[str]) -> None:
    assert browser_main(["drive", "--submit"]) == 2
    assert "--submit needs --fill" in capsys.readouterr().err


def test_cli_drive_accepts_the_json_flag(capsys: pytest.CaptureFixture[str]) -> None:
    # --json is documented for drive; the parser must accept it before any window opens.
    assert browser_main(["drive", "--submit", "--json"]) == 2
    assert "--submit needs --fill" in capsys.readouterr().err


def test_cli_drive_refuses_a_run_directory_that_already_holds_a_profile(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    profile = tmp_path / "run1" / "profile"
    profile.mkdir(parents=True)
    (profile / "Preferences").write_text("{}", encoding="utf-8")

    assert browser_main(["drive", "--run-id", "run1", "--root", str(tmp_path)]) == 3
    assert "E-SESSION-EXISTS" in capsys.readouterr().err


def test_cli_drive_rejects_a_run_id_that_is_not_a_directory_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert browser_main(["drive", "--run-id", "..", "--root", str(tmp_path)]) == 2
    assert "not a directory name" in capsys.readouterr().err


def test_cli_drive_refuses_a_dead_route_before_opening_a_window(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "dead.json"
    config.write_text(
        json.dumps(
            {
                "egress": {
                    "mode": "proxy",
                    "proxy": {"scheme": "http", "host": "127.0.0.1", "port": 1},
                }
            }
        ),
        encoding="utf-8",
    )
    root = tmp_path / "runs"

    code = browser_main(
        ["drive", "--run-id", "r1", "--root", str(root), "--egress-config", str(config)]
    )

    assert code == 3
    assert "E-EGRESS-DOWN" in capsys.readouterr().err
    assert not (root / "r1").exists(), "the refusal must come before the run directory"


def test_cli_drive_reports_an_unreadable_egress_config_as_usage(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = browser_main(
        ["drive", "--root", str(tmp_path), "--egress-config", str(tmp_path / "missing.json")]
    )

    assert code == 2
    assert "cannot read" in capsys.readouterr().err
