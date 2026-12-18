from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from consent_signup.browser.cli import main
from consent_signup.browser.errors import E_SELECTOR_MOVED
from consent_signup.browser.fields import Field, FieldMoved, render_matches, require, resolve
from consent_signup.browser.selectors import (
    CONFIDENCE_ORDER,
    FIELD_RULES,
    SELECTORS,
    TESTED_LOCALES,
    Confidence,
    FieldRule,
    known_fields,
    rules_for,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
REPO = Path(__file__).resolve().parents[1]


def load(name: str) -> tuple[str, list[Field]]:
    payload = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return payload["locale"], [Field.from_dict(item) for item in payload["fields"]]


# ---------------------------------------------------------------- two locales


def test_the_english_signup_page_resolves_every_field() -> None:
    locale, fields = load("signup-en.json")

    found = resolve(fields, locale=locale)

    assert set(found) == {"email", "password", "code", "display_name", "bio"}
    assert found["email"].confidence is Confidence.STABLE
    assert found["password"].confidence is Confidence.STABLE
    assert found["code"].confidence is Confidence.STABLE
    assert found["display_name"].confidence is Confidence.STABLE
    assert found["bio"].confidence is Confidence.TEXT


def test_the_french_signup_page_resolves_every_field() -> None:
    locale, fields = load("signup-fr.json")

    found = resolve(fields, locale=locale)

    assert set(found) == {"email", "password", "code", "display_name", "bio"}
    assert found["email"].confidence is Confidence.STABLE
    assert found["password"].confidence is Confidence.STABLE
    assert found["code"].confidence is Confidence.STABLE
    assert found["display_name"].confidence is Confidence.TEXT
    assert found["bio"].confidence is Confidence.TEXT


def test_the_six_code_boxes_resolve_as_one_code_field() -> None:
    locale, fields = load("verify-code-boxes.json")

    found = resolve(fields, locale=locale)

    assert set(found) == {"code"}
    assert found["code"].boxes == 6
    assert found["code"].index == 0
    assert found["code"].confidence is Confidence.STABLE
    assert found["code"].evidence == "6 single-digit boxes (maxlength=1)"


@pytest.mark.parametrize("count", [5, 7])
def test_a_wrong_number_of_single_digit_code_boxes_is_refused(count: int) -> None:
    fields = [
        Field(name=f"box_{index}", autocomplete="one-time-code", maxlength="1")
        for index in range(count)
    ]

    with pytest.raises(FieldMoved) as caught:
        resolve(fields, locale="en")

    assert f"{count} inputs look like 'code'" in str(caught.value)
    assert "ambiguous" in str(caught.value)


def test_six_code_like_inputs_that_are_not_single_digit_are_refused() -> None:
    fields = [
        Field(name=f"box_{index}", autocomplete="one-time-code", maxlength="1")
        for index in range(5)
    ]
    fields.append(Field(name="box_5", autocomplete="one-time-code", maxlength="2"))

    with pytest.raises(FieldMoved):
        resolve(fields, locale="en")


def test_the_live_entry_page_finds_the_address_field_by_name() -> None:
    locale, fields = load("signup-x-entry.json")

    found = resolve(fields, locale=locale)

    assert found["email"].confidence is Confidence.STABLE
    assert found["email"].evidence == "name=username_or_email"


def test_a_misleading_entry_label_does_not_beat_the_name() -> None:
    """The live field is labelled 'Email or username'; the name is the stronger fact."""
    locale, fields = load("signup-x-entry.json")

    found = resolve(fields, locale=locale)

    assert found["email"].confidence is not Confidence.TEXT
    assert "label" not in found["email"].evidence


def test_the_same_page_maps_the_same_way_in_both_locales() -> None:
    en_locale, en_fields = load("signup-en.json")
    fr_locale, fr_fields = load("signup-fr.json")

    assert set(resolve(en_fields, locale=en_locale)) == set(resolve(fr_fields, locale=fr_locale))


def test_the_text_fallback_ignores_case_and_accents() -> None:
    fields = [Field(label="MOT DE PASSE")]

    found = resolve(fields, locale="fr")

    assert found["password"].confidence is Confidence.TEXT
    assert found["password"].index == 0


def test_a_sectioned_autocomplete_token_still_matches() -> None:
    fields = [Field(name="courriel", autocomplete="section-blue email")]

    found = resolve(fields, locale="fr")

    assert found["email"].evidence == "autocomplete=email"


def test_a_stable_attribute_beats_a_misleading_label() -> None:
    """The label says password, the attribute says email; the attribute wins."""
    fields = [Field(autocomplete="email", label="Mot de passe")]

    found = resolve(fields, locale="fr")

    assert "email" in found
    assert "password" not in found


def test_a_labelled_field_without_attributes_is_found_by_text() -> None:
    fields = [Field(label="Adresse e-mail")]

    found = resolve(fields, locale="fr")

    assert found["email"].confidence is Confidence.TEXT
    assert "adresse e-mail" in found["email"].evidence


# ---------------------------------------------------------------- stopping


def test_an_unknown_page_stops_instead_of_guessing() -> None:
    locale, fields = load("unknown-page.json")

    with pytest.raises(FieldMoved) as caught:
        require(fields, locale=locale, names=("email", "password"))

    assert caught.value.code == E_SELECTOR_MOVED
    message = str(caught.value)
    assert "email" in message and "password" in message
    assert "finish the step by hand" in message


def test_an_untested_locale_never_falls_through_to_labels() -> None:
    fields = [Field(label="Mot de passe")]

    assert resolve(fields, locale="de") == {}
    with pytest.raises(FieldMoved):
        require(fields, locale="de", names=("password",))


def test_two_inputs_for_one_field_are_ambiguous() -> None:
    fields = [
        Field(name="email", type="email"),
        Field(name="email_confirm", type="email"),
    ]

    with pytest.raises(FieldMoved) as caught:
        resolve(fields, locale="en")

    assert "2 inputs look like 'email'" in str(caught.value)
    assert "ambiguous" in str(caught.value)


def test_one_input_matching_two_fields_is_ambiguous() -> None:
    fields = [Field(label="Email code")]

    with pytest.raises(FieldMoved) as caught:
        resolve(fields, locale="en")

    assert "matches both" in str(caught.value)


def test_require_names_only_the_missing_field() -> None:
    fields = [Field(name="email", type="email")]

    with pytest.raises(FieldMoved) as caught:
        require(fields, locale="en", names=("email", "password"))

    assert "'password'" in str(caught.value)
    assert "'email'" not in str(caught.value)


def test_a_resolved_page_returns_only_the_required_fields() -> None:
    locale, fields = load("signup-en.json")

    found = require(fields, locale=locale, names=("email", "password"))

    assert set(found) == {"email", "password"}


# ---------------------------------------------------------------- the registry


def test_the_registry_has_one_entry_per_field_per_confidence() -> None:
    assert known_fields() == ("email", "password", "code", "display_name", "bio")
    for name in known_fields():
        confidences = [rule.confidence for rule in rules_for(name)]
        assert confidences == [Confidence.STABLE, Confidence.TEXT]


def test_every_text_rule_uses_a_tested_locale() -> None:
    for rule in FIELD_RULES:
        if rule.confidence is Confidence.TEXT:
            assert set(rule.labels) <= TESTED_LOCALES


def test_a_text_rule_for_an_untested_locale_is_refused() -> None:
    with pytest.raises(ValueError, match="untested locale"):
        FieldRule("email", Confidence.TEXT, labels={"de": ("E-Mail",)})


def test_a_landmark_rule_is_refused_until_geometry_exists() -> None:
    with pytest.raises(ValueError, match="geometry"):
        FieldRule("email", Confidence.LANDMARK, names=("email",))


def test_a_stable_rule_needs_an_attribute() -> None:
    with pytest.raises(ValueError, match="no attribute"):
        FieldRule("email", Confidence.STABLE)


def test_the_confidence_order_is_stable_then_landmark_then_text() -> None:
    assert CONFIDENCE_ORDER == (
        Confidence.STABLE,
        Confidence.LANDMARK,
        Confidence.TEXT,
    )


def test_strict_mode_refuses_a_label_only_match() -> None:
    fields = [Field(label="Email address"), Field(name="password", type="password")]

    assert resolve(fields, locale="en")["email"].confidence is Confidence.TEXT
    with pytest.raises(FieldMoved, match="strict mode needs a stable attribute"):
        resolve(fields, locale="en", strict=True)


def test_strict_mode_accepts_the_live_entry_page() -> None:
    locale, fields = load("signup-x-entry.json")

    found = resolve(fields, locale=locale, strict=True)

    assert found["email"].evidence == "name=username_or_email"


def test_a_css_selector_value_lives_only_in_the_registry() -> None:
    """A selector string copied into another module is a second source of truth."""
    source = REPO / "src" / "consent_signup"
    others = [
        path.read_text(encoding="utf-8")
        for path in source.rglob("*.py")
        if path.name != "selectors.py"
    ]
    for selector in SELECTORS:
        if selector.kind != "css" or not selector.value:
            continue
        for text in others:
            assert selector.value not in text, (selector.name, selector.value)


def test_the_registry_is_the_only_place_a_label_lives() -> None:
    """A label in the resolver would be a second source of truth."""
    resolver = (REPO / "src" / "consent_signup" / "browser" / "fields.py").read_text(
        encoding="utf-8"
    )
    registry = (REPO / "src" / "consent_signup" / "browser" / "selectors.py").read_text(
        encoding="utf-8"
    )
    for rule in FIELD_RULES:
        for words in rule.labels.values():
            for word in words:
                if len(word) <= 4:
                    continue
                assert word in registry
                assert word.lower() not in resolver.lower(), word


def test_the_fixtures_are_small_and_carry_no_session_data() -> None:
    for path in FIXTURES.glob("*.json"):
        text = path.read_text(encoding="utf-8")
        assert len(text.encode("utf-8")) < 200_000
        assert not re.search(r"[0-9a-f]{32,}", text.lower())
        lowered = text.lower()
        for word in ("auth_token", "ct0", "cookie", "sessionid", "bearer "):
            assert word not in lowered


# ---------------------------------------------------------------- the model


def test_a_field_needs_at_least_one_attribute() -> None:
    with pytest.raises(ValueError, match="at least one attribute"):
        Field()


def test_a_field_rejects_a_non_object() -> None:
    with pytest.raises(ValueError, match="must be an object"):
        Field.from_dict([])


def test_a_field_rejects_a_non_string_attribute() -> None:
    with pytest.raises(ValueError, match="must be a string"):
        Field.from_dict({"name": 3})


def test_a_field_round_trips_through_a_dict() -> None:
    field = Field(name="email", type="email", label="Email address")
    assert Field.from_dict(field.to_dict()) == field


def test_an_accessible_name_prefers_the_label_over_the_placeholder() -> None:
    assert Field(label="Email", placeholder="you@example.test").accessible_name == "Email"
    assert Field(placeholder="you@example.test").accessible_name == "you@example.test"


def test_the_rendered_table_names_the_confidence_and_the_locale() -> None:
    locale, fields = load("signup-fr.json")
    text = render_matches(resolve(fields, locale=locale), locale=locale)
    assert "field" in text and "confidence" in text
    assert "display_name" in text and "text" in text
    assert "locale fr, 5 field(s) found" in text


# ---------------------------------------------------------------- the CLI


def test_the_cli_resolves_a_french_page(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["fields", str(FIXTURES / "signup-fr.json")])
    out = capsys.readouterr().out
    assert code == 0
    assert "locale fr, 5 field(s) found" in out
    assert "display_name" in out


def test_the_cli_requires_the_named_fields(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            "fields",
            str(FIXTURES / "unknown-page.json"),
            "--require",
            "email,password",
        ]
    )
    assert code == 3
    assert capsys.readouterr().err.startswith(f"{E_SELECTOR_MOVED}:")


def test_the_cli_json_is_machine_readable(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["fields", str(FIXTURES / "signup-en.json"), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["locale"] == "en"
    assert payload["fields"]["email"]["confidence"] == "stable"
    assert payload["fields"]["bio"]["confidence"] == "text"


def test_the_cli_accepts_a_locale_override(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["fields", str(FIXTURES / "signup-fr.json"), "--locale", "FR"]) == 0
    assert "locale FR" in capsys.readouterr().out


def test_the_cli_refuses_malformed_json(capsys: pytest.CaptureFixture[str]) -> None:
    bad = FIXTURES / "not-json.tmp"
    bad.write_text("{", encoding="utf-8")
    try:
        assert main(["fields", str(bad)]) == 2
        assert "not valid JSON" in capsys.readouterr().err
    finally:
        bad.unlink(missing_ok=True)


def test_the_cli_refuses_a_field_list_that_is_not_a_list(
    capsys: pytest.CaptureFixture[str],
) -> None:
    bad = FIXTURES / "not-list.tmp"
    bad.write_text('{"locale": "en", "fields": 3}', encoding="utf-8")
    try:
        assert main(["fields", str(bad)]) == 2
        assert "fields must be a list" in capsys.readouterr().err
    finally:
        bad.unlink(missing_ok=True)
