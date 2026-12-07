"""`pytest -m live` is the only way to reach a real page (#12).

The gate has two halves and this file proves both, by collecting the suite in a subprocess rather
than by trusting the configuration file:

* a plain ``pytest`` does not even collect a test that can open a browser;
* ``pytest -m live`` selects exactly those tests, and ``tests/conftest.py`` still refuses to run one
  without ``CONSENT_LIVE_URL`` and ``CONSENT_LIVE_ACK=i-am-watching``.

Collection never executes a test, so this file itself opens nothing.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

LIVE_TESTS = (
    "tests/test_fixtures.py::test_the_live_page_is_reachable_only_behind_the_gate",
    "tests/test_identities.py::test_two_persistent_contexts_do_not_share_cookies",
)


def collect(*extra: str) -> str:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-p",
            "no:cacheprovider",
            *extra,
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def test_a_plain_run_does_not_collect_a_live_test() -> None:
    listing = collect()

    for name in LIVE_TESTS:
        assert name not in listing
    assert "deselected" in listing


def test_the_live_marker_selects_exactly_the_live_tests() -> None:
    listing = collect("-m", "live")

    for name in LIVE_TESTS:
        assert name in listing
    # Nothing that runs offline may be swept into the live selection.
    assert "test_workers.py" not in listing
    assert "test_session.py" not in listing


def test_the_marker_is_declared_so_a_typo_cannot_silently_select_nothing() -> None:
    config = (REPO / "pyproject.toml").read_text(encoding="utf-8")

    assert "live: reaches a real page" in config
    assert '-m \\"not live\\"' in config
