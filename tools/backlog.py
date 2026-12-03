#!/usr/bin/env python3
"""Render and publish the issue backlog.

The backlog is data (`issues/backlog.json`) so that the published issues and the readable
document cannot drift apart. Two commands:

    python tools/backlog.py render          # regenerate issues/backlog.md
    python tools/backlog.py publish --dry-run
    python tools/backlog.py publish         # create issues with gh, skip ones that exist

Publishing is idempotent: an issue whose title already exists is skipped, never duplicated.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "issues" / "backlog.json"
DOC = ROOT / "issues" / "backlog.md"

HEADER = """# Backlog

Every planned issue, written before it is published. This file is generated from
[`backlog.json`](backlog.json); edit the JSON and run `python tools/backlog.py render`.

Issue numbers here are the intended numbers, and `publish` creates them in order. If a number is
already taken, the title is matched instead, so a re-run never duplicates an issue.

| # | Title | Milestone | Labels |
| --- | --- | --- | --- |
"""


def load() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def render() -> str:
    data = load()
    issues = sorted(data["issues"], key=lambda item: item["number"])

    out = [HEADER]
    for issue in issues:
        labels = " ".join(f"`{label}`" for label in issue["labels"])
        out.append(f"| #{issue['number']} | {issue['title']} | {issue['milestone']} | {labels} |\n")
    out.append("\n---\n\n")

    for issue in issues:
        out.append(f"## #{issue['number']} — {issue['title']}\n\n")
        out.append(f"**Milestone:** {issue['milestone']}  \n")
        out.append("**Labels:** " + ", ".join(f"`{label}`" for label in issue["labels"]) + "\n\n")
        out.append(issue["body"].rstrip() + "\n\n")

    return "".join(out)


def run(args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, text=True, capture_output=True, check=check)


def existing_titles(repo: str) -> set[str]:
    result = run(
        ["gh", "issue", "list", "-R", repo, "--state", "all", "--limit", "200", "--json", "title"]
    )
    return {item["title"] for item in json.loads(result.stdout)}


def publish(repo: str, dry_run: bool) -> int:
    data = load()
    issues = sorted(data["issues"], key=lambda item: item["number"])
    have = existing_titles(repo) if not dry_run else set()
    created = 0

    for issue in issues:
        if issue["title"] in have:
            print(f"skip   #{issue['number']}  {issue['title']}")
            continue

        body_file = ROOT / "issues" / f".body-{issue['number']}.md"
        body_file.write_text(issue["body"], encoding="utf-8")
        args = [
            "gh",
            "issue",
            "create",
            "-R",
            repo,
            "--title",
            issue["title"],
            "--body-file",
            str(body_file),
            "--milestone",
            issue["milestone"],
        ]
        for label in issue["labels"]:
            args += ["--label", label]

        if dry_run:
            print(f"would create  #{issue['number']}  {issue['title']}")
        else:
            result = run(args)
            print(f"created  {result.stdout.strip()}  {issue['title']}")
            created += 1
        body_file.unlink()

    print(f"\n{created} issue(s) created, {len(issues) - created} skipped")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["render", "publish"])
    parser.add_argument("--repo", default=None, help="owner/name; defaults to backlog.json")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    data = load()
    repo = args.repo or data["repo"]

    if args.command == "render":
        DOC.write_text(render(), encoding="utf-8")
        print(f"wrote {DOC.relative_to(ROOT)} ({len(data['issues'])} issues)")
        return 0

    return publish(repo, args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
