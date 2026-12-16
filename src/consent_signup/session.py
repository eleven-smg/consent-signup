"""One run, one profile directory, one process - and nothing else touched.

The rule comes first because it is the rule the audited tools broke: **never stop a process this
module did not start**. One repository clears browsing data through the settings shadow DOM and
before every launch runs a system-wide browser kill, which also closes the operator's own windows
and every unsaved tab in them. That is not a shortcut worth having.

So this module:

* creates ``.runs/<run_id>/profile`` fresh, and refuses to reuse a directory that already holds a
  profile, because "reuse" is how one account's cookies end up in the next account's session;
* records the process it launched, and stops exactly that one, by object, never by name;
* contains that process so it cannot outlive this one: a Windows job object that kills its members
  when the last handle closes, and on Linux a parent-death signal. Kill this process with Task
  Manager and the browser it started still goes with it;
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

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

from .failures import lookup

# Forward reference: Process is defined below
Launcher = Callable[[Sequence[str]], "Process"]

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
    """Start one process, contained so it cannot outlive this one.

    The caller owns it; this module never finds a process by name. Containment is the second half of
    "only stop what you started": if this process is killed in Task Manager or by ``kill -9``, the
    browser it launched must not keep running with a live signed-in profile.
    """
    argv = list(command)
    if os.name == "nt":
        process = subprocess.Popen(argv)  # noqa: S603 - the command is the caller's, not input
        # The handle is never closed on purpose: Windows closes it when this process ends, and the
        # job then kills its members. See _kill_on_close_job.
        _JOBS.append(_kill_on_close_job(process.pid))
        return process
    arm = _arm_parent_death()
    return subprocess.Popen(  # noqa: S603 - the command is the caller's, not input
        argv,
        start_new_session=True,
        preexec_fn=arm,
    )


#: Windows job handles, kept alive for as long as this process lives. Closing one would kill its
#: members early, which is not what ``stop()`` means; the interpreter's exit closes them.
_JOBS: list[object] = []

#: ``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`` and ``JobObjectExtendedLimitInformation``.
_KILL_ON_CLOSE = 0x2000
_EXTENDED_LIMIT_INFORMATION = 9


def _kill_on_close_job(pid: int) -> object | None:
    """Put ``pid`` in a Windows job that kills its members when the last handle closes.

    A browser started by a process that is then killed is otherwise an orphan: still signed in,
    still holding the profile, and no longer under the operator's control. A job object is the OS
    feature for exactly this, and it also covers every child the browser spawns. Returns ``None``
    when the job cannot be created, which is a real limitation rather than a silent success.
    """
    import ctypes
    from ctypes import wintypes

    class _IoCounters(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_ulonglong),
            ("WriteOperationCount", ctypes.c_ulonglong),
            ("OtherOperationCount", ctypes.c_ulonglong),
            ("ReadTransferCount", ctypes.c_ulonglong),
            ("WriteTransferCount", ctypes.c_ulonglong),
            ("OtherTransferCount", ctypes.c_ulonglong),
        ]

    class _BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BasicLimits),
            ("IoInfo", _IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    # Only reached when os.name == "nt"; the ignore is for the POSIX type checkers, not the runtime.
    # Only reached when os.name == "nt". ``getattr`` keeps POSIX type checkers honest: WinDLL simply
    # does not exist in their ctypes stubs.
    loader = getattr(ctypes, "WinDLL", None)
    if loader is None:  # pragma: no cover - a POSIX caller cannot reach this through spawn
        return None
    kernel32 = loader("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.LPVOID,
        wintypes.DWORD,
    ]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        return None
    limits = _ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = _KILL_ON_CLOSE
    if not kernel32.SetInformationJobObject(
        job, _EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), ctypes.sizeof(limits)
    ):
        kernel32.CloseHandle(job)
        return None
    # PROCESS_SET_QUOTA | PROCESS_TERMINATE is exactly what AssignProcessToJobObject asks for.
    target = kernel32.OpenProcess(0x0100 | 0x0001, False, pid)
    if not target:
        kernel32.CloseHandle(job)
        return None
    assigned = kernel32.AssignProcessToJobObject(job, target)
    kernel32.CloseHandle(target)
    if not assigned:
        kernel32.CloseHandle(job)
        return None
    handle: object = job
    return handle


def _arm_parent_death() -> Callable[[], None] | None:
    """A ``preexec_fn`` that makes the child die when this process does, where the kernel offers it.

    Linux has ``prctl(PR_SET_PDEATHSIG)``; macOS and the BSDs do not, so there the child is only in
    its own session and a hard kill of the parent can leave it running. That gap is documented
    rather than papered over.
    """
    if not sys.platform.startswith("linux"):
        return None
    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    prctl = libc.prctl
    prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    prctl.restype = ctypes.c_int

    def arm() -> None:
        # PR_SET_PDEATHSIG = 1, SIGKILL = 9. Runs in the child, before exec.
        prctl(1, 9, 0, 0, 0)

    return arm


class Session:
    """The run directory, the profile inside it, and the one process that may use it."""

    def __init__(
        self,
        run_id: str,
        *,
        root: Path = DEFAULT_ROOT,
        keep_profile: bool = False,
        launcher: Launcher = spawn,
    ) -> None:
        if not RUN_ID.match(run_id) or ".." in run_id:
            raise ValueError(f"run id {run_id!r} is not a directory name")
        self.run_id = run_id
        self.root = Path(root)
        self.run_dir = self.root / run_id
        self.profile = self.run_dir / PROFILE_NAME
        self.keep_profile = keep_profile
        self._launcher: Launcher = launcher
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
