"""Turn what a page *says* into one explicit state (#6, #14).

The rule of this project is that "what is happening" is never inferred from a screenshot or
from a sleep. A page is a URL, a title and some visible text; those three signals are enough to
name the state and to decide whether the operator must take over. The classifier is pure, so it
is fully tested without a browser.

The live Playwright driver that supplies the signals is :mod:`consent_signup.browser.driver`
(#6). This module is the contract it implements, and ``consent-browser rehearse`` exercises it
offline.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class PageState(str, Enum):
    """The small set of states a signup page may be in."""

    UNKNOWN = "unknown"
    LOGGED_OUT = "logged-out"
    LOGIN_FORM = "login-form"
    SIGNUP_FORM = "signup-form"
    VERIFY_CODE = "verify-code"
    BIRTHDAY_FORM = "birthday-form"
    PROFILE_FORM = "profile-form"
    NOTIFICATIONS_PROMPT = "notifications-prompt"
    CHALLENGE = "challenge"
    CHECKPOINT = "checkpoint"
    RATE_LIMITED = "rate-limited"
    EMAIL_IN_USE = "email-in-use"
    ADDRESS_REFUSED = "address-refused"
    SUSPENDED = "suspended"
    LOGGED_IN = "logged-in"


#: States that always hand the page to the operator. The tool never solves one.
TAKEOVER_STATES: frozenset[PageState] = frozenset(
    {PageState.CHALLENGE, PageState.CHECKPOINT, PageState.RATE_LIMITED}
)

#: States that end the run instead of counting as a success or handing the page over.
STOP_STATES: frozenset[PageState] = frozenset({PageState.SUSPENDED, PageState.ADDRESS_REFUSED})

#: States that must never count as a ready step: unknown, take-over and stop states.
BLOCKING_STATES: frozenset[PageState] = TAKEOVER_STATES | STOP_STATES | {PageState.UNKNOWN}


@dataclass(frozen=True)
class PageSignal:
    """The three things a page can tell us without guessing."""

    url: str = ""
    title: str = ""
    text: str = ""

    def __post_init__(self) -> None:
        if not (self.url.strip() or self.title.strip() or self.text.strip()):
            raise ValueError("a page signal needs a url, a title or some text")

    def to_dict(self) -> dict[str, str]:
        return {"url": self.url, "title": self.title, "text": self.text}

    @classmethod
    def from_dict(cls, payload: Any) -> PageSignal:
        if not isinstance(payload, dict):
            raise ValueError("a page signal must be an object")
        values = {key: payload.get(key, "") for key in ("url", "title", "text")}
        if any(not isinstance(value, str) for value in values.values()):
            raise ValueError("url, title and text must be strings")
        return cls(url=values["url"], title=values["title"], text=values["text"])


@dataclass(frozen=True)
class Rule:
    """One ordered marker: a state, the phrases that prove it, and where to look."""

    state: PageState
    phrases: tuple[str, ...]
    where: str
    reason: str

    def haystack(self, signal: PageSignal) -> str:
        if self.where == "url":
            return signal.url.lower()
        if self.where == "text":
            return f"{signal.title}\n{signal.text}".lower()
        return f"{signal.url}\n{signal.title}\n{signal.text}".lower()


#: Ordered from "stop now" to "normal". A challenge drawn over a logged-in page must win, so
#: the take-over rules come first and every rule is checked in order.
RULES: tuple[Rule, ...] = (
    Rule(
        PageState.ADDRESS_REFUSED,
        (
            "something is not right",
            "try using a different method to sign up",
            "different method to sign up",
        ),
        "text",
        "the platform refused this address or signup method; the run must stop",
    ),
    Rule(
        PageState.CHECKPOINT,
        (
            "verify your identity",
            "confirm your identity",
            "identity verification",
            "enter your phone number to continue",
            "we need to confirm it",
        ),
        "text",
        "an identity checkpoint is on screen",
    ),
    Rule(
        PageState.CHALLENGE,
        (
            "verify you are human",
            "confirm you are human",
            "confirm you're a human",
            "confirm you\u2019re a human",
            "you're a real person",
            "you\u2019re a real person",
            "confirm with face",
            "face liveness",
            "face_liveness",
            "not a robot",
            "unusual activity",
            "security challenge",
            "arkose",
            "captcha",
        ),
        "any",
        "a human challenge is on screen",
    ),
    Rule(
        PageState.RATE_LIMITED,
        (
            "rate limit",
            "too many requests",
            "try again later",
            "temporarily limited",
            "you are unable to",
        ),
        "any",
        "the site is rate-limiting this session",
    ),
    Rule(
        PageState.SUSPENDED,
        (
            "your account is suspended",
            "account is suspended",
            "account has been suspended",
            "account suspended",
        ),
        "text",
        "the account is suspended; the run must not report success",
    ),
    Rule(
        PageState.EMAIL_IN_USE,
        (
            "email is already in use",
            "email is already registered",
            "email address is already",
            "this email has already",
            "that email is taken",
            "email already taken",
        ),
        "text",
        "the platform says this address is already registered",
    ),
    Rule(
        PageState.VERIFY_CODE,
        (
            "we sent a security code",
            "security code",
            "verify_code",
            "verification code",
            "confirm your email",
            "we sent you a code",
            "enter the code",
            "check your email",
        ),
        "any",
        "a code is being requested or checked",
    ),
    Rule(
        PageState.BIRTHDAY_FORM,
        (
            "when's your birthday",
            "when\u2019s your birthday",
            "your birthday",
            "signup_dob",
        ),
        "any",
        "the birthday form is on screen",
    ),
    Rule(
        PageState.SIGNUP_FORM,
        (
            "set up your account",
            "create your account",
            "phone, email, or username",
            "date of birth",
            "sign up for",
            "privacy preferences",
            "let people find your account by your email",
            # X's 2026 onboarding entry (`/i/jf/onboarding/web?mode=signup`): the chooser above
            # the address field. These phrases do not appear on the sign-in page.
            "see what's happening",
            "select an option below",
            "continue with phone",
        ),
        "text",
        "the account creation form is on screen",
    ),
    Rule(
        PageState.PROFILE_FORM,
        (
            "set a profile picture",
            "edit profile",
            "add a profile photo",
            "add your bio",
            "profile picture",
            "upload_photo",
        ),
        "any",
        "the profile editor is on screen",
    ),
    Rule(
        PageState.NOTIFICATIONS_PROMPT,
        (
            "never miss a moment",
            "enable notifications",
            "enable_notifications",
        ),
        "any",
        "the notifications prompt is on screen",
    ),
    Rule(
        PageState.LOGIN_FORM,
        (
            "sign in to",
            "log in to",
            "forgot password",
            "enter your password",
            "confirm your account",
            "use password",
        ),
        "text",
        "a sign-in form is on screen",
    ),
    Rule(
        PageState.LOGGED_IN,
        ("/home", "/explore", "/notifications", "/messages"),
        "url",
        "the session is inside the signed-in app",
    ),
    Rule(
        PageState.LOGGED_IN,
        ("what is happening", "post something", "for you"),
        "text",
        "the signed-in home timeline is on screen",
    ),
    Rule(
        PageState.LOGGED_OUT,
        ("sign in", "log in", "create account", "happening now"),
        "text",
        "a public landing page is on screen",
    ),
)


@dataclass(frozen=True)
class Verdict:
    """What the page is, why, and whether the operator must step in."""

    state: PageState
    reason: str
    marker: str = ""
    where: str = ""

    @property
    def needs_takeover(self) -> bool:
        return self.state in TAKEOVER_STATES

    @property
    def is_unknown(self) -> bool:
        return self.state is PageState.UNKNOWN

    @property
    def stops(self) -> bool:
        """The walk must stop here instead of counting the run as a success."""
        return self.state in STOP_STATES

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "reason": self.reason,
            "marker": self.marker,
            "where": self.where,
            "takeover": self.needs_takeover,
            "stops": self.stops,
        }


def classify(signal: PageSignal) -> Verdict:
    """Name the page state. No rule matched is ``unknown``, never a guess."""
    for rule in RULES:
        haystack = rule.haystack(signal)
        for phrase in rule.phrases:
            if phrase in haystack:
                return Verdict(
                    state=rule.state,
                    reason=rule.reason,
                    marker=phrase,
                    where=rule.where,
                )
    return Verdict(
        state=PageState.UNKNOWN,
        reason="no known marker matched; the operator must look at the page",
    )


def render_verdict(verdict: Verdict) -> str:
    """One readable line, plus the take-over instruction when it applies."""
    line = f"{verdict.state.value}  {verdict.reason}"
    if verdict.marker:
        line += f'  (matched "{verdict.marker}" in {verdict.where})'
    if verdict.needs_takeover:
        line += "\ntake over: review the visible page; continue only after the block is clear"
    if verdict.stops:
        line += "\nstop: the run does not report success; review the account page before continuing"
    return line
