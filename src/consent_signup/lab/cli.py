"""``xray`` command line: sample, show, list, report, compare, brief (#61-#63).

The live ``sample HANDLE`` path belongs to the browser layer (#6/#14) and is not wired here; it
refuses with a clear message instead of pretending. Everything else works on saved samples and
fixtures, offline.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..redact import redact
from .brief import build_brief
from .models import LabError
from .parse import parse_sample
from .report import build_report, render_report
from .store import ResearchStore

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_REFUSED = 3


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="xray",
        description="Read-only research on public X accounts: sample, report, brief.",
    )
    parser.add_argument("--data", metavar="DIR", default="data/research", help="research store")
    sub = parser.add_subparsers(dest="command", required=True)

    sample = sub.add_parser("sample", help="store one sample from a fixture, or explain live mode")
    sample.add_argument("handle", nargs="?", help="live sampling is not wired yet")
    sample.add_argument("--from", dest="source", metavar="FILE", help="fixture JSON to import")
    sample.add_argument("--out", metavar="DIR", help="override the store directory")

    show = sub.add_parser("show", help="print one saved sample")
    show.add_argument("handle")
    show.add_argument("--json", action="store_true")

    sub.add_parser("list", help="list saved handles")

    report = sub.add_parser("report", help="growth report for one saved sample")
    report.add_argument("handle")
    report.add_argument("--json", action="store_true")

    compare = sub.add_parser("compare", help="compare two saved samples")
    compare.add_argument("first")
    compare.add_argument("second")
    compare.add_argument("--json", action="store_true")

    brief = sub.add_parser("brief", help="redacted brief for a model you choose")
    brief.add_argument("handle")
    brief.add_argument("--out", metavar="PATH")
    brief.add_argument("--json", action="store_true")

    return parser


def _store(args: argparse.Namespace) -> ResearchStore:
    return ResearchStore(
        Path(args.out if getattr(args, "out", None) and args.command == "sample" else args.data)
    )


def _sample(args: argparse.Namespace) -> int:
    if not args.source:
        if args.handle:
            print(
                "live sampling needs the visible browser layer (#6/#14); "
                "use --from <fixture.json> for now",
                file=sys.stderr,
            )
            return EXIT_REFUSED
        print("sample needs --from FILE (or a handle, once live mode exists)", file=sys.stderr)
        return EXIT_USAGE

    try:
        payload = json.loads(Path(args.source).read_text(encoding="utf-8"))
        sample = parse_sample(payload)
        directory = _store(args).save(sample)
    except FileNotFoundError:
        print(f"no such fixture: {args.source}", file=sys.stderr)
        return EXIT_USAGE
    except json.JSONDecodeError as exc:
        print(f"fixture is not JSON: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except LabError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    print(f"saved @{sample.profile.handle}  posts {len(sample.posts)}  {directory}")
    return EXIT_OK


def _show(args: argparse.Namespace) -> int:
    try:
        sample = ResearchStore(args.data).load(args.handle)
    except LabError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_USAGE

    if args.json:
        print(json.dumps(sample.to_dict(), sort_keys=True))
        return EXIT_OK

    profile = sample.profile
    print(f"@{profile.handle}  {redact(profile.display_name)}")
    print(f"bio        {redact(profile.bio) or '-'}")
    print(f"based in   {profile.based_in or 'unknown'} ({profile.based_in_source})")
    print(f"followers  {profile.followers if profile.followers is not None else '-'}")
    print(f"posts      {profile.posts if profile.posts is not None else '-'} public")
    print(f"sampled    {len(sample.posts)} post(s) at {sample.captured_at.isoformat()}")
    for post in sample.posts[-3:]:
        print(f"  {post.posted_at.isoformat()}  {redact(post.first_line())[:100]}")
    return EXIT_OK


def _list(args: argparse.Namespace) -> int:
    handles = list(ResearchStore(args.data).handles())
    if not handles:
        print("no samples yet")
        return EXIT_OK
    for handle in handles:
        print(f"@{handle}")
    return EXIT_OK


def _report(args: argparse.Namespace) -> int:
    store = ResearchStore(args.data)
    try:
        sample = store.load(args.handle)
        report = build_report(sample, snapshots=store.snapshots(args.handle))
    except LabError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_USAGE

    if args.json:
        print(json.dumps(report.to_dict(), sort_keys=True))
    else:
        print(render_report(report), end="")
    return EXIT_OK


def _compare(args: argparse.Namespace) -> int:
    store = ResearchStore(args.data)
    rows = []
    try:
        for handle in (args.first, args.second):
            sample = store.load(handle)
            rows.append(build_report(sample, snapshots=store.snapshots(handle)))
    except LabError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_USAGE

    if args.json:
        print(json.dumps({row.handle: row.to_dict() for row in rows}, sort_keys=True))
        return EXIT_OK

    left, right = rows
    print(f"{'':<14}{'@' + left.handle:<22}{'@' + right.handle:<22}")
    print(f"{'followers':<14}{str(left.followers):<22}{str(right.followers):<22}")
    print(f"{'posts':<14}{left.posts:<22}{right.posts:<22}")
    print(
        f"{'median eng':<14}"
        f"{str(left.engagement.get('median')):<22}{str(right.engagement.get('median')):<22}"
    )
    print(
        f"{'posts/week':<14}"
        f"{str(left.cadence.get('per_week')):<22}{str(right.cadence.get('per_week')):<22}"
    )
    top_left = max(left.formats, key=lambda key: left.formats[key]["n"], default="-")
    top_right = max(right.formats, key=lambda key: right.formats[key]["n"], default="-")
    print(f"{'top format':<14}{top_left:<22}{top_right:<22}")
    return EXIT_OK


def _brief(args: argparse.Namespace) -> int:
    store = ResearchStore(args.data)
    try:
        sample = store.load(args.handle)
        report = build_report(sample, snapshots=store.snapshots(args.handle))
    except LabError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_USAGE

    brief = build_brief(sample, report)
    if args.json:
        text = json.dumps(brief.to_dict(), indent=2, sort_keys=True) + "\n"
    else:
        text = brief.system + "\n\n" + brief.prompt + "\n"

    if args.out:
        destination = Path(args.out)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {destination}  ({len(brief.captions)} caption(s), {len(text)} bytes)")
        print("review before sending: redaction is defence in depth, not a guarantee")
    else:
        print(text, end="")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    dispatch = {
        "sample": _sample,
        "show": _show,
        "list": _list,
        "report": _report,
        "compare": _compare,
        "brief": _brief,
    }
    return dispatch[args.command](args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
