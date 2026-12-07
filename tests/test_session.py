from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from consent_signup.cli import main
from consent_signup.failures import lookup
from consent_signup.session import (
    E_SESSION_BUSY,
    E_SESSION_EXISTS,
    Session,
    SessionError,
    spawn,
)

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src"


class FakeProcess:
    """A process that records what was done to it. Nothing is started."""

    def __init__(self, pid: int = 4242, *, stubborn: bool = False) -> None:
        self.pid = pid
        self.stubborn = stubborn
        self.exit_code: int | None = None
        self.terminated = 0
        self.killed = 0
        self.waits: list[float | None] = []

    def poll(self) -> int | None:
        return self.exit_code

    def terminate(self) -> None:
        self.terminated += 1
        if not self.stubborn:
            self.exit_code = 0

    def kill(self) -> None:
        self.killed += 1
        self.exit_code = -9

    def wait(self, timeout: float | None = None) -> int:
        self.waits.append(timeout)
        if self.exit_code is None:
            raise subprocess.TimeoutExpired("fake", timeout or 0)
        return self.exit_code


class Launcher:
    def __init__(self, *processes: FakeProcess) -> None:
        self.processes = list(processes)
        self.commands: list[list[str]] = []

    def __call__(self, command: list[str]) -> FakeProcess:
        self.commands.append(command)
        return self.processes[len(self.commands) - 1]


# ---------------------------------------------------------------- the directory


def test_open_creates_a_run_directory_and_an_empty_profile(tmp_path: Path) -> None:
    with Session("run-1", root=tmp_path) as session:
        assert session.run_dir == tmp_path / "run-1"
        assert session.profile.is_dir()
        assert list(session.profile.iterdir()) == []
    assert not session.profile.exists()


@pytest.mark.skipif(os.name == "nt", reason="Windows has no POSIX permission bits")
def test_the_profile_is_private_to_the_operator(tmp_path: Path) -> None:
    with Session("run-1", root=tmp_path) as session:
        assert session.profile.stat().st_mode & 0o777 == 0o700


def test_a_run_id_cannot_escape_the_runs_directory(tmp_path: Path) -> None:
    for bad in ("../escape", "a/b", "..", "", ".hidden", "with space"):
        with pytest.raises(ValueError):
            Session(bad, root=tmp_path)


def test_two_runs_get_two_directories(tmp_path: Path) -> None:
    with Session("run-1", root=tmp_path) as first, Session("run-2", root=tmp_path) as second:
        assert first.profile != second.profile
        first.profile.joinpath("Cookies").write_text("a", encoding="utf-8")
        assert list(second.profile.iterdir()) == []


def test_a_second_run_cannot_see_the_first_run_cookies(tmp_path: Path) -> None:
    with Session("run-1", root=tmp_path) as first:
        first.profile.joinpath("Cookies").write_text("session=secret", encoding="utf-8")
    assert not first.profile.exists()

    with Session("run-1", root=tmp_path) as second:
        assert list(second.profile.iterdir()) == []


def test_a_leftover_profile_is_refused_instead_of_reused(tmp_path: Path) -> None:
    leftover = tmp_path / "run-1" / "profile"
    leftover.mkdir(parents=True)
    leftover.joinpath("Cookies").write_text("session=secret", encoding="utf-8")

    session = Session("run-1", root=tmp_path)
    with pytest.raises(SessionError) as caught:
        session.open()
    assert caught.value.code == E_SESSION_EXISTS
    assert "start a new run id" in str(caught.value)
    assert leftover.exists(), "a refusal must not delete what it refused to touch"


def test_an_empty_leftover_profile_is_reused(tmp_path: Path) -> None:
    (tmp_path / "run-1" / "profile").mkdir(parents=True)
    with Session("run-1", root=tmp_path) as session:
        assert session.profile.is_dir()


def test_reset_removes_the_profile_and_checks_its_absence(tmp_path: Path) -> None:
    session = Session("run-1", root=tmp_path).open()
    session.profile.joinpath("History").write_text("a", encoding="utf-8")
    session.reset()
    assert not session.profile.exists()


# ---------------------------------------------------------------- the process


def test_launch_records_the_pid_and_passes_the_command_through(tmp_path: Path) -> None:
    fake = FakeProcess(pid=999)
    launcher = Launcher(fake)
    with Session("run-1", root=tmp_path, launcher=launcher) as session:
        pid = session.launch(["browser", "--user-data-dir", str(session.profile)])
        assert pid == 999
        assert session.pid == 999
        assert launcher.commands == [["browser", "--user-data-dir", str(session.profile)]]


def test_a_second_launch_while_live_is_refused(tmp_path: Path) -> None:
    fake = FakeProcess()
    launcher = Launcher(fake, FakeProcess(pid=2))
    with Session("run-1", root=tmp_path, launcher=launcher) as session:
        session.launch(["browser"])
        with pytest.raises(SessionError) as caught:
            session.launch(["browser"])
    assert caught.value.code == E_SESSION_BUSY
    assert len(launcher.commands) == 1


def test_a_new_launch_is_allowed_after_the_first_one_exited(tmp_path: Path) -> None:
    first = FakeProcess(pid=1)
    second = FakeProcess(pid=2)
    launcher = Launcher(first, second)
    with Session("run-1", root=tmp_path, launcher=launcher) as session:
        session.launch(["browser"])
        first.exit_code = 0
        assert session.launch(["browser"]) == 2


def test_launch_without_open_is_a_programming_error(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="open the session"):
        Session("run-1", root=tmp_path).launch(["browser"])


def test_stop_terminates_only_the_recorded_process(tmp_path: Path) -> None:
    fake = FakeProcess()
    other = FakeProcess(pid=7777)
    with Session("run-1", root=tmp_path, launcher=Launcher(fake)) as session:
        session.launch(["browser"])
        session.stop()
    assert fake.terminated == 1
    assert fake.killed == 0
    assert other.terminated == 0
    assert other.killed == 0


def test_stop_is_safe_twice_and_after_the_process_exited(tmp_path: Path) -> None:
    fake = FakeProcess()
    session = Session("run-1", root=tmp_path, launcher=Launcher(fake)).open()
    session.launch(["browser"])
    fake.exit_code = 0
    session.stop()
    session.stop()
    assert fake.terminated == 0


def test_a_process_that_ignores_terminate_is_killed(tmp_path: Path) -> None:
    fake = FakeProcess(stubborn=True)
    with Session("run-1", root=tmp_path, launcher=Launcher(fake)) as session:
        session.launch(["browser"])
    assert fake.terminated == 1
    assert fake.killed == 1
    assert fake.exit_code == -9


def test_the_spawned_process_is_a_real_popen() -> None:
    process = spawn([sys.executable, "-c", "pass"])
    assert process.pid > 0
    assert process.wait(timeout=10) == 0


# ---------------------------------------------------------------- containment


def _alive(pid: int) -> bool:
    """Whether ``pid`` is still running, without sending it a signal."""
    if os.name == "nt":  # pragma: no cover - exercised on the Windows path of the suite
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return False
        try:
            return kernel32.WaitForSingleObject(handle, 0) == 0x102  # WAIT_TIMEOUT
        finally:
            kernel32.CloseHandle(handle)
    # A killed child can stay behind as a zombie until something reaps it (a container's PID 1
    # often does not). A zombie is dead, not an orphan browser still running.
    stat = Path(f"/proc/{pid}/stat")
    try:
        content = stat.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        content = ""
    if content:
        # The state letter follows the closing paren, because the command name may hold spaces.
        state = content.rsplit(")", 1)[-1].strip()[:1]
        if state in {"Z", "X", "x"}:
            return False
    try:
        os.kill(pid, 0)
    except OSError:  # pragma: no cover - the POSIX half, exercised in CI
        return False
    return True


def _wait_for_death(pid: int, *, seconds: float = 20.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if not _alive(pid):
            return True
        time.sleep(0.1)
    return not _alive(pid)


def test_stop_leaves_no_child_behind() -> None:
    """The normal path: the recorded process is gone before the session returns."""
    session = Session("run-1")
    with session:
        pid = session.launch([sys.executable, "-c", "import time; time.sleep(120)"])
        assert _alive(pid)
        session.stop()
        assert _wait_for_death(pid)


def test_a_hard_kill_of_this_process_still_ends_the_child(tmp_path: Path) -> None:
    """The row #16 was missing: kill the run, and the browser it started must not outlive it.

    A helper process stands in for ``consent-signup``: it launches a child through the same
    ``spawn`` the tool uses, prints the child's pid, then waits. The test kills the helper the way
    Task Manager or ``kill -9`` would, and the child must be gone on its own.
    """
    helper = tmp_path / "launcher.py"
    helper.write_text(
        "import sys, time\n"
        "from consent_signup.session import spawn\n"
        "\n"
        "child = spawn([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
        "print(child.pid, flush=True)\n"
        "time.sleep(120)\n",
        encoding="utf-8",
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(SRC), env.get("PYTHONPATH", "")]))
    launch = subprocess.Popen(
        [sys.executable, str(helper)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        cwd=str(REPO),
    )
    try:
        assert launch.stdout is not None
        line = launch.stdout.readline().strip()
        grandchild = int(line)
        assert _alive(grandchild), "the helper did not start its child"

        launch.kill()
        launch.wait(timeout=20)

        assert _wait_for_death(grandchild), f"pid {grandchild} outlived the process that started it"
    finally:
        if launch.poll() is None:  # pragma: no cover - only if the test itself failed
            launch.kill()
            launch.wait(timeout=20)


def test_containment_is_reported_as_unavailable_rather_than_faked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A platform without a containment primitive returns ``None``; it does not pretend."""
    from consent_signup import session as module

    if os.name != "nt":
        assert module._arm_parent_death() is None or sys.platform.startswith("linux")
    else:  # pragma: no cover - Windows branch
        assert module._arm_parent_death() is None


# ---------------------------------------------------------------- teardown


def test_teardown_on_normal_exit_stops_and_removes(tmp_path: Path) -> None:
    fake = FakeProcess()
    with Session("run-1", root=tmp_path, launcher=Launcher(fake)) as session:
        session.launch(["browser"])
        session.profile.joinpath("Cookies").write_text("a", encoding="utf-8")
    assert fake.terminated == 1
    assert not session.profile.exists()


def test_teardown_on_an_exception_stops_and_removes(tmp_path: Path) -> None:
    fake = FakeProcess()
    session: Session | None = None
    with (
        pytest.raises(RuntimeError),
        Session("run-1", root=tmp_path, launcher=Launcher(fake)) as opened,
    ):
        session = opened
        opened.launch(["browser"])
        opened.profile.joinpath("Cookies").write_text("a", encoding="utf-8")
        raise RuntimeError("the step failed")
    assert fake.terminated == 1
    assert session is not None
    assert not session.profile.exists()


def test_teardown_on_ctrl_c_stops_and_removes(tmp_path: Path) -> None:
    fake = FakeProcess()
    session: Session | None = None
    with (
        pytest.raises(KeyboardInterrupt),
        Session("run-1", root=tmp_path, launcher=Launcher(fake)) as opened,
    ):
        session = opened
        opened.launch(["browser"])
        opened.profile.joinpath("Cookies").write_text("a", encoding="utf-8")
        raise KeyboardInterrupt
    assert fake.terminated == 1
    assert session is not None
    assert not session.profile.exists()


def test_keep_profile_leaves_the_directory_but_still_stops_the_process(tmp_path: Path) -> None:
    fake = FakeProcess()
    with Session("run-1", root=tmp_path, keep_profile=True, launcher=Launcher(fake)) as session:
        session.launch(["browser"])
        session.profile.joinpath("Cookies").write_text("a", encoding="utf-8")
    assert fake.terminated == 1
    assert session.profile.joinpath("Cookies").exists()


def test_every_session_code_exists_in_the_taxonomy() -> None:
    assert lookup(E_SESSION_EXISTS).code == E_SESSION_EXISTS
    assert lookup(E_SESSION_BUSY).code == E_SESSION_BUSY


# ---------------------------------------------------------------- the static rule


def test_no_source_file_stops_a_process_by_name() -> None:
    """Only stop what you started. A system-wide kill is the audited tools' bug."""
    pattern = re.compile(r"\b(taskkill|pkill|killall)\b", re.IGNORECASE)
    offenders: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{path.relative_to(REPO)}:{number}: {line.strip()}")
    assert offenders == []


def test_the_scan_would_catch_a_planted_kill(tmp_path: Path) -> None:
    planted = tmp_path / "planted.py"
    planted.write_text(
        'subprocess.run(["taskkill", "/F", "/IM", "chrome.exe"])\n', encoding="utf-8"
    )
    pattern = re.compile(r"\b(taskkill|pkill|killall)\b", re.IGNORECASE)
    assert any(pattern.search(line) for line in planted.read_text(encoding="utf-8").splitlines())


# ---------------------------------------------------------------- the CLI


def test_the_cli_check_creates_and_removes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--session-check", "demo", "--runs-dir", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "empty    yes" in out
    assert "removed  the profile" in out
    assert not (tmp_path / "demo" / "profile").exists()


def test_the_cli_check_keeps_only_when_asked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--session-check", "demo", "--runs-dir", str(tmp_path), "--keep-profile"]) == 0
    out = capsys.readouterr().out
    assert "kept" in out
    assert "delete it" in out
    assert (tmp_path / "demo" / "profile").is_dir()


def test_the_cli_check_refuses_a_used_profile(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    used = tmp_path / "demo" / "profile"
    used.mkdir(parents=True)
    used.joinpath("Cookies").write_text("a", encoding="utf-8")
    assert main(["--session-check", "demo", "--runs-dir", str(tmp_path)]) == 3
    assert capsys.readouterr().err.startswith(f"{E_SESSION_EXISTS}:")
    assert used.exists()


def test_the_cli_check_refuses_a_bad_run_id(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--session-check", "../escape", "--runs-dir", str(tmp_path)]) == 2
    assert "not a directory name" in capsys.readouterr().err


def test_keep_profile_alone_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--keep-profile"]) == 2
    assert "--session-check" in capsys.readouterr().err
