"""Redaction for log records, checkpoints and exports.

The rule is simple: if a value could be replayed to gain access, it does not appear in output.
See ``SPEC.md`` section 6.

The patterns are deliberately blunt. A false positive costs a confusing log line; a false
negative costs an account.
"""

from __future__ import annotations

import logging
import re
from typing import Any

#: Replacement token. A single token, so redaction is idempotent.
MASK = "[redacted]"


def mask_address(address: str) -> str:
    """Keep the first character and the domain, mask the rest of the local part.

    Enough for an operator to recognise which address a run used; not enough to reconstruct it
    from a screenshot or a pasted report.
    """
    local, _, domain = address.partition("@")
    head = local[:1] or "x"
    return f"{head}{'*' * max(len(local) - 1, 1)}@{domain}"


_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    # Authorization headers, in any casing, with any scheme.
    (
        "authorization",
        re.compile(r"(?i)\b(authorization\s*:\s*)(bearer|basic|token)?\s*[A-Za-z0-9._~+/=-]{8,}"),
    ),
    # Cookie pairs that are credentials.
    (
        "cookie",
        re.compile(
            r"(?i)\b(auth_token|ct0|kdt|csrf_token|sessionid|session_id|sid)"
            r"(\s*[=:]\s*)([^;\s,}]{6,})"
        ),
    ),
    # API keys and tokens by well-known prefix.
    (
        "api-key",
        re.compile(
            r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat|sk|xox[baprs]|AKIA|ASIA|AIza)"
            r"[A-Za-z0-9_\-]{10,}\b"
        ),
    ),
    # Bearer-ish long opaque strings assigned to a sensitive name.
    (
        "secret-assignment",
        re.compile(
            r"(?i)\b([A-Za-z0-9_]*(?:password|passwd|pwd|secret|api[_-]?key|"
            r"access[_-]?token|refresh[_-]?token|auth[_-]?token))\b(\s*[=:]\s*)"
            r"[\"']?([^\s\"',;}]{4,})"
        ),
    ),
    # OTPs: 6 to 8 digits standing alone.
    ("otp", re.compile(r"(?<![\w.-])(\d{6,8})(?![\w.-])")),
    # Email addresses.
    (
        "email",
        re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
    ),
)


def redact(text: str) -> str:
    """Return ``text`` with credential-shaped substrings replaced by :data:`MASK`."""
    if not text:
        return text

    result = text

    for name, pattern in _PATTERNS:
        if name == "authorization":

            def repl_auth(match: re.Match[str]) -> str:
                scheme = f"{match.group(2)} " if match.group(2) else ""
                return f"{match.group(1)}{scheme}{MASK}"

            result = pattern.sub(repl_auth, result)
        elif name in {"cookie", "secret-assignment"}:
            result = pattern.sub(
                lambda m: f"{m.group(1)}{m.group(2)}{MASK}",  # noqa: B023
                result,
            )
        else:
            result = pattern.sub(MASK, result)

    # Collapse repeats so redaction is idempotent: "[redacted] [redacted]" is noise.
    result = re.sub(rf"(?:{re.escape(MASK)}\s*){{2,}}", MASK, result)
    return result


def redact_mapping(value: Any) -> Any:
    """Recursively redact strings inside dicts and lists, for JSON exports."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {key: redact_mapping(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_mapping(item) for item in value]
    return value


class RedactingFilter(logging.Filter):
    """Log filter that redacts the message and every string argument."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(str(record.msg))
        if isinstance(record.args, tuple):
            record.args = tuple(redact(str(arg)) for arg in record.args)
        elif isinstance(record.args, dict):
            record.args = {key: redact(str(value)) for key, value in record.args.items()}
        return True


def install(level: int = logging.INFO) -> logging.Logger:
    """Configure the package logger with :class:`RedactingFilter` attached to every handler."""
    logger = logging.getLogger("consent_signup")
    logger.setLevel(level)
    logger.handlers.clear()

    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    handler.addFilter(RedactingFilter())
    logger.addHandler(handler)
    logger.propagate = False
    return logger
