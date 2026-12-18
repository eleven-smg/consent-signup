#!/usr/bin/env python3
"""Store Gmail app passwords in the OS keyring, one per inbox in data/mailboxes.txt.

Run this once, from the repository root:

    python tools/store-mailbox-secrets.py           # ask for every inbox
    python tools/store-mailbox-secrets.py --inbox 2 # ask for inbox 2 only

Inboxes are numbered in the order they appear in data/mailboxes.txt (1, 2, 3, ...).
For each inbox you will be prompted for its 16-character Gmail app password.
Nothing is echoed, nothing is written to a file, and nothing is printed back.
The password lands in Windows Credential Manager under:

    consent-signup/mailbox:<identity>

To remove one later:
    python -c "import keyring; keyring.delete_password('consent-signup', 'mailbox:<identity>')"
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from consent_signup.mailplan import load_inboxes, mailbox_secret_for  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inbox",
        type=int,
        default=0,
        help="1-based inbox number from data/mailboxes.txt (0 = ask for every inbox)",
    )
    args = parser.parse_args()

    inboxes = load_inboxes(ROOT / "data" / "mailboxes.txt")
    if not inboxes:
        print("no inboxes found in data/mailboxes.txt")
        return 1

    if args.inbox:
        if not 1 <= args.inbox <= len(inboxes):
            print(f"--inbox must be between 1 and {len(inboxes)}")
            return 2
        selected = [inboxes[args.inbox - 1]]
    else:
        selected = inboxes

    try:
        import keyring
    except ImportError:
        print("keyring is not installed; run: pip install -e '.[secrets]'")
        return 1

    stored = 0
    for inbox in selected:
        ref = mailbox_secret_for(inbox.address)
        label = f" (inbox {inboxes.index(inbox) + 1} of {len(inboxes)})" if len(inboxes) > 1 else ""
        print(f"\n{inbox.address}{label}")
        print(f"  keyring entry: {ref}")
        secret = getpass.getpass("  app password (input hidden, Enter to skip): ")
        if not secret.strip():
            print("  skipped")
            continue
        if len(secret.replace(" ", "")) != 16:
            print("  that is not a Gmail app password: app passwords have 16 letters.")
            print("  your normal Gmail password will not work here; this inbox was skipped.")
            continue
        try:
            keyring.set_password("consent-signup", ref.removeprefix("consent-signup/"), secret)
        except Exception as exc:  # noqa: BLE001 - backends vary
            print(f"  keyring refused: {exc}")
            return 1
        stored += 1
        print("  stored")

    print(f"\n{stored} app password(s) stored. Nothing was written to disk.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
