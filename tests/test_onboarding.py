"""Onboarding sub-steps (#40): defaults, refusals, rules, persistence and the report."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from consent_signup.cli import EXIT_OK, EXIT_REFUSED
from consent_signup.cli import main as cli_main
from consent_signup.failures import FAILURES_BY_CODE, lookup
from consent_signup.onboarding import (
    ALWAYS_DECLINED,
    DEFAULTS,
    MARKERS,
    NOTES,
    SUBSTEPS,
    Action,
    Onboarding,
    OnboardingError,
    SubStepState,
    default_plan,
    identify,
    normalise,
)
from consent_signup.state import RunState
from consent_signup.stepmap import StepMap, onboarding_path_for
from fakes import FakePage

ROOT = Path(__file__).resolve().parents[1]


def test_the_documented_defaults_match_the_issue_table() -> None:
    plan = {entry.step: entry for entry in default_plan()}

    assert plan["avatar"].default is SubStepState.AUTO
    assert plan["bio"].default is SubStepState.AUTO
    for step in ("topics", "follow", "notifications", "app-download", "contact-sync"):
        assert plan[step].default is SubStepState.SKIP


def test_every_sub_step_can_be_skipped_independently_on_its_own_page() -> None:
    for step, markers in MARKERS.items():
        # A page that says exactly this prompt, and nothing else. No browser involved.
        page = FakePage(text=f"Next: {markers[0]}")

        assert identify(page.read().text) == step

        record = Onboarding()
        record.decide(step, "skip")

        assert record.state(step) is SubStepState.SKIP
        assert record.next_pending() != step
        for other in SUBSTEPS:
            if other != step:
                assert record.state(other) is SubStepState.PENDING


def test_follow_with_no_selection_performs_no_action() -> None:
    record = Onboarding()
    record.apply_defaults()

    assert record.action("follow") is Action.NOTHING
    with pytest.raises(OnboardingError) as exc:
        record.decide("follow", "auto")
    assert exc.value.code == "E-ONBOARD-OPERATOR"


@pytest.mark.parametrize("step", sorted(ALWAYS_DECLINED))
def test_app_download_contact_sync_and_notifications_are_always_declined(step: str) -> None:
    record = Onboarding()
    record.apply_defaults()

    assert record.action(step) is Action.DECLINE
    with pytest.raises(OnboardingError) as exc:
        record.decide(step, "auto")
    assert exc.value.code == "E-ONBOARD-DECLINED"


def test_an_unknown_prompt_pauses_instead_of_clicking_the_first_button() -> None:
    map_state = StepMap()
    map_state.apply("start")

    message, keep_going = map_state.apply("unknown Pick a username style for this account")

    assert keep_going is True
    assert lookup("E-ONBOARD-UNKNOWN").message in message
    assert map_state.run.state is RunState.PAUSED
    assert "remember skip" in message
    # There is no click on this path: the step map has no driver to click with.
    assert not hasattr(map_state, "click")


def test_an_ambiguous_page_is_a_pause_not_a_guess() -> None:
    map_state = StepMap()
    map_state.apply("start")

    message, _ = map_state.apply("unknown Turn on notifications and download the app")

    assert "more than one sub-step" in message
    assert map_state.run.state is RunState.PAUSED


def test_a_known_prompt_is_named_without_pausing() -> None:
    map_state = StepMap()
    map_state.apply("start")

    message, _ = map_state.apply("unknown Add a photo to your profile")

    assert "the avatar prompt" in message
    assert map_state.run.state is RunState.RUNNING


def test_an_unknown_prompt_becomes_a_reusable_rule() -> None:
    record = Onboarding(platform="x", locale="en")
    record.remember("Pick a username style", "skip")

    observation = record.observe("Pick a username style for this account")

    assert observation.step is None
    assert observation.rule is not None
    assert observation.decision is SubStepState.SKIP


def test_a_rule_is_scoped_to_its_platform() -> None:
    record = Onboarding(platform="x", locale="en")
    record.remember("Pick a username style", "skip")
    other = Onboarding(platform="elsewhere", locale="en")

    with pytest.raises(OnboardingError):
        other.observe("Pick a username style for this account")


def test_a_rule_cannot_be_automatic_or_pending() -> None:
    record = Onboarding()

    for state in ("auto", "pending"):
        with pytest.raises(OnboardingError):
            record.remember("Pick a username style", state)


@pytest.mark.parametrize("marker", ["Send the code to a@b.invalid", "Use code 1234 to continue"])
def test_a_rule_refuses_a_marker_that_carries_a_value(marker: str) -> None:
    with pytest.raises(OnboardingError) as exc:
        Onboarding().remember(marker, "skip")

    assert exc.value.code == "E-ONBOARD-PRIVATE"


def test_the_operator_can_choose_interests_but_the_tool_never_does() -> None:
    record = Onboarding()
    record.apply_defaults()

    assert record.action("topics") is Action.SKIP
    record.decide("topics", "manual")
    assert record.action("topics") is Action.HAND_OVER


def test_a_picture_or_bio_is_skipped_when_the_profile_has_none() -> None:
    record = Onboarding()
    record.apply_defaults()

    assert record.action("avatar") is Action.FILL
    assert record.action("avatar", available=False) is Action.SKIP
    assert record.action("bio", available=False) is Action.SKIP


def test_a_skip_stays_a_skip_when_marked_done() -> None:
    record = Onboarding()
    record.decide("topics", "skip")
    entry = record.mark_done("topics")

    assert entry.state is SubStepState.SKIP
    assert entry.action is Action.SKIP


def test_a_pending_step_cannot_be_marked_done() -> None:
    with pytest.raises(OnboardingError) as exc:
        Onboarding().mark_done("avatar")

    assert exc.value.code == "E-ONBOARD-DECISION"


def test_an_unknown_sub_step_or_decision_is_refused() -> None:
    record = Onboarding()

    with pytest.raises(OnboardingError) as exc:
        record.decide("widgets", "skip")
    assert exc.value.code == "E-ONBOARD-STEP"

    with pytest.raises(OnboardingError) as exc:
        record.decide("avatar", "perhaps")
    assert exc.value.code == "E-ONBOARD-DECISION"


def test_decisions_and_rules_survive_a_restart(tmp_path: Path) -> None:
    checkpoint = tmp_path / "stepmap.json"
    first = StepMap(checkpoint=checkpoint)
    first.apply("start")
    first.apply("onboard defaults")
    first.apply("onboard avatar done")
    first.apply("unknown Pick a username style for this account")
    first.apply("remember skip")
    first.apply("save")

    second = StepMap.load_or_new(checkpoint)

    assert second.onboarding.state("avatar") is SubStepState.DONE
    assert second.onboarding.state("follow") is SubStepState.SKIP
    assert second.onboarding.next_pending() is None
    assert second.pending_prompt == ""
    observation = second.onboarding.observe("Pick a username style for this account")
    assert observation.decision is SubStepState.SKIP


def test_a_corrupt_decisions_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unsupported onboarding schema"):
        Onboarding.from_dict({"schema": 99})

    with pytest.raises(ValueError, match="unexpected onboarding field"):
        Onboarding.from_dict({**Onboarding().to_dict(), "extra": 1})

    with pytest.raises(ValueError, match="unknown sub-step"):
        Onboarding.from_dict({**Onboarding().to_dict(), "decisions": {"widgets": "skip"}})


def test_the_saved_document_is_json_and_carries_no_values(tmp_path: Path) -> None:
    record = Onboarding()
    record.apply_defaults()
    record.remember("Pick a username style", "manual")

    path = record.save(tmp_path / "decisions.json")
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert payload["schema"] == 1
    assert payload["decisions"]["avatar"] == "auto"
    assert "@" not in path.read_text(encoding="utf-8")
    assert Onboarding.load(path).counts() == record.counts()


def test_the_step_map_lists_the_sub_steps_and_their_actions() -> None:
    map_state = StepMap()
    map_state.apply("onboard defaults")

    text = map_state.render()

    for step in SUBSTEPS:
        assert step in text
    assert "onboard" in text
    assert "the tool never follows" in text


def test_report_lists_what_was_done_and_what_was_skipped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    map_state = StepMap(checkpoint=tmp_path / "stepmap.json")
    map_state.apply("start")
    map_state.apply("onboard defaults")
    map_state.apply("onboard avatar done")
    map_state.apply("save")
    capsys.readouterr()

    assert cli_main(["--report", str(tmp_path / "stepmap.json")]) == EXIT_OK

    out = capsys.readouterr().out
    assert "onboarding 1 done, 5 skipped, 0 pending" in out
    assert "avatar" in out
    assert "contact-sync" in out


def test_report_json_carries_the_plan(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    map_state = StepMap(checkpoint=tmp_path / "stepmap.json")
    map_state.apply("onboard defaults")
    map_state.apply("save")
    capsys.readouterr()

    assert cli_main(["--report", str(tmp_path / "stepmap.json"), "--json"]) == EXIT_OK

    payload = json.loads(capsys.readouterr().out)
    assert payload["onboarding"]["counts"]["skip"] == 5
    assert payload["onboarding"]["plan"][0]["step"] == "avatar"


def test_report_refuses_a_corrupt_decisions_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    map_state = StepMap(checkpoint=tmp_path / "stepmap.json")
    map_state.apply("save")
    onboarding_path_for(tmp_path / "stepmap.json").write_text('{"schema": 99}', encoding="utf-8")
    capsys.readouterr()

    assert cli_main(["--report", str(tmp_path / "stepmap.json")]) == EXIT_REFUSED
    assert "refusing these onboarding decisions" in capsys.readouterr().err


def test_report_without_decisions_behaves_as_before(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    map_state = StepMap()
    map_state.apply("start")
    map_state.apply("save " + str(tmp_path / "bare.json"))
    onboarding_path_for(tmp_path / "bare.json").unlink()
    capsys.readouterr()

    assert cli_main(["--report", str(tmp_path / "bare.json")]) == EXIT_OK
    assert "onboarding" not in capsys.readouterr().out


def test_the_unknown_code_is_a_pause_in_the_taxonomy() -> None:
    failure = FAILURES_BY_CODE["E-ONBOARD-UNKNOWN"]

    assert failure.state is RunState.PAUSED
    assert failure.message.endswith(".")


def test_normalise_collapses_space_and_case() -> None:
    assert normalise("  Turn ON   Notifications ") == "turn on notifications"


def test_the_documentation_covers_the_order_and_the_defaults() -> None:
    text = (ROOT / "docs" / "ONBOARDING.md").read_text(encoding="utf-8")

    for step in SUBSTEPS:
        assert step in text
    for note in NOTES.values():
        assert note in text
    assert "E-ONBOARD-UNKNOWN" in text
    assert "skip" in text
    for step, default in DEFAULTS.items():
        assert step in text
        assert default.value in text
