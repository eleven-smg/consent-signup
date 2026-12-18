"""Command line entry point.

The pre-alpha surface is deliberately read-only except for the account export:

* ``--dry-run`` prints the step map and the state transitions of a synthetic run.
* ``--report PATH`` loads a checkpoint and prints a redacted summary.
* ``--vault EMAILS`` prints the email queue, masked.
* ``--accounts [PATH]`` prints the account record, masked.
* ``--export PATH`` writes the account record as CSV, without secrets by default.
* ``--reveal ACCOUNT_ID`` prints one password after a typed confirmation.

None of these launches a browser. The CLI is testable before any automation exists.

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
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

from . import __version__
from .accounts import (
    E_ACCOUNT_EXPORT_INSIDE_REPO,
    Account,
    AccountError,
    AccountStore,
    masked_rows,
)
from .browser.captcha import CaptchaPause
from .captcha_policy import attempts_cost
from .clock import Clock, SystemClock
from .concurrency import Concurrency, ConcurrencyError
from .concurrency import plan as worker_plan_for
from .diagnostics import DiagnosticsError, find_bundle
from .egress import DEFAULT_STATE_FILE, Allocation, EgressError
from .egress_health import E_EGRESS_CONFIG, EgressHealthError, read_config
from .export import ExportError, export_run
from .failures import render_table
from .mailbox import ImapMailbox, MailboxError
from .onboarding import Onboarding
from .passwords import MAILBOX_SECRET, KeyringStore, PasswordError
from .profiles import ProfileBuilder, ProfileError, age_on
from .redact import mask_address, redact_mapping
from .session import DEFAULT_ROOT, Session, SessionError, spawn
from .state import STEPS, Run, RunState, TransitionError
from .stepmap import (
    DEFAULT_MAP_PATH,
    StepMap,
    captcha_path_for,
    console,
    onboarding_path_for,
)
from .usernames import AVAILABLE, UsernameError, UsernameVault
from .vault import EmailVault

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_REFUSED = 3

DEFAULT_ACCOUNTS = "data/accounts.jsonl"

STEP_PROMPTS = {
    "email": "collect an address the user controls",
    "captcha": "hand the challenge to the operator and wait",
    "verify": "retrieve the six-digit code and let the operator paste it",
    "birthday": "enter the reviewed birthday and continue",
    "signup": "fill name, username and password; choose the privacy toggle",
    "profile": "optional profile picture; skip or upload",
    "notifications": "enable notifications or choose not now, as reviewed",
    "review": "check the home feed for a suspension notice, then summarise",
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
        "--map",
        nargs="?",
        const=str(DEFAULT_MAP_PATH),
        metavar="CHECKPOINT",
        help="open the terminal step map, resuming CHECKPOINT if it exists "
        f"(default: {DEFAULT_MAP_PATH})",
    )
    parser.add_argument(
        "--map-window",
        nargs="?",
        const=str(DEFAULT_MAP_PATH),
        metavar="CHECKPOINT",
        help="open the same step map in a visible window with take-over buttons and a transcript; "
        "closing it pauses the run and saves CHECKPOINT",
    )
    parser.add_argument(
        "--failures",
        action="store_true",
        help="print the failure taxonomy: one code, one plain sentence, one run state",
    )
    parser.add_argument(
        "--report",
        metavar="CHECKPOINT",
        help="print a redacted summary of a checkpoint JSON file, including any "
        "onboarding decisions and CAPTCHA pause reason saved next to it",
    )
    parser.add_argument(
        "--onboarding",
        metavar="DECISIONS",
        help="read onboarding decisions from DECISIONS instead of the checkpoint's sibling",
    )
    parser.add_argument(
        "--vault",
        metavar="EMAILS",
        help="print a masked summary of an email vault (data/emails.txt)",
    )
    parser.add_argument(
        "--usernames",
        metavar="PATH",
        help="print a username vault (data/usernames.txt)",
    )
    parser.add_argument(
        "--accounts",
        nargs="?",
        const=DEFAULT_ACCOUNTS,
        metavar="PATH",
        help=f"print the account record, masked (default: {DEFAULT_ACCOUNTS})",
    )
    parser.add_argument(
        "--export",
        metavar="PATH",
        help="write the account record as CSV, without secrets by default",
    )
    parser.add_argument(
        "--with-secrets",
        action="store_true",
        help="with --export, include passwords; refuses to write inside the repository",
    )
    parser.add_argument(
        "--reveal",
        metavar="ACCOUNT_ID",
        help="print one account password after a typed confirmation",
    )
    parser.add_argument(
        "--profile-preview",
        metavar="SEED",
        help="print a locally generated profile for SEED; writes nothing",
    )
    parser.add_argument(
        "--data-dir",
        metavar="PATH",
        default="data",
        help="local sources for --profile-preview (default: data)",
    )
    parser.add_argument(
        "--egress",
        nargs="?",
        const=DEFAULT_STATE_FILE,
        metavar="PATH",
        help=f"print the proxy plan, account -> proxy label (default: {DEFAULT_STATE_FILE})",
    )
    parser.add_argument(
        "--egress-check",
        metavar="CONFIG",
        help="prove the egress route in CONFIG before a run: one probe, no page opened",
    )
    parser.add_argument(
        "--diagnose",
        metavar="RUN_ID",
        help="print the newest diagnostics bundle for a run and where it lives",
    )
    parser.add_argument(
        "--mailbox-check",
        metavar="HOST",
        help="prove the stored app password works: connect, scan and print counts only",
    )
    parser.add_argument(
        "--mailbox-user",
        metavar="ADDRESS",
        help="with --mailbox-check, the full address to log in as",
    )
    parser.add_argument(
        "--mailbox-folder",
        metavar="NAME",
        default="INBOX",
        help="with --mailbox-check, the folder to select (default: INBOX)",
    )
    parser.add_argument(
        "--mailboxes-file",
        metavar="PATH",
        default="data/mailboxes.txt",
        help="the inboxes you own, one per line ('label=address' or 'address')",
    )
    parser.add_argument(
        "--mail-plan-path",
        metavar="PATH",
        default="data/mailplan.json",
        help="where this session's mail plan is saved",
    )
    parser.add_argument(
        "--mail-plan",
        action="store_true",
        help="show this session's saved mail plan: inboxes, trick and alias capacity",
    )
    parser.add_argument(
        "--mail-pick",
        nargs="?",
        const="",
        metavar="SELECTION",
        help="pick this session's inboxes: 'all', '1', '1,3' or addresses; no value asks you",
    )
    parser.add_argument(
        "--alias-trick",
        choices=["dot", "plus", "both"],
        default="dot",
        help="with --mail-pick: dot aliases (default), plus tags, or both",
    )
    parser.add_argument(
        "--session-check",
        metavar="RUN_ID",
        help="create a fresh run profile, print its paths, then remove it",
    )
    parser.add_argument(
        "--keep-profile",
        action="store_true",
        help="with --session-check, keep the profile for inspection (it holds cookies)",
    )
    parser.add_argument(
        "--worker-plan",
        metavar="WORKERS",
        type=int,
        help="print what WORKERS parallel workers would need; starts nothing",
    )
    parser.add_argument(
        "--proxy-count",
        metavar="N",
        type=int,
        help="with --worker-plan, how many proxies are live (a direct connection counts as one)",
    )
    parser.add_argument(
        "--available-mb",
        metavar="N",
        type=int,
        help="with --worker-plan, assume N MB free instead of measuring this machine",
    )
    parser.add_argument(
        "--allow-memory-risk",
        action="store_true",
        help="with --worker-plan, drop the 25%% reserve after a typed confirmation; "
        "still refuses above the memory that is free",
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
    parser.add_argument(
        "command",
        nargs="?",
        choices=["export"],
        help="export: write a redacted JSONL view of one run",
    )
    parser.add_argument(
        "argument",
        nargs="?",
        metavar="RUN_ID",
        help="with export, the run id under --runs-dir, or a run directory",
    )
    parser.add_argument(
        "--runs-dir",
        metavar="PATH",
        default=".runs",
        help="where run directories live (default: .runs)",
    )
    parser.add_argument(
        "--out",
        metavar="PATH",
        help="with export, write here instead of <run>/export.jsonl",
    )
    parser.add_argument(
        "--since",
        metavar="TIMESTAMP",
        help="with export, keep events at or after this ISO timestamp",
    )
    parser.add_argument(
        "--step",
        metavar="STEP",
        help="with export, keep events for one step",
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
        print(f"\n  [ ] {entry['step']:<13} {entry['prompt']}")

    print("\n  final state: " + run.state.value)
    print(f"  completed:   {', '.join(run.completed)}")
    return EXIT_OK


def report(
    path: Path,
    *,
    as_json: bool = False,
    strict: bool = False,
    onboarding: Path | None = None,
) -> int:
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

    decisions_path = onboarding if onboarding is not None else onboarding_path_for(path)
    decisions: Onboarding | None = None
    if decisions_path.exists():
        try:
            decisions = Onboarding.load(decisions_path)
        except (ValueError, json.JSONDecodeError) as exc:
            print(f"refusing these onboarding decisions: {exc}", file=sys.stderr)
            return EXIT_REFUSED

    pause_path = captcha_path_for(path)
    captcha_pause: CaptchaPause | None = None
    # A hard stop can leave the sidecar behind after a resuming checkpoint. It is relevant only
    # while the run is still at captcha; a later step proves this file is stale.
    if (
        pause_path.exists()
        and run.step == "captcha"
        and run.state in (RunState.RUNNING, RunState.PAUSED)
    ):
        try:
            captcha_pause = CaptchaPause.load(pause_path)
        except (ValueError, json.JSONDecodeError) as exc:
            print(f"refusing this CAPTCHA pause: {exc}", file=sys.stderr)
            return EXIT_REFUSED

    if as_json:
        payload = dict(safe)
        if decisions is not None:
            payload["onboarding"] = {
                "counts": decisions.counts(),
                "plan": [entry.to_dict() for entry in decisions.plan()],
            }
        if captcha_pause is not None:
            payload["captcha"] = captcha_pause.to_dict()
        if run.captcha_mode != "manual" or run.captcha_attempts:
            payload["captcha_policy"] = {
                "mode": run.captcha_mode,
                "attempts": [item.to_dict() for item in run.captcha_attempts],
                "estimated_cost_usd": format(attempts_cost(run.captcha_attempts), "f"),
            }
        print(json.dumps(payload, sort_keys=True))
        return EXIT_OK

    print(f"run        {safe['run_id']}")
    print(f"state      {safe['state']}")
    print(f"step       {safe['step'] or '-'}")
    print(f"completed  {', '.join(safe['completed']) or '-'}")
    print(f"history    {len(safe['history'])} transition(s)")
    for entry in safe["history"]:
        print(f"  {entry.get('at', '?')}  {entry.get('from', '?')} -> {entry.get('to', '?')}")
    if decisions is not None:
        counts = decisions.counts()
        print(
            f"onboarding {counts['done']} done, {counts['skip']} skipped, "
            f"{counts['pending']} pending"
        )
        for entry in decisions.plan():
            print(f"  {entry.step:<14} {entry.state.value:<8} {entry.action.value:<9} {entry.note}")
    if captcha_pause is not None:
        print(f"captcha    paused  {captcha_pause.source.value}  {captcha_pause.reason}")
        if captcha_pause.confirmation_required:
            print("           timeout signal; confirm the visible page is clear by eye")
    if safe["captcha_mode"] != "manual" or run.captcha_attempts:
        print(f"solve mode {safe['captcha_mode']}")
        if not run.captcha_attempts:
            print("attempts   0  (no provider was called)")
        else:
            solved = sum(1 for item in run.captcha_attempts if item.outcome.value == "succeeded")
            print(
                f"attempts   {len(run.captcha_attempts)}  "
                f"{solved} solved  "
                f"estimated cost ${format(attempts_cost(run.captcha_attempts), 'f')}"
            )
            for item in run.captcha_attempts:
                print(
                    f"  #{item.attempt} {item.step:<8} {item.provider:<10} "
                    f"{item.outcome.value:<9} {item.duration_ms} ms"
                )
    return EXIT_OK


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


def usernames_report(path: Path, *, as_json: bool = False) -> int:
    if not path.exists():
        print(f"no such username vault: {path}", file=sys.stderr)
        return EXIT_USAGE

    try:
        vault = UsernameVault(path)
    except UsernameError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    counts = vault.summary()
    rows = []
    for name in vault.names:
        entry = vault.entries.get(name)
        rows.append(
            {
                "username": name,
                "status": entry.status if entry else AVAILABLE,
                "account": entry.account if entry else "",
                "source": entry.source if entry else "",
            }
        )
    for name, entry in vault.entries.items():
        if name not in vault.names:
            rows.append(
                {
                    "username": name,
                    "status": entry.status,
                    "account": entry.account,
                    "source": entry.source,
                }
            )

    if as_json:
        print(
            json.dumps(
                {"vault": path.name, "cursor": vault.cursor, "counts": counts, "usernames": rows},
                sort_keys=True,
            )
        )
        return EXIT_OK

    print(f"vault      {path}")
    print(f"cursor     {vault.cursor or '-'}")
    for status in ("available", "taken", "used", "failed", "invalid"):
        print(f"{status:<10} {counts.get(status, 0)}")
    for row in rows:
        account = f"  {row['account']}" if row["account"] else ""
        source = f"  {row['source']}" if row["source"] else ""
        print(f"  {row['status']:<9} {row['username']}{account}{source}")
    return EXIT_OK


def diagnose(run_id: str, runs_dir: Path) -> int:
    try:
        archive = find_bundle(runs_dir, run_id)
    except DiagnosticsError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_USAGE

    print(f"bundle  {archive}")
    print(f"folder  {archive.with_suffix('')}")
    print("review every file before sharing: redaction is defence in depth, not a guarantee")
    return EXIT_OK


def egress_report(path: Path, *, as_json: bool = False) -> int:
    try:
        allocation = Allocation.load(path)
    except EgressError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_USAGE if exc.code.endswith("STATE") else EXIT_REFUSED

    if as_json:
        print(json.dumps(allocation.to_dict(), sort_keys=True))
        return EXIT_OK

    print(f"state      {path}")
    print(f"mode       {allocation.mode}")
    print(f"proxies    {allocation.proxy_count}")
    print(f"share      {allocation.share}")
    print(f"dropped    {allocation.dropped}")
    for account_id, label in sorted(allocation.assignments.items()):
        print(f"  {account_id:<24} {label}")
    return EXIT_OK


def egress_check(path: Path, *, as_json: bool = False, store: Any | None = None) -> int:
    """Prove the route in a config file. One request, no page, no fallback.

    A route that cannot be proven is a refusal, not a warning: the run would otherwise type into
    a page through an egress nobody checked.
    """
    try:
        health = read_config(path, store=store)
    except ValueError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE
    except EgressHealthError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE if exc.code == E_EGRESS_CONFIG else EXIT_REFUSED

    if as_json:
        print(json.dumps(health.to_dict(), sort_keys=True))
        return EXIT_OK

    print(f"mode       {health.choice.mode}")
    print(f"endpoint   {health.label}")
    print(f"exit_ip    {health.exit.ip}")
    print(f"country    {health.exit.country or 'unknown'}")
    if health.tunnel:
        print(f"tunnel     {health.tunnel}")
    if health.direct is not None:
        print(f"direct_ip  {health.direct.ip}")
    if health.choice.mode == "vpn":
        print(
            "note       a tunnel interface is up and traffic flows; this cannot prove the traffic "
            "uses it"
        )
    return EXIT_OK


def mailbox_check(
    host: str,
    *,
    user: str,
    folder: str = "INBOX",
    window: float = 600.0,
    factory: Callable[[str, int], Any] | None = None,
    clock: Clock | None = None,
    store: Any | None = None,
) -> int:
    """Prove the app password works, without opening a browser or printing a secret.

    The scan itself is the check: a refused login means the password is wrong or is the account
    password, and an unreachable host means the name or the network is wrong. Neither is retried
    here, because a wrong app password will not become right on the second try.
    """
    if not user.strip():
        print("--mailbox-check needs --mailbox-user", file=sys.stderr)
        return EXIT_USAGE

    # Each inbox can have its own app password. The old shared entry still works for one inbox.
    from .mailplan import mailbox_secret_for

    store_obj = store or KeyringStore()
    per_inbox = ""
    try:
        per_inbox = mailbox_secret_for(user)
    except ValueError:
        per_inbox = ""

    password = ""
    if per_inbox:
        try:
            password = store_obj.get_secret(per_inbox)
        except PasswordError:
            password = ""
    if not password:
        try:
            password = store_obj.get_secret(MAILBOX_SECRET)
        except PasswordError as exc:
            print(f"{exc.code or 'E-VAULT-NO-PASSWORD'}: {exc}", file=sys.stderr)
            ref = per_inbox or MAILBOX_SECRET
            service, name = ref.split("/", 1)
            print(
                'store the app password first: python -c "import keyring; '
                f"keyring.set_password('{service}', '{name}', '<app password>')\"",
                file=sys.stderr,
            )
            return EXIT_REFUSED

    moment = clock or SystemClock()
    options: dict[str, Any] = {
        "host": host,
        "username": user,
        "password": lambda: password,
        "folder": folder,
        "clock": moment,
    }
    if factory is not None:
        options["factory"] = factory

    box = ImapMailbox(**options)
    since = moment.now() - timedelta(seconds=window)
    try:
        codes = box.codes_since(since)
    except MailboxError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    finally:
        box.close()

    print(
        f"mailbox ok: {host} {folder}, {len(codes)} code(s) in the last {window / 60:.0f} minutes"
    )
    return EXIT_OK


def select_inboxes(inboxes: list[Any], selection: str) -> list[Any]:
    """Turn 'all', '1,3', a label or an address into the session's inboxes, in pick order."""
    from .mailplan import MailPlanError

    if selection.strip().lower() in {"all", "*"}:
        return list(inboxes)
    chosen: list[Any] = []
    for part in selection.split(","):
        token = part.strip()
        if not token:
            continue
        if token.isdigit():
            index = int(token)
            if not 1 <= index <= len(inboxes):
                raise MailPlanError(f"there is no inbox {index}; pick 1-{len(inboxes)} or all")
            chosen.append(inboxes[index - 1])
            continue
        matches = [
            inbox
            for inbox in inboxes
            if token.lower() in {inbox.address, inbox.identity, inbox.name.lower()}
        ]
        if not matches:
            raise MailPlanError(f"no inbox matches {token!r} in the list")
        chosen.append(matches[0])
    unique: list[Any] = []
    for inbox in chosen:
        if inbox.identity not in {item.identity for item in unique}:
            unique.append(inbox)
    if not unique:
        raise MailPlanError("nothing was selected")
    return unique


def mail_pick(args: argparse.Namespace, *, input_fn: Callable[[str], str] = input) -> int:
    """Choose this session's inboxes and alias trick, then save the plan. No secrets involved."""
    from .mailplan import MailPlan, MailPlanError, load_inboxes

    try:
        inboxes = load_inboxes(args.mailboxes_file)
    except MailPlanError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_USAGE

    selection = (args.mail_pick or "").strip()
    if not selection:
        for index, inbox in enumerate(inboxes, 1):
            print(f"  {index}. {inbox.name}  {inbox.address}  ({inbox.dot_capacity} dot aliases)")
        selection = (input_fn("which inboxes? (1, 1,3 or all) [1]: ") or "1").strip() or "1"

    try:
        plan = MailPlan(
            inboxes=tuple(select_inboxes(inboxes, selection)),
            trick=args.alias_trick,
        )
    except MailPlanError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_USAGE

    path = plan.save(args.mail_plan_path)
    print(plan.render())
    print(f"saved {path}")
    return EXIT_OK


def mail_plan_show(args: argparse.Namespace) -> int:
    from .mailplan import MailPlan, MailPlanError

    try:
        plan = MailPlan.load(args.mail_plan_path)
    except MailPlanError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_USAGE
    print(plan.render())
    return EXIT_OK


def session_check(
    run_id: str,
    *,
    runs_dir: Path = DEFAULT_ROOT,
    keep_profile: bool = False,
    launcher: Any = spawn,
) -> int:
    """Create a fresh run profile, show where it is, and remove it again.

    Nothing is launched: this is the directory half of isolation, the half that can be checked
    before the driver exists.
    """
    try:
        with Session(
            run_id,
            root=runs_dir,
            keep_profile=keep_profile,
            launcher=launcher,
        ) as session:
            print(f"run      {session.run_dir}")
            print(f"profile  {session.profile}")
            print(f"empty    {'yes' if not any(session.profile.iterdir()) else 'no'}")
    except SessionError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    except ValueError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE

    if keep_profile:
        print("kept     the profile is still there; it holds cookies and history, so delete it")
    else:
        print("removed  the profile, and its absence was checked")
    return EXIT_OK


def worker_plan(
    workers: int,
    *,
    proxies: int,
    available_mb: int | None = None,
    allow_risk: bool = False,
    confirm: Callable[[str], str] = input,
) -> int:
    """Print what a worker count would need, or refuse with both numbers.

    Nothing is started. This is the arithmetic half of parallelism, the half that can be checked
    before the driver and the run layer exist.
    """
    try:
        config = Concurrency(enabled=True, workers=workers)
        result = worker_plan_for(
            config,
            proxies=proxies,
            available_mb=available_mb,
            allow_risk=allow_risk,
        )
    except ConcurrencyError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    except ValueError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE

    print(result.render())
    if allow_risk and result.reserve_mb == 0:
        print("")
        print("no reserve: other programs may be pushed into swap")
        if confirm("type risk to continue: ").strip().lower() != "risk":
            print("not confirmed: nothing was started", file=sys.stderr)
            return EXIT_REFUSED
    print("nothing was started")
    return EXIT_OK


def export_events(
    run: str,
    *,
    runs_dir: Path,
    destination: Path | None = None,
    since: str | None = None,
    step: str | None = None,
) -> int:
    try:
        result = export_run(
            run,
            runs_dir=runs_dir,
            destination=destination,
            since=since,
            step=step,
        )
    except ExportError as exc:
        if exc.line is not None:
            print(f"{exc.code} (line {exc.line}): {exc}", file=sys.stderr)
        else:
            print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    print(f"exported {result.lines} event(s) to {result.path}")
    if result.skipped:
        print(f"skipped  {result.skipped} event(s) outside the filter")
    print("read it before sharing: redaction is defence in depth, not a guarantee")
    return EXIT_OK


def profile_preview(seed: str, data_dir: Path, *, as_json: bool = False) -> int:
    builder = ProfileBuilder(data_dir)
    try:
        profile = builder.build(seed)
    except ProfileError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    payload = profile.to_dict()
    payload["age"] = age_on(profile.birthdate) if profile.birthdate else None

    if as_json:
        print(json.dumps(payload, sort_keys=True))
        return EXIT_OK

    print(f"seed        {profile.seed}")
    print(f"display     {profile.display_name or '-'}")
    age = payload["age"]
    print(f"birthdate   {profile.birthdate or '-'}" + (f"  (age {age})" if age else ""))
    print(f"bio         {profile.bio or '-'}")
    print(f"avatar      {profile.avatar or '-'}")
    print(f"skipped     {', '.join(profile.skipped) or '-'}")
    return EXIT_OK


def accounts_report(path: Path, *, as_json: bool = False) -> int:
    store = AccountStore(path)
    try:
        accounts = store.accounts()
    except AccountError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    rows = masked_rows(accounts.values(), mask_address)
    if as_json:
        print(
            json.dumps(
                {"path": str(path), "accounts": rows},
                sort_keys=True,
            )
        )
        return EXIT_OK

    print(f"accounts   {path}")
    print(f"count      {len(rows)}")
    for row in rows:
        health = "-" if row["health"] is None else row["health"]
        print(
            f"  {str(row['account_id'])[:8]}  {row['platform']:<8} {row['username']:<20} "
            f"{row['address']:<30} {row['status']:<10} health {health} stage {row['warmup_stage']}"
        )
    return EXIT_OK


def _repo_root() -> Path | None:
    """The nearest directory that looks like this checkout, if any."""
    for candidate in (Path.cwd(), *Path.cwd().parents):
        if (candidate / ".git").exists() or (candidate / "pyproject.toml").exists():
            return candidate
    return None


def _keyring_provider(store: KeyringStore) -> Callable[[Account], str]:
    return lambda account: store.get_password(account.account_id)


def export_accounts(path: Path, destination: Path, *, with_secrets: bool) -> int:
    store = AccountStore(path)
    try:
        count = len(store.accounts())
    except AccountError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    provider: Callable[[Account], str] | None = None
    if with_secrets:
        try:
            provider = _keyring_provider(KeyringStore())
        except PasswordError as exc:
            print(f"{exc.code}: {exc}", file=sys.stderr)
            return EXIT_REFUSED

    try:
        store.export_csv(
            destination,
            include_secrets=with_secrets,
            secrets_provider=provider,
            forbid_root=_repo_root() if with_secrets else None,
        )
    except AccountError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED if exc.code == E_ACCOUNT_EXPORT_INSIDE_REPO else EXIT_FAILED

    suffix = " (secrets included)" if with_secrets else ""
    print(f"exported {count} account(s) to {destination}{suffix}")
    return EXIT_OK


def reveal_account(account_id: str, path: Path) -> int:
    store = AccountStore(path)
    try:
        accounts = store.accounts()
    except AccountError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    account = accounts.get(account_id)
    if account is None:
        print(f"no such account: {account_id}", file=sys.stderr)
        return EXIT_USAGE

    try:
        answer = input(f"Type the username for {account_id} to reveal its password: ")
    except EOFError:
        print("no confirmation entered", file=sys.stderr)
        return EXIT_REFUSED
    if answer.strip().casefold() != account.username.casefold():
        print("confirmation did not match; refusing", file=sys.stderr)
        return EXIT_REFUSED

    try:
        password = KeyringStore().get_password(account_id)
    except PasswordError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    print(password)
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.with_secrets and not args.export:
        print("--with-secrets only applies to --export", file=sys.stderr)
        return EXIT_USAGE

    if args.command == "export":
        if not args.argument:
            print("export needs a run id or run directory", file=sys.stderr)
            return EXIT_USAGE
        return export_events(
            args.argument,
            runs_dir=Path(args.runs_dir),
            destination=Path(args.out) if args.out else None,
            since=args.since,
            step=args.step,
        )

    if args.map_window:
        from .stepview import StepView
        from .stepwindow import WindowError, open_window

        try:
            map_state = StepMap.load_or_new(args.map_window)
        except (ValueError, OSError) as exc:
            print(f"cannot open the step map: {exc}", file=sys.stderr)
            return EXIT_USAGE
        try:
            window = open_window(StepView(map_state))
        except WindowError as exc:
            print(str(exc), file=sys.stderr)
            return EXIT_REFUSED
        print(window.run())
        return EXIT_OK

    if args.map:
        return console(args.map)

    if args.failures:
        print(render_table())
        return EXIT_OK

    if args.argument or args.out or args.since or args.step:
        print("--out, --since and --step only apply to the export command", file=sys.stderr)
        return EXIT_USAGE

    if args.report:
        return report(
            Path(args.report),
            as_json=args.json,
            strict=args.strict,
            onboarding=Path(args.onboarding) if args.onboarding else None,
        )

    if args.vault:
        return vault_report(Path(args.vault), as_json=args.json)

    if args.usernames:
        return usernames_report(Path(args.usernames), as_json=args.json)

    if args.profile_preview:
        return profile_preview(args.profile_preview, Path(args.data_dir), as_json=args.json)

    if args.egress:
        return egress_report(Path(args.egress), as_json=args.json)

    if args.egress_check:
        return egress_check(Path(args.egress_check), as_json=args.json)

    if args.mail_pick is not None:
        return mail_pick(args)

    if args.mail_plan:
        return mail_plan_show(args)

    if args.mailbox_check:
        return mailbox_check(
            args.mailbox_check,
            user=args.mailbox_user or "",
            folder=args.mailbox_folder,
        )

    if args.session_check:
        return session_check(
            args.session_check,
            runs_dir=Path(args.runs_dir),
            keep_profile=args.keep_profile,
        )

    if args.worker_plan is not None:
        return worker_plan(
            args.worker_plan,
            proxies=args.proxy_count if args.proxy_count is not None else 0,
            available_mb=args.available_mb,
            allow_risk=args.allow_memory_risk,
        )

    if args.keep_profile:
        print("--keep-profile only applies to --session-check", file=sys.stderr)
        return EXIT_USAGE

    if args.proxy_count is not None or args.available_mb is not None or args.allow_memory_risk:
        print(
            "--proxy-count, --available-mb and --allow-memory-risk only apply to --worker-plan",
            file=sys.stderr,
        )
        return EXIT_USAGE

    if args.diagnose:
        return diagnose(args.diagnose, Path(args.runs_dir))

    accounts_path = Path(args.accounts or DEFAULT_ACCOUNTS)

    if args.reveal:
        return reveal_account(args.reveal, accounts_path)

    if args.export:
        return export_accounts(accounts_path, Path(args.export), with_secrets=args.with_secrets)

    if args.accounts:
        return accounts_report(accounts_path, as_json=args.json)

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
