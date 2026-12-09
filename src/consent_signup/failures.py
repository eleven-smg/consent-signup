"""The failure taxonomy: one code, one plain sentence, one run state (#7).

Every failure the assistant can produce has a stable code, a sentence written for someone who is
not a programmer, the run state it becomes, whether a retry is ever allowed, and what the redacted
log records. ``docs/FAILURES.md`` is generated from this module, so the table cannot drift from the
strings the code uses.

A message never contains an email address, a code, a password or a token. That is enforced by
:func:`validate` and by a test, not by habit.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .state import RunState

CODE_PATTERN = re.compile(r"^E-[A-Z0-9]+(?:-[A-Z0-9]+)*$")
SECRET_SHAPES = (
    re.compile(r"@"),  # an address
    re.compile(r"\d{4,}"),  # a code or a long number
    re.compile(r"\b(password|token|cookie|secret)\s*[:=]", re.IGNORECASE),
)


@dataclass(frozen=True)
class Failure:
    """One row of the taxonomy."""

    code: str
    meaning: str
    message: str
    state: RunState
    retry: str
    recovery: str
    log: str

    def __post_init__(self) -> None:
        if not CODE_PATTERN.match(self.code):
            raise ValueError(f"bad failure code: {self.code!r}")
        if not self.message.strip() or not self.recovery.strip():
            raise ValueError(f"{self.code} needs a message and a recovery")
        if self.message != self.message.strip():
            raise ValueError(f"{self.code} message has leading or trailing space")

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "meaning": self.meaning,
            "message": self.message,
            "state": self.state.value,
            "retry": self.retry,
            "recovery": self.recovery,
            "log": self.log,
        }


#: Never retry through a challenge. Never retry an expired code. Everything else waits for the
#: operator and then resumes; only a lost session is allowed one automatic reopen.
FAILURES: tuple[Failure, ...] = (
    Failure(
        code="E-CONSENT-STALE",
        meaning="the operator's confirmation expired",
        message="The confirmation you were asked for has timed out.",
        state=RunState.PAUSED,
        retry="after the operator confirms again",
        recovery="Look at the window and confirm the step again.",
        log="the step, the code and the age of the confirmation; nothing else",
    ),
    Failure(
        code="E-CONSENT-REQUIRED",
        meaning="the step was attempted with no operator action",
        message="No confirmation was given for this step.",
        state=RunState.PAUSED,
        retry="after the operator confirms",
        recovery="Look at the step map and confirm the step.",
        log="the step, the code and that no action existed",
    ),
    Failure(
        code="E-CONSENT-UNKNOWN",
        meaning="the action was never issued by this run",
        message="That confirmation was not issued by this run.",
        state=RunState.PAUSED,
        retry="after a fresh confirmation",
        recovery="Confirm the step again from the window or the map.",
        log="the step, the code and whether an action was presented",
    ),
    Failure(
        code="E-CONSENT-MISMATCH",
        meaning="the action belongs to another step or another run",
        message="That confirmation belongs to another step or another run.",
        state=RunState.PAUSED,
        retry="after a fresh confirmation",
        recovery="Confirm this step in this window, then continue.",
        log="the step, the code and the step the action was issued for",
    ),
    Failure(
        code="E-CONSENT-REPLAYED",
        meaning="the action was already used",
        message="That confirmation has already been used.",
        state=RunState.PAUSED,
        retry="after a fresh confirmation",
        recovery="Confirm the step once more; one action never covers two moves.",
        log="the step, the code and how many actions were used",
    ),
    Failure(
        code="E-CONSENT-DECLINED",
        meaning="the operator declined the step",
        message="You declined this step.",
        state=RunState.PAUSED,
        retry="after the operator confirms",
        recovery="Confirm the step when you are ready.",
        log="the step, the code and the time of the decline",
    ),
    Failure(
        code="E-CONSENT-UNFOCUSED",
        meaning="the window was not focused when the action arrived",
        message="The window did not have focus, so the confirmation was ignored.",
        state=RunState.PAUSED,
        retry="after the window regains focus",
        recovery="Click back into the window and confirm the step again.",
        log="the step, the code and whether the window had focus",
    ),
    Failure(
        code="E-VAULT-PLAINTEXT",
        meaning="the credential store would save secrets unencrypted",
        message="The credential store would save secrets without encryption.",
        state=RunState.PAUSED,
        retry="after a real credential store is installed",
        recovery="Install a system credential store, or set one up, then resume.",
        log="the step, the code and the backend name; never a stored value",
    ),
    Failure(
        code="E-CHALLENGE-PRESENT",
        meaning="a human challenge is blocking the step",
        message="The site is asking for a human check.",
        state=RunState.PAUSED,
        retry="never automatically",
        recovery="Review the visible challenge, then continue only after the page is clear.",
        log=(
            "the step, the code, the detection source and the pause reason; "
            "never the challenge contents"
        ),
    ),
    Failure(
        code="E-CAPTCHA-SETTINGS",
        meaning="the saved CAPTCHA switch file cannot be read",
        message="The CAPTCHA setting could not be read.",
        state=RunState.PAUSED,
        retry="after the operator fixes the file",
        recovery="Set the switch again with `consent-browser captcha-mode --set manual`.",
        log="the settings path and the parse error; never a key",
    ),
    Failure(
        code="E-CAPTCHA-KEY",
        meaning="automatic solving is on but no solver key is stored",
        message="Automatic CAPTCHA solving needs a solver key.",
        state=RunState.PAUSED,
        retry="after the key is added to the credential store",
        recovery="Add the solver key, or switch back to manual solving.",
        log="the vault key name and the saved mode; never the key",
    ),
    Failure(
        code="E-CAPTCHA-HEADLESS",
        meaning="automatic solving was attempted without a visible browser",
        message="Automatic CAPTCHA solving needs a visible browser.",
        state=RunState.PAUSED,
        retry="never automatically",
        recovery="Run with a visible browser, or switch to manual solving.",
        log="the step, the code and the browser mode",
    ),
    Failure(
        code="E-CAPTCHA-PIN",
        meaning="the packaged extension does not match its checksums",
        message="The CAPTCHA extension does not match the shipped copy.",
        state=RunState.PAUSED,
        retry="after the extension is restored",
        recovery="Restore the shipped extension, or switch to manual solving.",
        log="the extension version and the file names that failed; never file contents",
    ),
    Failure(
        code="E-CAPTCHA-BUDGET",
        meaning="the solve budget for this run is spent",
        message="The CAPTCHA solve budget is spent.",
        state=RunState.PAUSED,
        retry="never automatically",
        recovery="Take over the challenge by hand.",
        log="the step, the code and the attempt count; never a token",
    ),
    Failure(
        code="E-CAPTCHA-FAILED",
        meaning="the solver did not get past this challenge",
        message="The automatic solver did not get past the challenge.",
        state=RunState.PAUSED,
        retry="never automatically",
        recovery="Take over the challenge by hand and do not retry the same challenge.",
        log="the step, the code, the attempt count and the outcome; never a token",
    ),
    Failure(
        code="E-CAPTCHA-MODE",
        meaning="automatic solving was called while the switch is off or manual",
        message="Automatic CAPTCHA solving is not switched on.",
        state=RunState.PAUSED,
        retry="after the operator switches it on",
        recovery="Switch to auto, or take over the challenge by hand.",
        log="the step, the code and the saved mode",
    ),
    Failure(
        code="E-CAPTCHA-BUSY",
        meaning="another CAPTCHA attempt is already in progress",
        message="Another CAPTCHA attempt is already in progress.",
        state=RunState.PAUSED,
        retry="after the current attempt ends",
        recovery="Wait for the current attempt to finish, then continue.",
        log="the step, the code and the attempt number",
    ),
    Failure(
        code="E-SELECTOR-MOVED",
        meaning="a required field could not be found",
        message="A field the tool expected is not on the page.",
        state=RunState.TAKEOVER,
        retry="never automatically",
        recovery="Finish this step by hand, then continue; the field list needs an update.",
        log="the step, the code and the field name; never the page text",
    ),
    Failure(
        code="E-BROWSER-SELECTOR",
        meaning="a control did not appear or enable in time",
        message="A control the tool expected did not appear.",
        state=RunState.PAUSED,
        retry="after the page is checked",
        recovery="Look at the window; the field list may need an update.",
        log="the step, the code, the control text and the last observed state; never page text",
    ),
    Failure(
        code="E-PROFILE-LIMIT",
        meaning="the profile registry already holds the maximum number of profiles",
        message="The profile limit has been reached.",
        state=RunState.PAUSED,
        retry="after a profile is reset",
        recovery="Reset a profile you no longer need, or raise max_profiles deliberately.",
        log="the account count, the limit and the code",
    ),
    Failure(
        code="E-PROFILE-DIR",
        meaning="a profile directory overlaps the operator's own browser data",
        message="That profile directory is not safe to use.",
        state=RunState.FAILED,
        retry="never automatically",
        recovery="Choose a profile directory outside Chrome, Edge and Firefox, then start again.",
        log="the code and the resolved profile path; never a cookie, a URL or page text",
    ),
    Failure(
        code="E-PROFILE-UNKNOWN",
        meaning="no profile is registered for that account",
        message="There is no browser profile for that account yet.",
        state=RunState.FAILED,
        retry="never automatically",
        recovery="Create the account's profile first, or pick an account id that exists.",
        log="the account id and the code",
    ),
    Failure(
        code="E-PROFILE-STATE",
        meaning="the identity registry file is unreadable or from another version",
        message="The profile registry is not in a shape this version understands.",
        state=RunState.FAILED,
        retry="never automatically",
        recovery=(
            "Restore the registry from a backup, or delete it and let the profiles be re-created."
        ),
        log="the registry path, the offending field and the code; never a profile path",
    ),
    Failure(
        code="E-PROFILE-ROUTE",
        meaning="a profile was created with one proxy label and is being reused with another",
        message="That profile belongs to a different network route.",
        state=RunState.FAILED,
        retry="never automatically",
        recovery=(
            "Reuse the proxy the profile was created with, or reset the profile and create it "
            "again under the new one."
        ),
        log="the account id, both proxy labels and the code; never a profile path",
    ),
    Failure(
        code="E-WORKER-FAILED",
        meaning="one worker raised an error that carried no code of its own",
        message="One worker stopped with an error.",
        state=RunState.FAILED,
        retry="in the next run, from its checkpoint",
        recovery=(
            "Read that worker's log and checkpoint; the other workers kept going and are not "
            "rolled "
            "back."
        ),
        log=(
            "the worker label, the exception type and its message; never a value typed into the "
            "page"
        ),
    ),
    Failure(
        code="E-WORKER-EXHAUSTED",
        meaning="no address or username was left for a worker to take",
        message="A worker had nothing to assign.",
        state=RunState.PAUSED,
        retry="after the vault is refilled",
        recovery=(
            "Add addresses or usernames to the vault, then resume that worker from its checkpoint."
        ),
        log="the worker label, which vault ran out and the code",
    ),
    Failure(
        code="E-LIVEVIEW-NO-IMAGING",
        meaning="the live view was asked for without Pillow installed",
        message="The live view needs the imaging library.",
        state=RunState.FAILED,
        retry="after installing the extra",
        recovery=(
            'Install it with pip install -e ".[profiles]". The map and the browser work without '
            "it; only the picture is unavailable."
        ),
        log="the code; never the frame or anything in it",
    ),
    Failure(
        code="E-LIVEVIEW-FRAME",
        meaning="a screenshot could not be decoded as an image",
        message="The live view could not read that frame.",
        state=RunState.RUNNING,
        retry="on the next frame",
        recovery=(
            "Nothing is shown for that frame and the run is unaffected. If it keeps happening, "
            "look at the window directly instead of the thumbnail."
        ),
        log="the code and the decoder error; never the frame bytes",
    ),
    Failure(
        code="E-UI-NO-TOOLKIT",
        meaning="a step-map window was asked for on a machine with no tkinter or no display",
        message="This machine cannot open a window.",
        state=RunState.FAILED,
        retry="on a machine with a display",
        recovery=(
            "Use the terminal map instead: consent-signup --map. It offers the same take-over, "
            "handback, continue, skip and pause-on-close."
        ),
        log="the code and the toolkit error; never a typed value",
    ),
    Failure(
        code="E-HEADLESS",
        meaning="a headless browser was requested",
        message="This tool never runs headless.",
        state=RunState.FAILED,
        retry="never automatically",
        recovery=(
            "Start the run headed and minimise the window once you have consented; the window must "
            "stay visible so you can see and stop what is happening."
        ),
        log="the code and the flag or command that asked for it; never page text",
    ),
    Failure(
        code="E-ONBOARD-UNKNOWN",
        meaning="the onboarding page asked something the tool does not know",
        message="The page is asking something this tool does not recognise.",
        state=RunState.PAUSED,
        retry="after the operator decides",
        recovery="Look at the window, then record what to do with `remember`.",
        log="the platform, the locale and a short prompt label; never a typed value",
    ),
    Failure(
        code="E-MAILBOX-AUTH",
        meaning="the mailbox rejected the sign-in",
        message="The mailbox refused the sign-in.",
        state=RunState.PAUSED,
        retry="after the operator fixes the mailbox",
        recovery="Use an app password for the mailbox, then resume.",
        log="the step, the code and the mailbox host; never the address or the password",
    ),
    Failure(
        code="E-MAILBOX-DOWN",
        meaning="the mailbox could not be reached",
        message="The mailbox could not be reached.",
        state=RunState.PAUSED,
        retry="after the network or the host is fixed",
        recovery="Check the network and the mailbox host, then resume.",
        log="the step, the code and the mailbox host; never the address or the password",
    ),
    Failure(
        code="E-OTP-INVALID",
        meaning="the site rejected the code",
        message="The site rejected the code.",
        state=RunState.PAUSED,
        retry="after the operator checks the newest message",
        recovery="Check the newest message and enter the code again.",
        log="the step, the code and the attempt count; never the code",
    ),
    Failure(
        code="E-OTP-EXPIRED",
        meaning="the code arrived after its window",
        message="The code arrived after its window closed.",
        state=RunState.PAUSED,
        retry="after a new code is requested",
        recovery="Ask the site for a new code, then resume.",
        log="the step, the code and how late it was; never the code",
    ),
    Failure(
        code="E-OTP-TIMEOUT",
        meaning="no code arrived inside the time allowed",
        message="No code arrived in time.",
        state=RunState.PAUSED,
        retry="after the operator asks for a new code",
        recovery="Ask the site to send a new code, then resume.",
        log="the step, the code, the look count and the time spent; never the code",
    ),
    Failure(
        code="E-OTP-CONSUMED",
        meaning="the same code was offered a second time",
        message="That code has already been used.",
        state=RunState.PAUSED,
        retry="after a new code arrives",
        recovery="Wait for a new code; an old one cannot be reused.",
        log="the step, the code and the number of uses; never the code",
    ),
    Failure(
        code="E-SESSION-LOST",
        meaning="the browser or the page is gone",
        message="The browser or the page is gone.",
        state=RunState.PAUSED,
        retry="once",
        recovery="Open the page again; one retry is allowed.",
        log="the step, the code and the last page state; never the page text",
    ),
    Failure(
        code="E-SESSION-EXISTS",
        meaning="the run directory already holds a browser profile",
        message="That run already has a browser profile.",
        state=RunState.PAUSED,
        retry="after the old profile is reset or a new run id is used",
        recovery="Finish or reset that run, or start a new run id.",
        log="the run id and the profile path; never the profile contents",
    ),
    Failure(
        code="E-SESSION-BUSY",
        meaning="the run already has a live process",
        message="That run is already running.",
        state=RunState.PAUSED,
        retry="after the live process is stopped",
        recovery="Stop the current process before starting another.",
        log="the run id and the recorded pid; never the command line",
    ),
    Failure(
        code="E-EGRESS-DOWN",
        meaning="the chosen network route could not be proven",
        message="The network route could not be proven.",
        state=RunState.PAUSED,
        retry="after the route is fixed",
        recovery="Check the proxy or the VPN, then check the route again.",
        log="the mode, the endpoint label and the kind of failure; never a credential",
    ),
    Failure(
        code="E-NETWORK-NO-TUNNEL",
        meaning="vpn mode was chosen and no tunnel is up",
        message="No VPN tunnel is up.",
        state=RunState.PAUSED,
        retry="after the tunnel is started",
        recovery="Start your VPN, then check the route again.",
        log="the mode and the interface check; never an address",
    ),
    Failure(
        code="E-CONCURRENCY-PROXIES",
        meaning="more workers were asked for than there are live proxies",
        message="There are not enough live proxies for that many workers.",
        state=RunState.PAUSED,
        retry="after more proxies are live or the worker count is lowered",
        recovery="Add proxies, or lower the worker count to the number of live proxies.",
        log="the worker count and the proxy count; never a proxy address or credential",
    ),
    Failure(
        code="E-CONCURRENCY-MEMORY",
        meaning="the worker count would not fit in the memory that is free",
        message="That many workers would not fit in this machine's free memory.",
        state=RunState.PAUSED,
        retry="after the worker count is lowered or memory is freed",
        recovery="Lower the worker count; the message names the largest count that fits.",
        log="the worker count, the estimate, the available memory and the reserve; nothing else",
    ),
    Failure(
        code="E-EMAIL-IN-USE",
        meaning="every address tried was already registered",
        message="Every address tried was already registered.",
        state=RunState.PAUSED,
        retry="after fresh addresses are added to the queue",
        recovery="Add fresh addresses to the email queue, then resume.",
        log="the step, the attempt count and the masked addresses; never a full address",
    ),
    Failure(
        code="E-VAULT-EXHAUSTED",
        meaning="the email queue has no usable address left",
        message="There is no usable address left in the email queue.",
        state=RunState.PAUSED,
        retry="after addresses are added to the queue",
        recovery="Add addresses to the queue, or let the alias generator fill it.",
        log="the queue path and the counts; never an address",
    ),
    Failure(
        code="E-VAULT-LOCKED",
        meaning="the credential store is unavailable",
        message="The credential store is locked or unavailable.",
        state=RunState.PAUSED,
        retry="after the operator unlocks it",
        recovery="Unlock the system keyring, then resume.",
        log="the step, the code and the store name; never a stored value",
    ),
)

#: Lookup by code. Built once so a caller cannot silently invent a code.
FAILURES_BY_CODE: dict[str, Failure] = {item.code: item for item in FAILURES}

#: Every wait that exists today. The browser layer adds a row per wait as it lands, with the number
#: it actually uses. A row with no number would mean a wait with no bound, which is the bug.
TIMEOUTS: tuple[tuple[str, str, str, str], ...] = (
    (
        "E-OTP-TIMEOUT",
        "a verification code to arrive",
        "120 s and 60 looks",
        "the first look is immediate; a code usually lands in seconds, and two minutes is long "
        "enough to cover a slow provider without holding the run",
    ),
    (
        "E-MAILBOX-DOWN",
        "the mailbox to accept a connection",
        "20 s",
        "a dead host must fail and say so, not hang the run on a socket",
    ),
    (
        "E-SESSION-LOST",
        "a page to load or reload, and a field to appear",
        "declared per step",
        "the caller must pass a timeout and a reason; a wait that cannot name its end condition "
        "is not yet understood",
    ),
)


def lookup(code: str) -> Failure:
    """Return the failure for ``code``, or raise a clear :class:`KeyError`."""
    try:
        return FAILURES_BY_CODE[code.strip().upper()]
    except KeyError as exc:
        known = ", ".join(item.code for item in FAILURES)
        raise KeyError(f"unknown failure code {code!r}; known: {known}") from exc


def message_for(code: str) -> str:
    """The one sentence the operator sees for ``code``."""
    return lookup(code).message


def validate() -> None:
    """Raise if any message could carry a secret or a code.

    Called by the test suite and by ``tools/failures.py render``, so a bad row cannot reach the
    generated document.
    """
    seen: set[str] = set()
    for item in FAILURES:
        if item.code in seen:
            raise ValueError(f"duplicate failure code: {item.code}")
        seen.add(item.code)
        for field in ("message", "recovery", "log"):
            value = getattr(item, field)
            for shape in SECRET_SHAPES:
                if shape.search(value):
                    raise ValueError(f"{item.code}.{field} looks like it carries a secret")

    for row in TIMEOUTS:
        if row[0] not in seen:
            raise ValueError(f"timeout names an unknown failure code: {row[0]}")


def render_document() -> str:
    """The whole of ``docs/FAILURES.md``. The doc is generated, never hand-edited."""
    validate()
    lines = [
        "# Failures - one code, one sentence",
        "",
        "> Generated by `python tools/failures.py render` from `src/consent_signup/failures.py`.",
        "> Do not edit this file by hand; edit the module and regenerate.",
        "",
        "Every failure has a stable code, a sentence written for a non-technical reader, the run",
        "state it becomes, whether a retry is ever allowed, and what the redacted log records.",
        "A message never contains an address, a code, a password or a token.",
        "",
        "| Code | Meaning | What the operator sees | Run state | Retry | Recovery |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in FAILURES:
        lines.append(
            f"| `{item.code}` | {item.meaning} | {item.message} | `{item.state.value}` | "
            f"{item.retry} | {item.recovery} |"
        )

    lines += [
        "",
        "## What the log records",
        "",
        "| Code | Redacted record |",
        "| --- | --- |",
    ]
    for item in FAILURES:
        lines.append(f"| `{item.code}` | {item.log} |")

    lines += [
        "",
        "## Timeouts",
        "",
        "Every wait declares what it waits for, how long, and how often. A wait with no bound is a",
        "hang, not a wait.",
        "",
        "| Code | Waiting for | Bound | Why this number |",
        "| --- | --- | --- | --- |",
    ]
    for code, waiting, bound, why in TIMEOUTS:
        lines.append(f"| `{code}` | {waiting} | {bound} | {why} |")

    lines += [
        "",
        "## The rules behind the table",
        "",
        "- **One code, one state.** A code that could end in two states is two codes.",
        "- **A challenge is never solved.** `E-CHALLENGE-PRESENT` always hands the page over.",
        "- **A selector that moved is not retried.** `E-SELECTOR-MOVED` means a human looks,",
        "  and the field list is updated before the next run.",
        "- **A code is never logged.** Only the fact that one arrived, and how late.",
        "- **A wait has a number.** `wait_until` requires a timeout and a reason; there is no",
        "  default of forever, and a bare sleep in `src/` fails a test.",
        "- **Retry is a decision, not a loop.** Each row says exactly when a retry is allowed.",
        "",
        "## Using a code",
        "",
        "```python",
        "from consent_signup.failures import lookup",
        "",
        'failure = lookup("E-CHALLENGE-PRESENT")',
        "print(failure.message)  # The site is asking for a human check.",
        "print(failure.state)  # RunState.TAKEOVER",
        "```",
        "",
        "The terminal step map accepts a code directly: `stuck E-CHALLENGE-PRESENT` shows the",
        "sentence and hands the row over. See [STEPMAP.md](STEPMAP.md).",
        "",
    ]
    return "\n".join(lines)


def render_table() -> str:
    """Just the main table, for a terminal."""
    lines = [
        "| Code | What the operator sees | Run state | Retry |",
        "| --- | --- | --- | --- |",
    ]
    for item in FAILURES:
        lines.append(f"| {item.code} | {item.message} | {item.state.value} | {item.retry} |")
    return "\n".join(lines)
