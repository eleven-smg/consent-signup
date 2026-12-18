"""``consent-browser``: name a page state, check the selector list, rehearse, then drive.

Everything except ``drive`` is offline: the state classifier (#6), the selector checklist
(#14) and a scripted walk that proves take-over and resume. ``drive`` opens one headed window
and runs the email step. It stops before submit unless ``--submit`` is passed, and even then
the consent gate must grant the action.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from ..captcha_policy import (
    CAPTCHA_SECRET,
    DEFAULT_CAPTCHA_SETTINGS,
    E_CAPTCHA_KEY,
    CaptchaError,
    CaptchaMode,
    CaptchaSettings,
)
from ..consent import ActionKind, ConsentGate
from ..egress_health import E_EGRESS_CONFIG, EgressHealthError, read_config
from ..identities import (
    DEFAULT_MAX_PROFILES,
    DEFAULT_PROFILES_ROOT,
    IdentityError,
    IdentityRegistry,
    render_identities,
)
from ..identities import DEFAULT_STATE as DEFAULT_IDENTITIES
from ..session import DEFAULT_ROOT, Session, SessionError
from ..state import STEPS, Run
from .captcha import CaptchaObservation, detect_captcha, render_captcha_detection
from .driver import (
    DEFAULT_TIMEOUT_MS,
    SIGNUP_URL,
    PlaywrightDriver,
    StepResult,
    render_step,
    run_email_step,
    with_screenshot,
)
from .errors import E_BROWSER_SCRIPT, E_HEADLESS, BrowserError
from .fields import Field, FieldMoved, render_matches, require, resolve
from .pages import PageSignal, classify, render_verdict
from .record import render_record, run_recorder
from .rehearse import STEP_ACTIONS, RehearsalScript, render_report, run_rehearsal
from .selectors import SELECTORS, ready_count, require_ready, selectors_for
from .solver import (
    DEFAULT_EXTENSION_DIR,
    require_auto_ready,
    verify_extension,
)

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_REFUSED = 3


def _add_headless(parser: argparse.ArgumentParser) -> None:
    """Accept ``--headless`` so the refusal is a typed answer, not an argparse typo.

    The flag exists only to be refused: accepting it as an argument means the operator gets
    ``E-HEADLESS`` and the reason, instead of ``unrecognized arguments`` and a hunt for a typo.
    """
    parser.add_argument(
        "--headless",
        action="store_true",
        help="refused: this tool always opens a visible window (E-HEADLESS)",
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="consent-browser",
        description=(
            "Inspect the step map and page states offline, or drive the email step in one "
            "headed window."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    steps = sub.add_parser("steps", help="print the step map and the selector checklist")
    steps.add_argument("--json", action="store_true")
    steps.add_argument(
        "--require-ready",
        action="store_true",
        help="exit 3 with E-BROWSER-SELECTOR unless every selector is verified",
    )

    classify_cmd = sub.add_parser("classify", help="name the state of one page signal")
    classify_cmd.add_argument("path", nargs="?", default="-", help="JSON file, or - for stdin")
    classify_cmd.add_argument("--json", action="store_true")

    captcha = sub.add_parser(
        "captcha", help="detect a challenge in one page observation; makes no network call"
    )
    captcha.add_argument("path", nargs="?", default="-", help="JSON file, or - for stdin")
    captcha.add_argument("--json", action="store_true")

    captcha_mode = sub.add_parser(
        "captcha-mode", help="show or save the CAPTCHA switch; never starts a solver"
    )
    captcha_mode.add_argument("--settings", default=str(DEFAULT_CAPTCHA_SETTINGS))
    captcha_mode.add_argument("--set", dest="mode", choices=[item.value for item in CaptchaMode])
    captcha_mode.add_argument(
        "--check", action="store_true", help="check auto prerequisites without starting a run"
    )
    captcha_mode.add_argument("--extension", default=str(DEFAULT_EXTENSION_DIR))
    captcha_mode.add_argument("--json", action="store_true")

    captcha_extension = sub.add_parser(
        "captcha-extension", help="verify every pinned extension file; does not load it"
    )
    captcha_extension.add_argument("path", nargs="?", default=str(DEFAULT_EXTENSION_DIR))
    captcha_extension.add_argument("--json", action="store_true")

    rehearse = sub.add_parser("rehearse", help="walk a scripted page sequence")
    rehearse.add_argument("path", help="rehearsal script JSON")
    rehearse.add_argument("--json", action="store_true")

    fields_cmd = sub.add_parser("fields", help="resolve page fields without reading their labels")
    fields_cmd.add_argument("path", nargs="?", default="-", help="JSON file, or - for stdin")
    fields_cmd.add_argument("--locale", default="", help="override the locale in the file")
    fields_cmd.add_argument(
        "--require",
        default="",
        help="comma-separated field names that must be found, e.g. email,password",
    )
    fields_cmd.add_argument(
        "--strict",
        action="store_true",
        help="refuse when a field resolves only by a visible label",
    )
    fields_cmd.add_argument("--json", action="store_true")

    drive = sub.add_parser(
        "drive", help="open one headed window and run the email step up to submit"
    )
    drive.add_argument("--url", default=SIGNUP_URL, help="the page to open")
    drive.add_argument(
        "--fill", default="", help="the address to type; nothing is typed when empty"
    )
    drive.add_argument(
        "--submit", action="store_true", help="press Continue once, with a consent action"
    )
    drive.add_argument(
        "--run-id", default="", help="run directory name (default drive-<date>-<time>)"
    )
    drive.add_argument("--root", default=str(DEFAULT_ROOT), help="where run directories live")
    drive.add_argument(
        "--keep-profile",
        action="store_true",
        help="keep the profile after the run; it then holds live cookies",
    )
    drive.add_argument("--screenshot", default="", help="write a PNG after the step")
    drive.add_argument(
        "--captcha-settings",
        default=str(DEFAULT_CAPTCHA_SETTINGS),
        help="the saved CAPTCHA switch; auto refuses before the window opens",
    )
    drive.add_argument(
        "--captcha-extension",
        default=str(DEFAULT_EXTENSION_DIR),
        help="the pinned extension directory checked when auto is saved",
    )
    drive.add_argument(
        "--egress-config",
        default="",
        help="prove the route in this JSON file before opening the window",
    )
    drive.add_argument(
        "--timeout", type=float, default=DEFAULT_TIMEOUT_MS / 1000, help="seconds per wait"
    )
    drive.add_argument("--json", action="store_true")
    _add_headless(drive)
    record = sub.add_parser(
        "record",
        help="keep one window open and save the structure of each page you reach",
    )
    record.add_argument("--url", default=SIGNUP_URL, help="the page to open")
    record.add_argument(
        "--out", default="", help="capture directory (default <root>/record-<date>-<time>)"
    )
    record.add_argument(
        "--run-id", default="", help="run directory name (default record-<date>-<time>)"
    )
    record.add_argument("--root", default=str(DEFAULT_ROOT), help="where run directories live")
    record.add_argument("--minutes", type=float, default=10.0, help="how long the window stays up")
    record.add_argument("--poll", type=float, default=1.5, help="seconds between page reads")
    record.add_argument(
        "--settle", type=int, default=2, help="reads that must agree before a page is saved"
    )
    record.add_argument("--json", action="store_true")
    _add_headless(record)

    profiles = sub.add_parser(
        "profiles",
        help="list, reserve, reset or open one isolated browser profile per account",
    )
    profiles.add_argument(
        "action",
        nargs="?",
        default="list",
        choices=["list", "reserve", "reset", "open"],
        help="what to do with the registry (default list)",
    )
    profiles.add_argument("account", nargs="?", default="", help="account id")
    profiles.add_argument(
        "--state", default=str(DEFAULT_IDENTITIES), help="where the registry lives"
    )
    profiles.add_argument(
        "--root", default=str(DEFAULT_PROFILES_ROOT), help="where profile directories live"
    )
    profiles.add_argument(
        "--proxy", default="", help="the proxy label this profile was created with"
    )
    profiles.add_argument(
        "--max-profiles", type=int, default=DEFAULT_MAX_PROFILES, help="hard cap on profiles"
    )
    profiles.add_argument("--all", action="store_true", help="reset every profile")
    profiles.add_argument(
        "--minutes", type=float, default=30.0, help="how long `open` keeps the window up"
    )
    profiles.add_argument("--json", action="store_true")
    return parser


def _read_json(path: str) -> Any:
    try:
        text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise BrowserError(f"no such file: {path}", code=E_BROWSER_SCRIPT) from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise BrowserError(f"not valid JSON: {exc}", code=E_BROWSER_SCRIPT) from exc


def _steps(args: argparse.Namespace) -> int:
    if args.json:
        payload = {
            "steps": [
                {
                    "step": step,
                    "action": STEP_ACTIONS[step],
                    "selectors": [item.to_dict() for item in selectors_for(step)],
                }
                for step in STEPS
            ],
            "ready": ready_count()[0],
            "total": ready_count()[1],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(f"{'step':<13} {'selectors':>9} {'verified':>8}  action")
        for step in STEPS:
            items = selectors_for(step)
            verified = sum(1 for item in items if item.ready)
            print(f"{step:<13} {len(items):>9} {verified:>8}  {STEP_ACTIONS[step]}")
        ready, total = ready_count()
        print()
        print(f"selectors: {ready} of {total} verified")
        for item in SELECTORS:
            if not item.ready:
                print(f"  unverified  {item.step:<13} {item.name:<24} {item.description}")
        print("a live drive needs every selector for its step (the email step has both)")

    if args.require_ready:
        try:
            for step in STEPS:
                require_ready(step)
        except BrowserError as exc:
            print(f"{exc}", file=sys.stderr)
            return EXIT_REFUSED
    return EXIT_OK


def _classify(args: argparse.Namespace) -> int:
    try:
        signal = PageSignal.from_dict(_read_json(args.path))
    except (ValueError, BrowserError) as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE

    verdict = classify(signal)
    if args.json:
        print(json.dumps(verdict.to_dict(), sort_keys=True))
    else:
        print(render_verdict(verdict))
    return (
        EXIT_REFUSED if (verdict.needs_takeover or verdict.is_unknown or verdict.stops) else EXIT_OK
    )


def _captcha(args: argparse.Namespace) -> int:
    try:
        observation = CaptchaObservation.from_dict(_read_json(args.path))
    except (ValueError, BrowserError) as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE

    detection = detect_captcha(observation)
    if args.json:
        print(json.dumps(detection.to_dict(), indent=2, sort_keys=True))
    else:
        print(render_captcha_detection(detection))
    return EXIT_REFUSED if detection.blocked else EXIT_OK


def _captcha_mode(args: argparse.Namespace) -> int:
    saved = False
    checked = False
    pinned = None
    try:
        settings = CaptchaSettings.load_or_default(Path(args.settings))
        if args.mode:
            settings = settings.with_mode(args.mode)
            settings.save(Path(args.settings))
            saved = True
        if args.check:
            checked = True
            if settings.mode is CaptchaMode.AUTO:
                try:
                    from ..passwords import KeyringStore

                    secrets = KeyringStore()
                except Exception as exc:  # noqa: BLE001 - keyring backends vary
                    raise CaptchaError(
                        f"auto needs a solver key in the vault at {CAPTCHA_SECRET}; "
                        "the saved mode was not changed",
                        code=E_CAPTCHA_KEY,
                    ) from exc
                pinned = require_auto_ready(
                    settings,
                    headless=False,
                    secrets=secrets,
                    extension_dir=Path(args.extension),
                )
            else:
                pinned = require_auto_ready(
                    settings,
                    headless=False,
                    secrets=None,
                    extension_dir=Path(args.extension),
                )
    except CaptchaError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except (OSError, ValueError) as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE

    payload: dict[str, Any] = {
        **settings.to_dict(),
        "settings_path": args.settings,
        "saved": saved,
        "checked": checked,
        "ready": checked,
        "provider_wired": False,
    }
    if pinned is not None:
        payload["extension"] = pinned.to_dict()
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(f"captcha.solve  {settings.mode.value}")
        print(f"max_solves     {settings.max_solves}")
        print(f"failures       {settings.max_consecutive_failures} consecutive")
        print(f"settings       {args.settings}" + (" (saved)" if saved else ""))
        if checked:
            if settings.mode is CaptchaMode.AUTO and pinned is not None:
                print(f"extension      pinned {pinned.version}; auto prerequisites are present")
            else:
                print(f"{settings.mode.value:<13} no key, extension or network call needed")
        print("provider       not wired; no solving or token injection is available")
    return EXIT_OK


def _captcha_extension(args: argparse.Namespace) -> int:
    try:
        pinned = verify_extension(Path(args.path))
    except CaptchaError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_REFUSED
    if args.json:
        print(json.dumps(pinned.to_dict(), indent=2, sort_keys=True))
    else:
        print(f"pinned  {pinned.version}  {len(pinned.files)} files  {pinned.path}")
        print("verification only; the extension was not loaded and no browser was opened")
    return EXIT_OK


def _auto_settings(args: argparse.Namespace) -> CaptchaSettings:
    """Load the saved switch and prove auto prerequisites before any browser is opened."""
    settings = CaptchaSettings.load_or_default(Path(args.captcha_settings))
    if settings.mode is not CaptchaMode.AUTO:
        return settings
    try:
        from ..passwords import KeyringStore

        secrets = KeyringStore()
    except Exception as exc:  # noqa: BLE001 - keyring backends vary
        raise CaptchaError(
            f"auto needs a solver key in the vault at {CAPTCHA_SECRET}; "
            "the saved mode was not changed",
            code=E_CAPTCHA_KEY,
        ) from exc
    require_auto_ready(
        settings,
        headless=False,
        secrets=secrets,
        extension_dir=Path(args.captcha_extension),
    )
    return settings


def _rehearse(args: argparse.Namespace) -> int:
    try:
        script = RehearsalScript.from_dict(_read_json(args.path))
    except (ValueError, BrowserError) as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE

    report = run_rehearsal(script)
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
    else:
        print(render_report(report))
    return EXIT_OK if report.ok else EXIT_REFUSED


def _fields(args: argparse.Namespace) -> int:
    try:
        payload = _read_json(args.path)
        if isinstance(payload, dict):
            locale = args.locale or str(payload.get("locale", "en"))
            raw = payload.get("fields", [])
        else:
            locale = args.locale or "en"
            raw = payload
        if not isinstance(raw, list):
            raise ValueError("fields must be a list")
        fields = [Field.from_dict(item) for item in raw]
        names = tuple(name.strip() for name in args.require.split(",") if name.strip())
        if names:
            matches = require(fields, locale=locale, names=names, strict=args.strict)
        else:
            matches = resolve(fields, locale=locale, strict=args.strict)
    except ValueError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE
    except FieldMoved as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except BrowserError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE

    if args.json:
        print(
            json.dumps(
                {
                    "locale": locale,
                    "fields": {name: match.to_dict() for name, match in matches.items()},
                },
                indent=2,
                sort_keys=True,
            )
        )
    else:
        print(render_matches(matches, locale=locale))
    return EXIT_OK


def _record(args: argparse.Namespace) -> int:
    """Open one window and save the structure of every settled page the operator reaches."""
    if args.minutes <= 0 or args.poll <= 0 or args.settle < 1:
        print("--minutes, --poll and --settle must be positive", file=sys.stderr)
        return EXIT_USAGE

    run_id = args.run_id or time.strftime("record-%Y%m%d-%H%M%S")
    target = Path(args.out) if args.out else Path(args.root) / run_id / "captures"
    try:
        with Session(run_id, root=Path(args.root), keep_profile=False) as session:
            driver = PlaywrightDriver.launch(profile_dir=session.profile, headless=False)
            try:
                driver.open(args.url)
                result = run_recorder(
                    driver,
                    target,
                    minutes=args.minutes,
                    poll=args.poll,
                    settle=args.settle,
                )
            finally:
                # Close before the session removes the profile: Windows keeps Crashpad files open
                # until the browser is gone, and a failed cleanup would mask the real error.
                driver.close()
    except SessionError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    except BrowserError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except ValueError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE

    if args.json:
        print(
            json.dumps(
                {
                    "directory": str(target),
                    "count": result.count,
                    "polls": result.polls,
                    "captures": [item.to_dict() for item in result.captures],
                },
                indent=2,
                sort_keys=True,
            )
        )
    else:
        print(render_record(result, target))
    return EXIT_OK


def _default_run_id() -> str:
    """A fresh directory name, so a new run never reuses another run's cookies."""
    return time.strftime("drive-%Y%m%d-%H%M%S")


def _drive(args: argparse.Namespace) -> int:
    if args.submit and not args.fill.strip():
        print("--submit needs --fill", file=sys.stderr)
        return EXIT_USAGE

    timeout_ms = max(1, int(args.timeout * 1000))
    try:
        settings = _auto_settings(args)
    except CaptchaError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except (OSError, ValueError) as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE

    proxy: dict[str, str] | None = None
    if args.egress_config:
        try:
            health = read_config(Path(args.egress_config))
        except ValueError as exc:
            print(f"{exc}", file=sys.stderr)
            return EXIT_USAGE
        except EgressHealthError as exc:
            print(f"{exc}", file=sys.stderr)
            return EXIT_USAGE if exc.code == E_EGRESS_CONFIG else EXIT_REFUSED
        proxy = health.choice.playwright_proxy()
        line = f"egress     {health.label}  {health.exit.ip} {health.exit.country or '?'}"
        print(line, file=sys.stderr if args.json else sys.stdout)

    run_id = args.run_id or _default_run_id()
    try:
        with Session(
            run_id,
            root=Path(args.root),
            keep_profile=args.keep_profile,
        ) as session:
            result = _drive_step(
                args,
                profile=session.profile,
                timeout_ms=timeout_ms,
                proxy=proxy,
                captcha_mode=settings.mode.value,
            )
    except SessionError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    except BrowserError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except ValueError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE

    if args.json:
        print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
    else:
        print(render_step(result))
    return EXIT_OK if result.ready else EXIT_REFUSED


def _drive_step(
    args: argparse.Namespace,
    *,
    profile: Path,
    timeout_ms: int,
    proxy: dict[str, str] | None = None,
    captcha_mode: str = "manual",
) -> StepResult:
    """Open the one window for this run, run the step, and close it before teardown."""
    driver = None
    try:
        driver = PlaywrightDriver.launch(
            profile_dir=profile, headless=False, timeout_ms=timeout_ms, proxy=proxy
        )
        if args.submit:
            run = Run()
            run.captcha_mode = captcha_mode
            run.start()
            gate = ConsentGate()
            action = gate.ask(run=run, step="email", kind=ActionKind.SUBMIT)
            result = run_email_step(
                driver,
                url=args.url,
                address=args.fill,
                submit=True,
                run=run,
                gate=gate,
                action=action,
                timeout_ms=timeout_ms,
            )
        else:
            result = run_email_step(driver, url=args.url, address=args.fill, timeout_ms=timeout_ms)
        if args.screenshot:
            driver.screenshot(Path(args.screenshot))
            result = with_screenshot(result, args.screenshot)
        return result
    finally:
        if driver is not None:
            driver.close()


def _profiles(args: argparse.Namespace) -> int:
    """List, reserve, reset or debug-open one profile per account (#34)."""
    try:
        registry = IdentityRegistry.load(args.state, max_profiles=args.max_profiles)
    except IdentityError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_REFUSED

    if args.action == "list":
        if args.json:
            payload = {
                "state": str(registry.path),
                "count": len(registry),
                "max_profiles": registry.max_profiles,
                "identities": [item.to_dict() for item in registry],
            }
            print(json.dumps(payload, indent=2))
        else:
            print(render_identities(registry))
        return EXIT_OK

    if args.action == "reset":
        if args.all:
            removed = registry.reset_all()
            print(f"reset {removed} profile(s); {len(registry)} remain")
            return EXIT_OK
        if not args.account:
            print("profiles reset needs an account id, or --all", file=sys.stderr)
            return EXIT_USAGE
        if not registry.reset(args.account):
            print(f"no profile is registered for {args.account!r}", file=sys.stderr)
            return EXIT_REFUSED
        print(f"reset {args.account}")
        return EXIT_OK

    if not args.account:
        print(f"profiles {args.action} needs an account id", file=sys.stderr)
        return EXIT_USAGE

    try:
        if args.action == "reserve":
            identity = registry.reserve(
                args.account, profiles_root=Path(args.root), proxy=args.proxy
            )
            if args.json:
                print(json.dumps(identity.to_dict(), indent=2))
            else:
                print(f"reserved {identity.account_id} at {identity.profile}")
            return EXIT_OK

        identity = registry.require(args.account)
    except IdentityError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_REFUSED

    return _open_profile(identity.path, minutes=args.minutes)


def _open_profile(profile: Path, *, minutes: float) -> int:
    """Open one profile visibly for inspection, and close it when the operator does.

    No run starts, nothing is filled and nothing is submitted. The window is bounded by
    ``minutes`` so an abandoned terminal cannot leave a browser up forever.
    """
    from ..clock import SystemClock

    clock = SystemClock()
    driver = None
    try:
        driver = PlaywrightDriver.launch(profile_dir=profile, headless=False)
        print(f"profile: {profile}")
        print("this is inspection only; nothing is filled and nothing is submitted")
        print("close the window (or wait for the timer) to finish")
        deadline = clock.monotonic() + max(0.1, minutes) * 60.0
        while clock.monotonic() < deadline and driver.alive():
            clock.sleep(0.5)
        return EXIT_OK
    except BrowserError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_REFUSED
    finally:
        if driver is not None:
            driver.close()


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if getattr(args, "headless", False):
        # Refused before any dispatch, so no command can reach Playwright with an invisible window.
        print(
            f"{E_HEADLESS}: this tool never runs headless - the window must stay visible so you "
            "can see and stop what is happening. Start it headed and minimise the window instead."
        )
        return EXIT_USAGE
    if args.command == "steps":
        return _steps(args)
    if args.command == "classify":
        return _classify(args)
    if args.command == "captcha":
        return _captcha(args)
    if args.command == "captcha-mode":
        return _captcha_mode(args)
    if args.command == "captcha-extension":
        return _captcha_extension(args)
    if args.command == "rehearse":
        return _rehearse(args)
    if args.command == "fields":
        return _fields(args)
    if args.command == "record":
        return _record(args)
    if args.command == "profiles":
        return _profiles(args)
    return _drive(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
