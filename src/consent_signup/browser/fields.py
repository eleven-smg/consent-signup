"""Find a field without reading its label (#9).

The audited tools match visible Japanese text, hardcode "Turkey", or click by screen coordinates.
All three break on the first locale change or layout A/B test. This module resolves a field in the
order the issue sets:

1. **stable attributes** - ``autocomplete``, ``name``, ``type``, ``data-testid``, role;
2. **landmark** - position relative to something stable. Needs geometry, so it waits for the
   driver and is not implemented here;
3. **visible text** - a label or placeholder, matched against the small per-locale table in
   :mod:`consent_signup.browser.selectors`, and only for a locale the project has tested.

The important behaviour is the failure. A page with no match, two matches for one field, or one
field that matches two fields, raises ``E-SELECTOR-MOVED`` and stops. There is no "best guess" and
no blind click: the operator finishes the step by hand and the registry is updated.

Text comparison is accent-insensitive and case-insensitive, so ``Vérification`` and
``verification`` are the same word. That is a convenience for the table, not permission to guess:
an untested locale never falls through to labels.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Any

from .errors import E_SELECTOR_MOVED, BrowserError
from .selectors import (
    CONFIDENCE_ORDER,
    FIELD_RULES,
    TESTED_LOCALES,
    Confidence,
    FieldRule,
)

#: The attributes a page may report for one field. Everything is optional, but not all empty.
ATTRIBUTES = (
    "name",
    "type",
    "autocomplete",
    "testid",
    "role",
    "label",
    "placeholder",
    "maxlength",
)


class FieldMoved(BrowserError):
    """A field could not be identified unambiguously. Never a blind click."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code=E_SELECTOR_MOVED)


@dataclass(frozen=True)
class Field:
    """What the page says about one input, without any interpretation."""

    name: str = ""
    type: str = ""
    autocomplete: str = ""
    testid: str = ""
    role: str = ""
    label: str = ""
    placeholder: str = ""
    maxlength: str = ""

    def __post_init__(self) -> None:
        if not any(getattr(self, attribute).strip() for attribute in ATTRIBUTES):
            raise ValueError("a field needs at least one attribute")

    @property
    def accessible_name(self) -> str:
        return self.label or self.placeholder

    @classmethod
    def from_dict(cls, payload: Any) -> Field:
        if not isinstance(payload, dict):
            raise ValueError("a field must be an object")
        values: dict[str, str] = {}
        for attribute in ATTRIBUTES:
            value = payload.get(attribute, "")
            if not isinstance(value, str):
                raise ValueError(f"{attribute} must be a string")
            values[attribute] = value
        return cls(**values)

    def to_dict(self) -> dict[str, str]:
        return {attribute: getattr(self, attribute) for attribute in ATTRIBUTES}


@dataclass(frozen=True)
class Match:
    """One resolved field: which rule won, how, and which input it was.

    ``boxes`` is 1 for an ordinary input and 6 when the code is split across six single-digit
    boxes; ``index`` is then the first box.
    """

    field: str
    confidence: Confidence
    evidence: str
    index: int
    boxes: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "confidence": self.confidence.value,
            "evidence": self.evidence,
            "index": self.index,
            "boxes": self.boxes,
        }


def _norm(text: str) -> str:
    """Casefold, strip accents and collapse whitespace, so a label compares as a word."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(plain.casefold().split())


def _stable_evidence(rule: FieldRule, field: Field) -> str:
    tokens = _norm(field.autocomplete).split(" ") if field.autocomplete else []
    for token in tokens:
        if token and token in rule.autocomplete:
            return f"autocomplete={token}"
    name = field.name.strip().lower()
    if name and name in rule.names:
        return f"name={name}"
    field_type = field.type.strip().lower()
    if field_type and field_type in rule.types:
        return f"type={field_type}"
    testid = field.testid.strip().lower()
    if testid and testid in rule.testids:
        return f"data-testid={testid}"
    role = field.role.strip().lower()
    if role and role in rule.roles:
        return f"role={role}"
    return ""


def _text_evidence(rule: FieldRule, field: Field, locale: str) -> str:
    words = rule.labels.get(locale, ())
    haystack = _norm(field.accessible_name)
    if not haystack:
        return ""
    for word in words:
        needle = _norm(word)
        if needle and needle in haystack:
            return f"label~{word!r}"
    return ""


def _evidence(rule: FieldRule, field: Field, locale: str) -> str:
    if rule.confidence is Confidence.TEXT:
        return _text_evidence(rule, field, locale)
    return _stable_evidence(rule, field)


def resolve(
    fields: list[Field] | tuple[Field, ...],
    *,
    locale: str,
    strict: bool = False,
) -> dict[str, Match]:
    """Resolve every field the page offers, best confidence first.

    A field matched twice at the same confidence, or one input claimed by two rules, raises
    :class:`FieldMoved` instead of picking one. The exception is the recorded six-box code page:
    exactly six single-character inputs (``maxlength="1"``) become one ``code`` match with
    ``boxes=6``; five, seven or non-single-character boxes are still refused unless one input
    matches the code rule normally.
    """
    language = locale.strip().lower()
    found: dict[str, Match] = {}
    used: set[int] = set()

    boxes = [index for index, field in enumerate(fields) if field.maxlength.strip() == "1"]
    if len(boxes) == 6:
        found["code"] = Match(
            field="code",
            confidence=Confidence.STABLE,
            evidence="6 single-digit boxes (maxlength=1)",
            index=boxes[0],
            boxes=6,
        )
        used.update(boxes)

    for confidence in CONFIDENCE_ORDER:
        if confidence is Confidence.LANDMARK:
            continue
        if confidence is Confidence.TEXT and language not in TESTED_LOCALES:
            break
        claims: dict[int, list[tuple[FieldRule, str]]] = {}
        for rule in FIELD_RULES:
            if rule.confidence is not confidence:
                continue
            hits = [
                (index, evidence)
                for index, field in enumerate(fields)
                if index not in used and (evidence := _evidence(rule, field, language))
            ]
            if len(hits) > 1:
                indexes = ", ".join(str(index) for index, _ in hits)
                raise FieldMoved(
                    f"{len(hits)} inputs look like {rule.field!r} ({rule.confidence.value}); "
                    f"inputs {indexes} are ambiguous, so the page needs a hand"
                )
            if hits:
                index, evidence = hits[0]
                claims.setdefault(index, []).append((rule, evidence))
        for index, claim in claims.items():
            if len(claim) > 1:
                names = " and ".join(repr(rule.field) for rule, _ in claim)
                raise FieldMoved(
                    f"input {index} matches both {names}; the registry needs a narrower rule"
                )
            rule, evidence = claim[0]
            found.setdefault(
                rule.field,
                Match(
                    field=rule.field,
                    confidence=rule.confidence,
                    evidence=evidence,
                    index=index,
                ),
            )
            used.add(index)

    if strict:
        weak = [match for match in found.values() if match.confidence is Confidence.TEXT]
        if weak:
            names = ", ".join(repr(match.field) for match in weak)
            raise FieldMoved(
                f"{names} resolved only by a visible label; strict mode needs a stable "
                "attribute, so the page needs a hand and the registry needs a rule"
            )
    return found


def require(
    fields: list[Field] | tuple[Field, ...],
    *,
    locale: str,
    names: tuple[str, ...],
    strict: bool = False,
) -> dict[str, Match]:
    """Resolve and then insist that every named field is present."""
    found = resolve(fields, locale=locale, strict=strict)
    missing = [name for name in names if name not in found]
    if missing:
        raise FieldMoved(
            f"could not find {', '.join(repr(name) for name in missing)} on the page "
            f"(locale {locale!r}); finish the step by hand and update the registry"
        )
    return {name: found[name] for name in names}


def render_matches(matches: dict[str, Match], *, locale: str) -> str:
    """A short table for the CLI and the tour."""
    lines = [f"{'field':<14} {'confidence':<11} evidence"]
    for match in matches.values():
        lines.append(f"{match.field:<14} {match.confidence.value:<11} {match.evidence}")
    lines.append(f"locale {locale}, {len(matches)} field(s) found")
    return "\n".join(lines)


__all__ = [
    "Field",
    "FieldMoved",
    "Match",
    "render_matches",
    "require",
    "resolve",
]
