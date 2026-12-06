"""``consent-warmup``: plan a budget, inspect a run, resume a paused one (#64, #65).

No browser lives here. ``run --dry-run`` shows the next slot and the remaining budget; a live
run refuses until the visible browser layer (#6/#14) is wired.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .planner import WarmupError, WarmupPlan, WarmupRequest, plan, render_plan
from .runner import RunnerError, peek, resume, status
from .session import (
    DEFAULT_SESSION_FILE,
    SessionError,
    SessionPlan,
)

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

    run = sub.add_parser("run", help="show the next slot, or refuse a live run")
    run.add_argument("--plan", required=True)
    run.add_argument("--account", required=True)
    run.add_argument("--account-index", type=int, default=0)
    run.add_argument("--data-dir", default="data/warmup")
    run.add_argument("--dry-run", action="store_true")
    run.add_argument("--json", action="store_true")

    state = sub.add_parser("status", help="show the saved state for one account")
    state.add_argument("--plan", required=True)
    state.add_argument("--account", required=True)
    state.add_argument("--account-index", type=int, default=0)
    state.add_argument("--data-dir", default="data/warmup")
    state.add_argument("--json", action="store_true")

    clear = sub.add_parser("resume", help="clear a pause after the operator handled the page")
    clear.add_argument("--plan", required=True)
    clear.add_argument("--account", required=True)
    clear.add_argument("--account-index", type=int, default=0)
    clear.add_argument("--data-dir", default="data/warmup")

    session = sub.add_parser("session", help="warm-up session plan: show, dry-run, or set off")
    session.add_argument(
        "--config",
        metavar="PATH",
        default=DEFAULT_SESSION_FILE,
        help=f"session config path (default: {DEFAULT_SESSION_FILE})",
    )
    session.add_argument(
        "--off",
        action="store_true",
        help="skip warm-up for this session (mode off)",
    )
    session.add_argument(
        "--show-config",
        action="store_true",
        help="print the session plan and exit",
    )
    session.add_argument(
        "--dry-run",
        action="store_true",
        help="show counts, sources and targets without acting; resolves targets once",
    )

    return parser


def _active_hours(value: str) -> tuple[int, int]:
    try:
        start, end = value.split("-", 1)
        return int(start), int(end)
    except ValueError as exc:
        raise WarmupError("active hours must look like 9-22") from exc


def _read_plan(value: str) -> WarmupPlan:
    path = Path(value)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"no such plan: {path}") from exc
    except json.JSONDecodeError as exc:
        raise WarmupError(f"plan is not JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise WarmupError("plan must be an object")
    return WarmupPlan.from_dict(payload)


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
    try:
        loaded = _read_plan(args.path)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return EXIT_USAGE
    except WarmupError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    if args.json:
        print(json.dumps(loaded.to_dict(), sort_keys=True))
        return EXIT_OK
    print(render_plan(loaded), end="")
    return EXIT_OK


def _print_peek(view: dict[str, object]) -> None:
    if view.get("paused"):
        print(f"account {view['account']}  paused  {view.get('pause_reason') or 'blocked'}")
        return
    if view.get("done"):
        print(f"account {view['account']}  done  plan complete")
        return
    print(
        f"account {view['account']}  day {view['day']}/{view['days']}  "
        f"next slot {view['next_slot']}"
    )
    print(
        f"remaining follows {view['follows_left']}  likes {view['likes_left']}  "
        f"actions {view['actions_left']}"
    )


def _run(args: argparse.Namespace) -> int:
    try:
        loaded = _read_plan(args.plan)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return EXIT_USAGE
    except WarmupError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    try:
        view = peek(
            loaded,
            args.account,
            data_dir=args.data_dir,
            account_index=args.account_index,
        )
    except RunnerError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    if not args.dry_run:
        print(
            "the warm-up runner needs the visible browser layer (#6/#14); "
            "use --dry-run to inspect the next slot and the remaining budget",
            file=sys.stderr,
        )
        return EXIT_REFUSED

    if args.json:
        print(json.dumps(view, sort_keys=True))
    else:
        _print_peek(view)
    return EXIT_OK


def _status(args: argparse.Namespace) -> int:
    try:
        loaded = _read_plan(args.plan)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return EXIT_USAGE
    except WarmupError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    try:
        state = status(
            loaded,
            args.account,
            data_dir=args.data_dir,
            account_index=args.account_index,
        )
    except RunnerError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    if state is None:
        print(f"no warm-up state for {args.account} yet")
        return EXIT_OK

    if args.json:
        print(json.dumps(state.to_dict(), sort_keys=True))
        return EXIT_OK
    print(f"account {state.account}  day {state.day}/{len(loaded.days)}")
    print(
        f"today follows {state.follows_today}  likes {state.likes_today}  "
        f"actions {state.actions_today}"
    )
    if state.paused:
        print(f"paused  {state.pause_reason or 'blocked'}")
    else:
        print("paused  no")
    return EXIT_OK


def _resume(args: argparse.Namespace) -> int:
    try:
        loaded = _read_plan(args.plan)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return EXIT_USAGE
    except WarmupError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    try:
        state = resume(
            loaded,
            args.account,
            data_dir=args.data_dir,
            account_index=args.account_index,
        )
    except RunnerError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    print(f"resumed {state.account} at day {state.day}, next slot {state.slot_index + 1}")
    return EXIT_OK


def _session(args: argparse.Namespace) -> int:
    """Inspect or set the session-wide warm-up plan; starts nothing."""

    path = Path(args.config)

    try:
        if args.off:
            # Write a fresh session config with mode off; refuse an existing one so the
            # operator does not silently overwrite a plan they meant to keep.
            if path.exists() and path.read_text(encoding="utf-8").strip():
                print(
                    f"{path} already holds a warm-up session plan; refuse to overwrite it",
                    file=sys.stderr,
                )
                return EXIT_REFUSED
            plan = SessionPlan(mode="off")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(plan.to_dict(), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            print(f"warm-up session set to off: {path}")
            return EXIT_OK

        if path.exists():
            plan = SessionPlan.from_dict(json.loads(path.read_text(encoding="utf-8")))
        else:
            plan = SessionPlan()
            print(f"no session config at {path}; using built-in defaults", file=sys.stderr)

        if args.show_config:
            print(json.dumps(plan.to_dict(), indent=2, sort_keys=True, ensure_ascii=False))
            return EXIT_OK

        if args.dry_run:
            print(f"warm-up session: mode={plan.mode!r}  dry run, nothing acted on")
            print(
                f"follows: enabled={plan.follows_enabled}  "
                f"count mode={plan.follows_count.mode} max={plan.follows_count.maximum()}"
            )
            print(
                f"likes:   enabled={plan.likes_enabled}  "
                f"count mode={plan.likes_count.mode} max={plan.likes_count.maximum()}"
            )
            print(f"follow sources: {', '.join(plan.follow_sources)}")
            print(f"like surfaces: {', '.join(plan.like_surfaces)}")
            print(f"skip reason: {plan.skipped_reason() or '(none)'}")
            return EXIT_OK

        if plan.mode == "off":
            print("warm-up session: off -- no follows or likes will run this session")
            return EXIT_OK

        print(f"warm-up session plan ({path}):")
        print(f"  mode          {plan.mode}")
        print(f"  approval      {plan.approval}")
        print(
            f"  follows       enabled={plan.follows_enabled}  count={plan.follows_count.maximum()}"
        )
        print(f"  likes         enabled={plan.likes_enabled}  count={plan.likes_count.maximum()}")
        print(f"  pick mode     {plan.pick_mode}")
        print(f"  skip reason   {plan.skipped_reason() or '(none)'}")
        print(f"  fingerprint   {plan.fingerprint()}")
        print(
            "approve this plan before the runner uses it. A changed source, count, pick mode or "
            "target pool invalidates the saved auto approval."
        )
        return EXIT_OK

    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return EXIT_USAGE
    except (json.JSONDecodeError, ValueError, SessionError) as exc:
        if hasattr(exc, "code"):
            print(f"{exc.code}: {exc}", file=sys.stderr)
            return EXIT_REFUSED
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    dispatch = {
        "plan": _plan,
        "show": _show,
        "run": _run,
        "status": _status,
        "resume": _resume,
        "session": _session,
    }
    return dispatch[args.command](args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
