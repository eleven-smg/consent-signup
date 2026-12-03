"""Command line entry point.

Two commands exist in v0.1:

* ``--dry-run`` prints the step map and the state transitions of a synthetic run.
* ``--report PATH`` loads a checkpoint and prints a redacted summary.

Neither touches a browser, a network service or the filesystem beyond reading the given
checkpoint. That is the point: the CLI is testable before any automation exists.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .redact import redact_mapping
from .state import STEPS, Run

STEP_PROMPTS = {
    "email": "collect an address the user controls",
    "captcha": "hand the challenge to the operator and wait",
    "signup": "fill the reviewed fields, submit on request",
    "verify": "retrieve the code and let the operator paste it",
    "profile": "optional photo, display name and bio",
    "review": "summarise what was created",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="consent-signup",
        description="A visible, user-authorized signup assistant. Pre-alpha.",
    )
    parser.add_argument("--version", action="version", version=f"consent-signup {__version__}")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the step map and a synthetic state walk; never launches a browser",
    )
    parser.add_argument(
        "--report",
        metavar="CHECKPOINT",
        help="print a redacted summary of a checkpoint JSON file",
    )
    return parser


def dry_run() -> int:
    print(f"consent-signup {__version__} - dry run, no browser will be launched")
    print("step map: " + " -> ".join(STEPS))

    run = Run()
    run.start()
    print("transitions: idle -> running", end="")

    for step in STEPS:
        print(f"\n  [ ] {step:<8} {STEP_PROMPTS.get(step, '')}")
        done = run.advance()
        if done is None:
            break

    print("\n  final state: " + run.state.value)
    print(f"  completed:   {', '.join(run.completed)}")
    return 0


def report(path: Path) -> int:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"no such checkpoint: {path}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"checkpoint is not valid JSON: {exc}", file=sys.stderr)
        return 2

    run = Run.from_checkpoint(data)
    safe = redact_mapping(run.to_checkpoint())

    print(f"run        {safe['run_id']}")
    print(f"state      {safe['state']}")
    print(f"step       {safe['step'] or '-'}")
    print(f"completed  {', '.join(safe['completed']) or '-'}")
    print(f"history    {len(safe['history'])} transition(s)")
    for entry in safe["history"]:
        print(f"  {entry.get('at', '?')}  {entry.get('from', '?')} -> {entry.get('to', '?')}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.report:
        return report(Path(args.report))

    if args.dry_run:
        return dry_run()

    parser.print_help()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
