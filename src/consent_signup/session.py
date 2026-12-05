"""One run, one profile directory, one process - and nothing else touched.

The rule comes first because it is the rule the audited tools broke: **never stop a process this
module did not start**. One repository clears browsing data through the settings shadow DOM and
before every launch runs a system-wide browser kill, which also closes the operator's own windows
and every unsaved tab in them. That is not a shortcut worth having.

So this module:

* creates ``.runs/<run_id>/profile`` fresh, and refuses to reuse a directory that already holds a
  profile, because "reuse" is how one account's cookies end up in the next account's session;
* records the process it launched, and stops exactly that one, by object, never by name;
* tears down on normal exit, on exception and on Ctrl-C through a single code path (the context
  manager), so there is no second teardown to forget;
* removes the profile on reset and checks that it is gone, instead of assuming ``rmtree`` worked;
* keeps the profile only when the caller asks with ``keep_profile=True``, which is the debugging
  switch and a privacy decision, not a convenience.

A browser is not required to test any of it: the launcher is injected, so a fake process proves the
bookkeeping and the directory lifecycle. What a fake cannot prove is that a real browser writes no
cookie outside the profile - that belongs to the driver (#6, #14).
"""

from __future__ import annotations

import re
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

from .failures import lookup

#: Where run directories live unless the caller says otherwise.
DEFAULT_ROOT = Path(".runs")

#: The directory the browser gets as its user-data directory.
PROFILE_NAME = "profile"

#: How long a launched process gets to exit before it is killed.
STOP_TIMEOUT = 10.0

E_SESSION_EXISTS = "E-SESSION-EXISTS"
E_SESSION_BUSY = "E-SESSION-BUSY"

#: A run id is a directory name, so it may not escape the root.
RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class SessionError(RuntimeError):
    """A session refused to start or to reuse a directory. ``code`` is the taxonomy code."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = lookup(code).code


class Process(Protocol):
    """The little of ``subprocess.Popen`` this module needs, so a test can stand in."""

    pid: int

    def poll(self) -> int | None: ...

    def terminate(self) -> None: ...

    def kill(self) -> None: ...

    def wait(self, timeout: float | None = None) -> int: ...


def spawn(command: Sequence[str]) -> Process:
    """Start one process. The caller owns it; this module never finds a process by name."""
    return subprocess.Popen(list(command))  # noqa: S603 - the command is the caller's, not input


class Session:
    """The run directory, the profile inside it, and the one process that may use it."""

    def __init__(
        self,
        run_id: str,
        *,
        root: Path = DEFAULT_ROOT,
        keep_profile: bool = False,
        launcher: Any = spawn,
    ) -> None:
        if not RUN_ID.match(run_id) or ".." in run_id:
            raise ValueError(f"run id {run_id!r} is not a directory name")
        self.run_id = run_id
        self.root = Path(root)
        self.run_dir = self.root / run_id
        self.profile = self.run_dir / PROFILE_NAME
        self.keep_profile = keep_profile
        self._launcher = launcher
        self._process: Process | None = None

    # ---------------------------------------------------------------- lifecycle

    def open(self) -> Session:
        """Create the run directory and a fresh profile, or refuse to reuse one."""
        self.run_dir.mkdir(parents=True, exist_ok=True)
        if self.profile.exists() and any(self.profile.iterdir()):
            raise SessionError(
                f"{self.profile} already holds a browser profile; finish or reset that run first, "
                "or start a new run id",
                code=E_SESSION_EXISTS,
            )
        self.profile.mkdir(mode=0o700, exist_ok=True)
        return self

    def launch(self, command: Sequence[str]) -> int:
        """Start ``command`` and record it. Returns the pid, which is the only handle used later."""
        if self._process is not None and self._process.poll() is None:
            raise SessionError(
                f"run {self.run_id} already has a live process; stop it before starting another",
                code=E_SESSION_BUSY,
            )
        if not self.profile.is_dir():
            raise ValueError(
                f"{self.profile} is not there; open the session before launching a browser"
            )
        self._process = self._launcher(list(command))
        return self._process.pid

    @property
    def pid(self) -> int | None:
        return None if self._process is None else self._process.pid

    def stop(self) -> None:
        """Stop the process this session started, and only that one. Safe to call twice."""
        process, self._process = self._process, None
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=STOP_TIMEOUT)
            return
        except Exception:  # noqa: BLE001 - a fake may raise its own timeout type
            process.kill()
        process.wait(timeout=STOP_TIMEOUT)

    def reset(self) -> None:
        """Stop, remove the profile, and check that it is gone."""
        self.stop()
        if self.profile.exists():
            shutil.rmtree(self.profile)
        if self.profile.exists():  # pragma: no cover - rmtree either works or raises
            raise SessionError(
                f"{self.profile} is still there after a reset; delete it by hand before reusing "
                "the run id",
                code=E_SESSION_EXISTS,
            )

    def __enter__(self) -> Session:
        return self.open()

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.stop()
        if not self.keep_profile:
            self.reset()
