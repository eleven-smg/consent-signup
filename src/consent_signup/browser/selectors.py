"""The single selector checklist (#14).

One file lists every element the step map needs. A selector starts **unset and unverified**:
the value is recorded from a real, visible page during the #14 live pass, and only then does
``verified`` become true. A live driver refuses to act on an unset or unverified selector, so a
guess can never quietly become automation.

The rehearsal uses selector *names* only, so it can prove the step order and the take-over rule
before any selector is chosen.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..state import STEPS
from .errors import E_BROWSER_SELECTOR, BrowserError

#: How a selector will eventually be written down.
KINDS: frozenset[str] = frozenset({"css", "text", "role", "label"})


@dataclass(frozen=True)
class Selector:
    """One element the step map needs, and whether it has been seen on a live page."""

    step: str
    name: str
    kind: str
    description: str
    value: str = ""
    verified: bool = False

    def __post_init__(self) -> None:
        if self.step not in STEPS:
            raise ValueError(f"selector {self.name!r} belongs to unknown step {self.step!r}")
        if self.kind not in KINDS:
            raise ValueError(f"selector {self.name!r} has unknown kind {self.kind!r}")
        if self.verified and not self.value.strip():
            raise ValueError(f"selector {self.name!r} cannot be verified without a value")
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
            "ready": self.ready,
        }


#: The checklist. Order follows the step map so a reviewer can read it top to bottom.
SELECTORS: tuple[Selector, ...] = (
    Selector("email", "email_input", "css", "the address field the operator's inbox feeds"),
    Selector("email", "email_continue", "css", "the button that accepts the address"),
    Selector("captcha", "captcha_frame", "css", "the challenge iframe, if the site shows one"),
    Selector("captcha", "captcha_done", "css", "the marker that the operator cleared the page"),
    Selector("signup", "signup_name", "css", "the display-name field on the creation form"),
    Selector("signup", "signup_email", "css", "the email field on the creation form"),
    Selector("signup", "signup_password", "css", "the password field on the creation form"),
    Selector("signup", "signup_submit", "css", "the final create-account button"),
    Selector("verify", "verify_code", "css", "the code field on the confirmation page"),
    Selector("verify", "verify_submit", "css", "the button that submits the code"),
    Selector("profile", "profile_name", "css", "the display-name field in the profile editor"),
    Selector("profile", "profile_bio", "css", "the bio field in the profile editor"),
    Selector("profile", "profile_avatar", "css", "the avatar upload control"),
    Selector("profile", "profile_save", "css", "the save button in the profile editor"),
    Selector("review", "review_done", "css", "the signed-in marker that ends the run"),
)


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
