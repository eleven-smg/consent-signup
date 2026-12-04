"""``consent-warmup``: print or save a warm-up budget (#64). No browser, no account."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .planner import WarmupError, WarmupRequest, plan, render_plan

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_REFUSED = 3


def _rest_days(value: str) -> tuple[int, ...]:
    if not value.strip():
        return ()
    try:
        return tuple(int(part) for part in value.replace(" ", "").split(",") if part)
    except ValueError as exc:
        raise WarmupError("rest days must be comma-separated integers") from exc


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="consent-warmup",
        description="Plan a session-wide warm-up budget. It never opens a browser.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    show = sub.add_parser("show", help="reprint a saved plan")
    show.add_argument("path")
    show.add_argument("--json", action="store_true")

    build = sub.add_parser("plan", help="build a day-by-day plan")
    build.add_argument("--days", type=int, default=14)
    build.add_argument("--accounts", type=int, default=1)
    build.add_argument("--timezone", default="Africa/Lagos")
    build.add_argument("--curve", choices=["gentle", "steady", "assertive"], default="steady")
    build.add_argument("--seed", type=int, default=0)
    build.add_argument("--follows-per-day", type=int, default=20)
    build.add_argument("--likes-per-day", type=int, default=50)
    build.add_argument("--actions-per-day", type=int, default=75)
    build.add_argument("--active-hours", default="9-22", metavar="START-END")
    build.add_argument("--rest-days", default="", metavar="1,7")
    build.add_argument("--out", metavar="PATH")
    build.add_argument("--json", action="store_true")
    return parser


def _active_hours(value: str) -> tuple[int, int]:
    try:
        start, end = value.split("-", 1)
        return int(start), int(end)
    except ValueError as exc:
        raise WarmupError("active hours must look like 9-22") from exc


def _plan(args: argparse.Namespace) -> int:
    try:
        request = WarmupRequest(
            days=args.days,
            accounts=args.accounts,
            timezone=args.timezone,
            active_hours=_active_hours(args.active_hours),
            curve=args.curve,
            seed=args.seed,
            follows_per_day=args.follows_per_day,
            likes_per_day=args.likes_per_day,
            actions_per_day=args.actions_per_day,
            rest_days=_rest_days(args.rest_days),
        )
        built = plan(request)
    except WarmupError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    if args.out:
        destination = Path(args.out)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(
            json.dumps(built.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(f"wrote {destination}")

    if args.json:
        print(json.dumps(built.to_dict(), sort_keys=True))
    elif not args.out:
        print(render_plan(built), end="")
    return EXIT_OK


def _show(args: argparse.Namespace) -> int:
    path = Path(args.path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"no such plan: {path}", file=sys.stderr)
        return EXIT_USAGE
    except json.JSONDecodeError as exc:
        print(f"plan is not JSON: {exc}", file=sys.stderr)
        return EXIT_USAGE

    if args.json:
        print(json.dumps(payload, sort_keys=True))
        return EXIT_OK

    request_payload = payload.get("request", {})
    try:
        request = WarmupRequest(
            days=request_payload.get("days", 14),
            accounts=request_payload.get("accounts", 1),
            timezone=request_payload.get("timezone", "Africa/Lagos"),
            active_hours=tuple(request_payload.get("active_hours", [9, 22])),
            curve=request_payload.get("curve", "steady"),
            seed=request_payload.get("seed", 0),
            follows_per_day=request_payload.get("follows_per_day", 20),
            likes_per_day=request_payload.get("likes_per_day", 50),
            actions_per_day=request_payload.get("actions_per_day", 75),
            rest_days=tuple(request_payload.get("rest_days", [])),
        )
        rebuilt = plan(request)
    except WarmupError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    print(render_plan(rebuilt), end="")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    return _plan(args) if args.command == "plan" else _show(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
