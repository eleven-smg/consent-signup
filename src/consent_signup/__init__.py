"""consent-signup — a visible, user-authorized signup assistant.

The package is deliberately small: a state machine, a redacting log filter and a CLI.
Browser work arrives only after the M1 specification issues are closed.
"""

from __future__ import annotations

from .redact import redact
from .state import STEPS, Run, RunState, TransitionError

__all__ = ["STEPS", "Run", "RunState", "TransitionError", "redact"]
__version__ = "0.1.0"
