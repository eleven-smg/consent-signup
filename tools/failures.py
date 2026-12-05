"""Render ``docs/FAILURES.md`` from the failure taxonomy (#7).

The module is the single source of the user-facing strings; this tool only writes the document.
``pytest`` fails if the committed document differs, so the two cannot drift.
"""

from __future__ import annotations

import sys
from pathlib import Path

from consent_signup.failures import render_document

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] != "render":
        print("usage: python tools/failures.py render", file=sys.stderr)
        return 2

    destination = ROOT / "docs" / "FAILURES.md"
    destination.write_text(render_document(), encoding="utf-8", newline="\n")
    print(f"wrote {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
