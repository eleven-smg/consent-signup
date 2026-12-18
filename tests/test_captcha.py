"""CAPTCHA detection, blocked-step UI and restart-safe pause tests (#5)."""

from __future__ import annotations

import ast
import inspect
import json
from pathlib import Path

import pytest

from consent_signup.browser.captcha import (
    CAPTCHA_HELP_URL,
    CONTINUE_LABEL,
    FORBIDDEN_CAPTCHA_BEHAVIOURS,
    TIMEOUT_REASON,
    UNKNOWN_REASON,
    CaptchaDetection,
    CaptchaObservation,
    CaptchaPause,
    CaptchaSource,
    ContainerSignal,
    FrameSignal,
    continue_after_captcha,
    detect_captcha,
    pause_for_captcha,
    render_captcha_detection,
)
from consent_signup.browser.cli import main as browser_main
from consent_signup.browser.driver import PlaywrightDriver, run_email_step
from consent_signup.browser.pages import PageSignal
from consent_signup.cli import report
from consent_signup.state import Run, RunState, TransitionError
from consent_signup.stepmap import StepMap, captcha_path_for
from fakes import FakePage, PageDriver

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def clear_page() -> PageSignal:
    return PageSignal(text="Create your account. Phone, email, or username.")


def present(source: CaptchaSource = CaptchaSource.PAGE) -> CaptchaDetection:
    return CaptchaDetection(present=True, source=source, reason="a challenge blocks the step")


def run_at_captcha() -> Run:
    run = Run()
    run.start()
    assert run.advance() == "captcha"
    return run


def map_at_captcha(path: Path | None = None) -> StepMap:
    state = StepMap(checkpoint=path)
    state.apply("start")
    state.apply("done")
    assert state.run.step == "captcha"
    return state


# ------------------------------------------------------------------ detection


def test_a_frame_is_the_strongest_signal() -> None:
    observation = CaptchaObservation(
        page=clear_page(),
        frames=(FrameSignal(role="document", name="Human verification challenge"),),
        containers=(ContainerSignal(name="captcha"),),
        timed_out=True,
    )

    result = detect_captcha(observation)

    assert result.present is True
    assert result.source is CaptchaSource.FRAME
    assert result.confirmation_required is False


def test_an_invisible_frame_does_not_block_a_known_page() -> None:
    observation = CaptchaObservation(
        page=clear_page(),
        frames=(FrameSignal(name="captcha", visible=False),),
    )

    result = detect_captcha(observation)

    assert result.present is False
    assert result.source is CaptchaSource.NONE
    assert result.code == ""


def test_a_visible_container_is_the_second_signal() -> None:
    observation = CaptchaObservation(
        page=clear_page(),
        containers=(ContainerSignal(role="dialog", text="Confirm you are human"),),
        timed_out=True,
    )

    result = detect_captcha(observation)

    assert result.present is True
    assert result.source is CaptchaSource.CONTAINER


def test_an_invisible_container_does_not_block() -> None:
    observation = CaptchaObservation(
        page=clear_page(),
        containers=(ContainerSignal(name="captcha", visible=False),),
    )

    assert detect_captcha(observation).present is False


def test_a_page_level_indicator_is_the_third_signal() -> None:
    result = detect_captcha(
        CaptchaObservation(page=PageSignal(text="Verify you are human"), timed_out=True)
    )

    assert result.present is True
    assert result.source is CaptchaSource.PAGE
    assert result.reason == "a human challenge is on screen"


def test_a_face_liveness_page_counts_as_a_page_level_challenge() -> None:
    result = detect_captcha(
        CaptchaObservation(
            page=PageSignal(
                url="https://x.com/i/jf/onboarding/web?mode=signup#/s/face_liveness/r-uguy4",
                text="Confirm you're a human. Confirm with Face.",
            )
        )
    )

    assert result.present is True
    assert result.source is CaptchaSource.PAGE


def test_the_unknown_page_fixture_fails_safe_as_challenge_present() -> None:
    payload = json.loads((FIXTURES / "captcha-unknown.json").read_text(encoding="utf-8"))

    result = detect_captcha(CaptchaObservation.from_dict(payload))

    assert result.present is True
    assert result.source is CaptchaSource.PAGE
    assert result.reason == UNKNOWN_REASON
    assert result.code == "E-CHALLENGE-PRESENT"


def test_the_clear_fixture_does_not_pause() -> None:
    payload = json.loads((FIXTURES / "captcha-clear.json").read_text(encoding="utf-8"))

    result = detect_captcha(CaptchaObservation.from_dict(payload))

    assert result.present is False
    assert result.to_dict()["status"] == "clear"


def test_a_checkpoint_or_rate_limit_is_not_mislabeled_as_a_captcha() -> None:
    checkpoint = detect_captcha(
        CaptchaObservation(page=PageSignal(text="Verify your identity"), timed_out=True)
    )
    limited = detect_captcha(
        CaptchaObservation(page=PageSignal(text="Too many requests"), timed_out=True)
    )

    assert checkpoint.present is False
    assert checkpoint.other_block == "checkpoint"
    assert checkpoint.blocked is True
    assert checkpoint.to_dict()["status"] == "checkpoint"
    assert limited.other_block == "rate-limited"
    assert "checkpoint" in render_captcha_detection(checkpoint)
    assert "I've solved it" not in render_captcha_detection(checkpoint)


def test_a_timeout_requires_the_operator_to_confirm_by_eye() -> None:
    result = detect_captcha(CaptchaObservation(page=clear_page(), timed_out=True))

    assert result.present is True
    assert result.source is CaptchaSource.TIMEOUT
    assert result.reason == TIMEOUT_REASON
    assert result.confirmation_required is True
    assert "timeout" in render_captcha_detection(result)


def test_an_observation_round_trips_without_frame_urls() -> None:
    observation = CaptchaObservation(
        page=clear_page(),
        frames=(FrameSignal(role="dialog", name="challenge"),),
        containers=(ContainerSignal(name="human check", text="captcha"),),
        timed_out=True,
    )

    restored = CaptchaObservation.from_dict(observation.to_dict())

    assert restored == observation
    assert "src" not in restored.to_dict()["frames"][0]


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"text": "clear", "frames": {}},
        {"text": "clear", "containers": [[]]},
        {"text": "clear", "timed_out": "yes"},
        {"text": "clear", "frames": [{"visible": "yes"}]},
    ],
)
def test_bad_observations_are_refused(payload: object) -> None:
    with pytest.raises(ValueError):
        CaptchaObservation.from_dict(payload)


def test_inconsistent_decisions_are_refused() -> None:
    with pytest.raises(ValueError):
        CaptchaDetection(present=True, source=CaptchaSource.NONE, reason="bad")
    with pytest.raises(ValueError):
        CaptchaDetection(present=False, source=CaptchaSource.PAGE, reason="bad")


def test_the_blocked_step_render_has_an_explanation_link_and_persistent_control() -> None:
    rendered = render_captcha_detection(present())

    assert "step captcha is blocked" in rendered
    assert CAPTCHA_HELP_URL in rendered
    assert CONTINUE_LABEL in rendered
    assert "nothing is clicked" in rendered


# -------------------------------------------------------------- pause and UI


def test_detection_pauses_at_captcha_and_the_operator_control_advances() -> None:
    run = run_at_captcha()

    pause = pause_for_captcha(run, present(CaptchaSource.FRAME))

    assert run.state is RunState.PAUSED
    assert run.step == "captcha"
    assert pause.source is CaptchaSource.FRAME
    assert continue_after_captcha(run) == "verify"
    assert run.completed == ["email", "captcha"]


def test_a_pause_cannot_enter_or_advance_the_captcha_step_implicitly() -> None:
    run = Run()
    run.start()

    with pytest.raises(TransitionError):
        pause_for_captcha(run, present())
    with pytest.raises(TransitionError):
        continue_after_captcha(run)

    assert run.step == "email"
    assert run.state is RunState.RUNNING


def test_a_clear_page_cannot_create_a_pause() -> None:
    run = run_at_captcha()
    clear = detect_captcha(CaptchaObservation(page=clear_page()))

    with pytest.raises(ValueError):
        pause_for_captcha(run, clear)


def test_the_pause_reason_round_trips_and_rejects_drift(tmp_path: Path) -> None:
    path = tmp_path / "map.captcha.json"
    pause = CaptchaPause.from_detection(present(CaptchaSource.TIMEOUT))

    pause.save(path)
    restored = CaptchaPause.load(path)

    assert restored == pause
    assert restored.to_dict()["step"] == "captcha"
    assert restored.to_dict()["state"] == "paused"
    payload = restored.to_dict()
    payload["unexpected"] = True
    with pytest.raises(ValueError, match="unexpected"):
        CaptchaPause.from_dict(payload)


def test_the_step_map_reason_and_control_survive_a_restart(tmp_path: Path) -> None:
    path = tmp_path / "map.json"
    state = map_at_captcha(path)

    message, _ = state.apply("captcha timeout")

    assert "captcha paused" in message
    assert state.run.state is RunState.PAUSED
    assert captcha_path_for(path).exists()

    restored = StepMap.load_or_new(path)

    assert restored.run.state is RunState.PAUSED
    assert restored.run.step == "captcha"
    assert restored.captcha is not None
    assert restored.captcha.reason == TIMEOUT_REASON
    rendered = restored.render()
    assert TIMEOUT_REASON in rendered
    assert CONTINUE_LABEL in rendered
    assert CAPTCHA_HELP_URL in rendered


def test_resume_cannot_bypass_the_captcha_control(tmp_path: Path) -> None:
    path = tmp_path / "map.json"
    state = map_at_captcha(path)
    state.apply("captcha page")

    message, _ = state.apply("resume")

    assert "use `solved`" in message
    assert state.run.state is RunState.PAUSED


def test_enter_cannot_bypass_the_captcha_control(tmp_path: Path) -> None:
    path = tmp_path / "map.json"
    state = map_at_captcha(path)
    state.apply("captcha page")
    before = state.run.to_checkpoint()

    message, _ = state.apply("enter signup")

    assert "finish the CAPTCHA pause" in message
    assert state.run.to_checkpoint() == before
    assert captcha_path_for(path).exists()


def test_solved_clears_the_sidecar_and_moves_to_verify(tmp_path: Path) -> None:
    path = tmp_path / "map.json"
    state = map_at_captcha(path)
    state.apply("captcha container")

    message, _ = state.apply("solved")

    assert "next verify" in message
    assert state.run.step == "verify"
    assert state.run.state is RunState.RUNNING
    assert state.captcha is None
    assert not captcha_path_for(path).exists()
    restored = StepMap.load_or_new(path)
    assert restored.run.step == "verify"
    assert restored.captcha is None


def test_solved_without_a_detected_pause_changes_nothing() -> None:
    state = map_at_captcha()
    before = state.run.to_checkpoint()

    message, _ = state.apply("solved")

    assert "no detected CAPTCHA pause" in message
    assert state.run.to_checkpoint() == before


def test_a_sidecar_left_by_a_hard_stop_restores_the_pause(tmp_path: Path) -> None:
    path = tmp_path / "map.json"
    run = run_at_captcha()
    run.save(path)
    CaptchaPause.from_detection(present()).save(captcha_path_for(path))

    restored = StepMap.load_or_new(path)

    assert restored.run.state is RunState.PAUSED
    assert restored.captcha is not None
    assert restored.run.history[-1]["to"] == "paused"


def test_an_old_paused_checkpoint_without_a_sidecar_still_fails_safe(tmp_path: Path) -> None:
    path = tmp_path / "map.json"
    run = run_at_captcha()
    run.transition(RunState.PAUSED)
    run.save(path)

    restored = StepMap.load_or_new(path)

    assert restored.captcha is not None
    assert "look at the visible page" in restored.captcha.reason


def test_report_ignores_a_stale_sidecar_after_the_run_moves_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "map.json"
    state = map_at_captcha(path)
    state.apply("captcha frame")
    state.apply("solved")
    CaptchaPause.from_detection(present()).save(captcha_path_for(path))

    assert report(path, as_json=True) == 0
    payload = json.loads(capsys.readouterr().out)

    assert payload["step"] == "verify"
    assert "captcha" not in payload


def test_report_prints_and_serialises_the_pause_reason(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "map.json"
    state = map_at_captcha(path)
    state.apply("captcha frame")

    assert report(path) == 0
    output = capsys.readouterr().out
    assert "captcha    paused  frame" in output

    assert report(path, as_json=True) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["captcha"]["reason"] == "a visible challenge frame is on the page"
    assert payload["captcha"]["step"] == "captcha"


# --------------------------------------------------------------- integration


def test_the_fixture_driver_stops_before_typing_when_a_frame_is_present() -> None:
    page = FakePage(captcha_frames=[FrameSignal(name="Arkose challenge")])

    result = run_email_step(PageDriver(page), address="preview@example.invalid")

    assert result.page == "challenge"
    assert "frame" in result.reason
    assert page.typed == []
    assert page.clicks == []


def test_an_unknown_driver_page_is_not_allowed_through() -> None:
    page = FakePage(text="an entirely unfamiliar layout")

    result = run_email_step(PageDriver(page), address="preview@example.invalid")

    assert result.page == "challenge"
    assert result.reason == UNKNOWN_REASON
    assert page.typed == []


def test_the_captcha_cli_returns_refused_for_unknown_and_ok_for_clear(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert browser_main(["captcha", str(FIXTURES / "captcha-unknown.json"), "--json"]) == 3
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "challenge-present"
    assert payload["source"] == "page"

    assert browser_main(["captcha", str(FIXTURES / "captcha-clear.json")]) == 0
    assert capsys.readouterr().out.startswith("clear")


def test_the_captcha_cli_also_blocks_a_checkpoint_without_calling_it_captcha(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "checkpoint.json"
    path.write_text(json.dumps({"text": "Verify your identity"}), encoding="utf-8")

    assert browser_main(["captcha", str(path), "--json"]) == 3
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "checkpoint"
    assert payload["blocked"] is True
    assert payload["present"] is False
    assert payload["code"] == ""


def test_the_captcha_cli_rejects_a_bad_observation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "bad.json"
    path.write_text('{"text": "page", "timed_out": "yes"}', encoding="utf-8")

    assert browser_main(["captcha", str(path)]) == 2
    assert "true or false" in capsys.readouterr().err


# ------------------------------------------------------------- policy proofs


class FakePlaywrightPage:
    """The two evaluated reads the real adapter needs; no Playwright import or window."""

    url = "https://example.test/signup"

    def title(self) -> str:
        return "Create your account"

    def evaluate(self, script: str, argument: object = None) -> object:
        if "document.body" in script:
            return "Create your account. Phone, email, or username."
        return {
            "frames": [{"role": "document", "name": "Arkose challenge", "visible": True}],
            "containers": [],
        }


def test_the_playwright_adapter_supplies_semantic_facts_without_a_browser() -> None:
    driver = PlaywrightDriver(
        context=object(),
        page=FakePlaywrightPage(),
        channel="fake",
        version="",
        playwright=object(),
    )

    observation = driver.captcha_observation()
    result = detect_captcha(observation)

    assert observation.page.title == "Create your account"
    assert observation.frames[0].name == "Arkose challenge"
    assert result.present is True
    assert result.source is CaptchaSource.FRAME


def test_the_live_observation_path_never_enters_or_manipulates_a_challenge() -> None:
    source = inspect.getsource(PlaywrightDriver.captcha_observation)

    for forbidden in (
        "contentWindow",
        "contentDocument",
        ".src",
        ".click(",
        ".reload(",
        ".scroll(",
    ):
        assert forbidden not in source


def test_safety_and_the_adr_use_the_exact_same_forbidden_behaviours() -> None:
    safety = (ROOT / "docs" / "SAFETY.md").read_text(encoding="utf-8")
    adr = (ROOT / "docs" / "adr" / "0005-captcha-solving-extension.md").read_text(encoding="utf-8")

    for behaviour in FORBIDDEN_CAPTCHA_BEHAVIOURS:
        assert behaviour in safety
        assert behaviour in adr


def test_the_detector_has_no_provider_client_key_or_network_path() -> None:
    path = ROOT / "src" / "consent_signup" / "browser" / "captcha.py"
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])

    assert not imports & {"requests", "httpx", "urllib", "socket", "keyring"}
    for forbidden in ("2captcha.com", "capsolver.com", "solver_client", "api_key"):
        assert forbidden not in source
