"""Command line entry point.

Two commands exist in v0.1:

* ``--dry-run`` prints the step map and the state transitions of a synthetic run.
* ``--report PATH`` loads a checkpoint and prints a redacted summary.

Neither touches a browser, a network service or the filesystem beyond reading the given
checkpoint. That is the point: the CLI is testable before any automation exists.

Exit codes are part of the contract; see ``docs/CLI.md``.

==========  ==========================================================
code        meaning
==========  ==========================================================
0           success
1           the run reported a failure
2           bad usage or unreadable input
3           refused: the input is valid but the tool will not proceed
==========  ==========================================================
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .redact import redact_mapping
from .state import STEPS, Run, TransitionError
from .vault import EmailVault

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_REFUSED = 3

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
    parser.add_argument(
        "--vault",
        metavar="EMAILS",
        help="print a masked summary of an email vault (data/emails.txt)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="machine-readable output on stdout; still redacted",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="treat an unexpected checkpoint field as an error",
    )
    return parser


def dry_run(as_json: bool = False) -> int:
    run = Run()
    run.start()

    walk: list[dict[str, str]] = []
    for step in STEPS:
        walk.append({"step": step, "prompt": STEP_PROMPTS.get(step, "")})
        if run.advance() is None:
            break

    if as_json:
        print(
            json.dumps(
                {
                    "version": __version__,
                    "steps": walk,
                    "final_state": run.state.value,
                    "completed": run.completed,
                },
                sort_keys=True,
            )
        )
        return EXIT_OK

    print(f"consent-signup {__version__} - dry run, no browser will be launched")
    print("step map: " + " -> ".join(STEPS))
    print("transitions: idle -> running", end="")

    for entry in walk:
        print(f"\n  [ ] {entry['step']:<8} {entry['prompt']}")

    print("\n  final state: " + run.state.value)
    print(f"  completed:   {', '.join(run.completed)}")
    return EXIT_OK


def report(path: Path, *, as_json: bool = False, strict: bool = False) -> int:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"no such checkpoint: {path}", file=sys.stderr)
        return EXIT_USAGE
    except json.JSONDecodeError as exc:
        print(f"checkpoint is not valid JSON: {exc}", file=sys.stderr)
        return EXIT_USAGE

    if not isinstance(data, dict):
        print("checkpoint must be a JSON object", file=sys.stderr)
        return EXIT_USAGE

    try:
        run = Run.from_checkpoint(data, strict=strict)
    except ValueError as exc:
        print(f"refusing this checkpoint: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    safe = redact_mapping(run.to_checkpoint())

    if as_json:
        print(json.dumps(safe, sort_keys=True))
        return EXIT_OK

    print(f"run        {safe['run_id']}")
    print(f"state      {safe['state']}")
    print(f"step       {safe['step'] or '-'}")
    print(f"completed  {', '.join(safe['completed']) or '-'}")
    print(f"history    {len(safe['history'])} transition(s)")
    for entry in safe["history"]:
        print(f"  {entry.get('at', '?')}  {entry.get('from', '?')} -> {entry.get('to', '?')}")
    return EXIT_OK


def mask_address(address: str) -> str:
    """Keep the first character and the domain, mask the rest of the local part.

    Enough for an operator to recognise which address a run used; not enough to reconstruct it
    from a screenshot or a pasted report.
    """
    local, _, domain = address.partition("@")
    head = local[:1] or "x"
    return f"{head}{'*' * max(len(local) - 1, 1)}@{domain}"


def vault_report(path: Path, *, as_json: bool = False) -> int:
    if not path.exists():
        print(f"no such vault: {path}", file=sys.stderr)
        return EXIT_USAGE

    try:
        vault = EmailVault(path)
    except ValueError as exc:
        print(f"refusing this vault: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    counts = vault.summary()
    rows = [
        {
            "address": mask_address(address),
            "status": vault.entries[address].status,
            "account": vault.entries[address].account or "",
        }
        for address in vault.addresses
    ]

    if as_json:
        print(json.dumps({"vault": path.name, "counts": counts, "addresses": rows}, sort_keys=True))
        return EXIT_OK

    print(f"vault      {path}")
    for status in ("available", "reserved", "used", "failed"):
        print(f"{status:<10} {counts.get(status, 0)}")
    for row in rows:
        account = f"  {row['account']}" if row["account"] else ""
        print(f"  {row['status']:<9} {row['address']}{account}")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.report:
        return report(Path(args.report), as_json=args.json, strict=args.strict)

    if args.vault:
        return vault_report(Path(args.vault), as_json=args.json)

    if args.dry_run:
        try:
            return dry_run(as_json=args.json)
        except TransitionError as exc:  # pragma: no cover - the walk is fixed
            print(f"run failed: {exc}", file=sys.stderr)
            return EXIT_FAILED

    parser.print_help()
    return EXIT_OK


def entry_point() -> int:  # pragma: no cover - console script shim
    return main()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
