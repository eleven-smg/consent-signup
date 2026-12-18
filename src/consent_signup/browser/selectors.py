"""The single selector checklist (#14).

One file lists every element the step map needs. A selector starts **unset and unverified**:
the value is recorded from a real, visible page during the #14 live pass, and only then does
``verified`` become true. A live driver refuses to act on an unset or unverified selector, so a
guess can never quietly become automation.

The rehearsal uses selector *names* only, so it can prove the step order and the take-over rule
before any selector is chosen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from dataclasses import field as dc_field
from enum import Enum
from typing import Any

from ..state import STEPS
from .errors import E_BROWSER_SELECTOR, BrowserError

#: How a selector will eventually be written down.
KINDS: frozenset[str] = frozenset({"css", "text", "role", "label"})


class Confidence(str, Enum):
    """How a field was identified, from best to last resort (#9)."""

    STABLE = "stable"
    LANDMARK = "landmark"
    TEXT = "text"


#: The order the resolver tries. ``landmark`` needs page geometry, so it waits for the driver.
CONFIDENCE_ORDER: tuple[Confidence, ...] = (
    Confidence.STABLE,
    Confidence.LANDMARK,
    Confidence.TEXT,
)

#: A locale whose visible labels the project has actually tested. Any other locale stops.
TESTED_LOCALES: frozenset[str] = frozenset({"en", "fr"})


@dataclass(frozen=True)
class Selector:
    """One element the step map needs, and whether it has been seen on a live page."""

    step: str
    name: str
    kind: str
    description: str
    value: str = ""
    verified: bool = False
    last_verified: str = ""

    def __post_init__(self) -> None:
        if self.step not in STEPS:
            raise ValueError(f"selector {self.name!r} belongs to unknown step {self.step!r}")
        if self.kind not in KINDS:
            raise ValueError(f"selector {self.name!r} has unknown kind {self.kind!r}")
        if self.verified and not self.value.strip():
            raise ValueError(f"selector {self.name!r} cannot be verified without a value")
        if self.verified and not self.last_verified.strip():
            raise ValueError(
                f"selector {self.name!r} cannot be verified without the date it was seen"
            )
        if self.last_verified and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", self.last_verified):
            raise ValueError(
                f"selector {self.name!r} has a last_verified date that is not YYYY-MM-DD"
            )
        if not self.description.strip():
            raise ValueError(f"selector {self.name!r} needs a description")

    @property
    def ready(self) -> bool:
        """A live driver may use this selector only when it is both set and verified."""
        return self.verified and bool(self.value.strip())

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "name": self.name,
            "kind": self.kind,
            "description": self.description,
            "value": self.value,
            "verified": self.verified,
            "last_verified": self.last_verified,
            "ready": self.ready,
        }


#: The checklist. Order follows the step map so a reviewer can read it top to bottom.
SELECTORS: tuple[Selector, ...] = (
    Selector(
        "email",
        "email_input",
        "css",
        "the address field the operator's inbox feeds",
        value='input[name="username_or_email"]',
        verified=True,
        last_verified="2026-12-06",
    ),
    Selector(
        "email",
        "email_continue",
        "text",
        "the button that accepts the address",
        value="Continue",
        verified=True,
        last_verified="2026-12-06",
    ),
    Selector("captcha", "captcha_frame", "css", "the challenge iframe, if the site shows one"),
    Selector("captcha", "captcha_done", "css", "the marker that the operator cleared the page"),
    Selector(
        "verify",
        "verify_code_boxes",
        "css",
        "the six single-digit code boxes on the confirmation page (one digit each)",
    ),
    Selector("verify", "verify_submit", "css", "the button that submits the six-digit code"),
    Selector("birthday", "birthday_month", "css", "the Month dropdown on the birthday page"),
    Selector("birthday", "birthday_day", "css", "the Day dropdown on the birthday page"),
    Selector("birthday", "birthday_year", "css", "the Year dropdown on the birthday page"),
    Selector("birthday", "birthday_submit", "css", "the Continue control on the birthday page"),
    Selector("signup", "signup_name", "css", "the display-name field on the account creation form"),
    Selector("signup", "signup_username", "css", "the username field on the account creation form"),
    Selector("signup", "signup_password", "css", "the password field on the account creation form"),
    Selector(
        "signup",
        "signup_preferences_toggle",
        "css",
        "the email-discovery toggle on the privacy preferences page",
    ),
    Selector("signup", "signup_submit", "css", "the Continue control that completes signup"),
    Selector("profile", "profile_name", "css", "the display-name field in the profile editor"),
    Selector("profile", "profile_bio", "css", "the bio field in the profile editor"),
    Selector("profile", "profile_avatar", "css", "the profile picture upload control"),
    Selector(
        "profile",
        "profile_skip",
        "css",
        "the Skip for now control on the profile picture page",
    ),
    Selector("profile", "profile_save", "css", "the save button in the profile editor"),
    Selector(
        "notifications",
        "notifications_enable",
        "css",
        "the Enable Notifications control on the notifications prompt",
    ),
    Selector(
        "notifications",
        "notifications_decline",
        "css",
        "the Not Now control on the notifications prompt",
    ),
    Selector("review", "review_done", "css", "the signed-in marker that ends the run"),
    Selector(
        "review",
        "review_suspended",
        "css",
        "the suspension notice on the home feed that stops the run",
    ),
)


@dataclass(frozen=True)
class FieldRule:
    """One way to recognise one field, at one confidence level (#9).

    A field has more than one entry when it has more than one way to be found: a stable rule and a
    text rule. The resolver tries ``stable`` first and never lets a label override an attribute.
    """

    field: str
    confidence: Confidence
    autocomplete: tuple[str, ...] = ()
    names: tuple[str, ...] = ()
    types: tuple[str, ...] = ()
    testids: tuple[str, ...] = ()
    roles: tuple[str, ...] = ()
    labels: dict[str, tuple[str, ...]] = dc_field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.field.strip():
            raise ValueError("a field rule needs a field name")
        if self.confidence is Confidence.LANDMARK:
            raise ValueError("landmark rules need page geometry and are not written down yet")
        if self.confidence is Confidence.TEXT:
            if not self.labels:
                raise ValueError(f"text rule for {self.field!r} needs at least one locale")
            unknown = set(self.labels) - TESTED_LOCALES
            if unknown:
                raise ValueError(
                    f"text rule for {self.field!r} names untested locale(s): "
                    + ", ".join(sorted(unknown))
                )
        elif not (self.autocomplete or self.names or self.types or self.testids or self.roles):
            raise ValueError(f"stable rule for {self.field!r} has no attribute to match")

    @property
    def kind(self) -> str:
        """Which selector family this rule belongs to, for a reviewer."""
        if self.confidence is Confidence.TEXT:
            return "label"
        if self.autocomplete or self.names or self.types:
            return "css"
        return "role"


#: One entry per field per confidence. This table is the only place a field attribute or a
#: localised label is written down; ``fields.py`` only compares against it.
FIELD_RULES: tuple[FieldRule, ...] = (
    FieldRule(
        "email",
        Confidence.STABLE,
        autocomplete=("email",),
        names=("email", "email_address", "user_email", "e-mail", "username_or_email"),
        types=("email",),
        testids=("email", "signup-email"),
    ),
    FieldRule(
        "email",
        Confidence.TEXT,
        labels={
            "en": ("email address", "email", "e-mail"),
            "fr": ("adresse e-mail", "adresse email", "courriel"),
        },
    ),
    FieldRule(
        "password",
        Confidence.STABLE,
        autocomplete=("new-password", "current-password"),
        names=("password", "passwd", "new_password"),
        types=("password",),
        testids=("password", "signup-password"),
    ),
    FieldRule(
        "password",
        Confidence.TEXT,
        labels={"en": ("password",), "fr": ("mot de passe",)},
    ),
    FieldRule(
        "code",
        Confidence.STABLE,
        autocomplete=("one-time-code",),
        names=("code", "otp", "verification_code", "verification-code"),
        testids=("code", "otp", "verification-code"),
    ),
    FieldRule(
        "code",
        Confidence.TEXT,
        labels={
            "en": ("verification code", "code"),
            "fr": ("code de verification", "code"),
        },
    ),
    FieldRule(
        "display_name",
        Confidence.STABLE,
        autocomplete=("name", "nickname"),
        names=("display_name", "display-name", "nickname", "name"),
        testids=("display-name", "name"),
    ),
    FieldRule(
        "display_name",
        Confidence.TEXT,
        labels={"en": ("display name", "name"), "fr": ("nom d'affichage", "nom")},
    ),
    FieldRule(
        "bio",
        Confidence.STABLE,
        names=("bio", "about", "description"),
        testids=("bio", "about"),
    ),
    FieldRule(
        "bio",
        Confidence.TEXT,
        labels={"en": ("bio", "about you"), "fr": ("a propos de vous", "bio")},
    ),
)


def rules_for(field_name: str) -> tuple[FieldRule, ...]:
    """Every rule for one field, best confidence first."""
    return tuple(rule for rule in FIELD_RULES if rule.field == field_name)


def known_fields() -> tuple[str, ...]:
    """The field names the registry knows, in table order and without repeats."""
    return tuple(dict.fromkeys(rule.field for rule in FIELD_RULES))


def selectors_for(step: str) -> tuple[Selector, ...]:
    """Every selector the given step needs, in checklist order."""
    if step not in STEPS:
        raise BrowserError(f"unknown step {step!r}", code=E_BROWSER_SELECTOR)
    return tuple(item for item in SELECTORS if item.step == step)


def unverified(step: str | None = None) -> tuple[Selector, ...]:
    """Selectors that a live driver must still refuse to use."""
    items = SELECTORS if step is None else selectors_for(step)
    return tuple(item for item in items if not item.ready)


def require_ready(step: str) -> None:
    """Raise if a live driver could not run this step yet."""
    missing = unverified(step)
    if missing:
        names = ", ".join(item.name for item in missing)
        raise BrowserError(
            f"step {step!r} still has unverified selector(s): {names}; "
            "record them on a live page before driving (#14)",
            code=E_BROWSER_SELECTOR,
        )


def ready_count() -> tuple[int, int]:
    """(ready, total) for the footer of the checklist."""
    return sum(1 for item in SELECTORS if item.ready), len(SELECTORS)
