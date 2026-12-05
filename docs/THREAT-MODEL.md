# Threat model

What this project holds, who could take it, and what stops them. It is deliberately small: the tool
runs on one machine, talks to a mailbox and a browser, and keeps its state in the working directory.

The structure is: **asset → adversary → entry point → control → gap → issue**. A gap with no issue is
either fixed here or listed under [accepted threats](#accepted-threats) with the reason.

This page is about code and data. The policy boundary — what the tool will not do at all — is
[SAFETY.md](SAFETY.md). The reporting rules are [SECURITY.md](../SECURITY.md), and they stay
consistent with this model: anything listed here as a gap is in scope for a private report.

## The six assets

| Asset | Adversary | Entry point | Existing control | Gap | Issue |
| --- | --- | --- | --- | --- | --- |
| **Mailbox password or app password** | Malicious dependency; a shared machine; a contributor pasting a config | A config file, a log line, an export | OS keyring only; plaintext and fail backends refused with `E-VAULT-PLAINTEXT`; no secret in any config field ([VAULT.md](VAULT.md)) | The IMAP reader and the app-password flow are not built, so nothing yet proves a real mailbox login keeps the secret out of the exception path | #17 |
| **The OTP, between inbox and form** | Anyone reading the log or the terminal scrollback; a screenshot in an issue | The code is a short string that looks harmless | Redactor masks codes on write and on read; the design never stores a code in the checkpoint; `E-OTP-EXPIRED`/`E-OTP-INVALID` record that a code arrived, never the code | The reader that holds a code for one window and discards it is not built | #18 |
| **The new account's password, before the operator saves it** | A crash dump; another process on the same machine; a log of the form fill | Process memory, the clipboard, a debug print | Generated locally, written straight to the keyring, and only a reference reaches the account record | No zeroing and no clipboard timeout. Listed as accepted below, because Python cannot promise either | accepted |
| **The checkpoint directory** (`.runs/<id>/checkpoint.json`) | A shared machine; a backup or sync folder | A readable JSON file | Owner-only permissions, atomic write, an allow-list of keys, `strict=True` rejects an unknown field, and a test asserts no credential word can appear | Deleting a run does not yet remove its keyring references, so a deleted account can leave a live secret behind | #16 |
| **The redacted JSONL log** (`.runs/<id>/events.jsonl`) | A contributor pasting a log into an issue; a support bundle | Any log sink | The filter runs on write **and** on read, with a test per sink | A new sink can bypass the filter: a Playwright trace, a screenshot or a live view streams raw page content, and the browser layer is not built | #43 |
| **The repository history itself** | A future contributor; a copy-paste of a working config; CI | `git add -A`, a PR body, an issue comment | `gitleaks` on every push and pull request, plus a pre-commit hook; no runtime downloads | Actions are pinned by tag, not by commit SHA, and a credential pasted into an issue comment is not scanned at all | #13 |

## The adversaries

| Adversary | What they want | What they can reach | What stops them |
| --- | --- | --- | --- |
| **A malicious dependency** | Read the keyring, exfiltrate a code | Any Python import; the network | One runtime dependency (`tzdata`, Windows only) and four optional extras, all lower-bound pinned; no runtime fetch; CI runs with `permissions: contents: read`. An audit is still manual. |
| **A shared machine** | Read another user's keyring entries | The OS credential store | Keyring entries are per OS user; nothing is written to a world-readable path. A same-user process is out of reach of any application. |
| **A contributor pasting a log** | Help with a bug, accidentally leak | An issue, a PR body | Redaction on write and on read; `FAILURES.md` messages are checked for addresses and codes; the diagnostics bundle blanks input values and strips query strings. |
| **A supply-chain compromise in CI** | Run code with the repository token | The workflow, the cache | `contents: read` only, no publish step, no secret in the workflow, `gitleaks` on the tree. Tag-pinned actions are the remaining exposure. |
| **The platform** | Detect and block automation | The browser session | Not an adversary in the confidentiality sense. The tool is visible on purpose; see [accepted threats](#accepted-threats). |
| **A proxy operator** | Read traffic | The TLS stream | TLS is end to end; a proxy sees hosts and volumes, not credentials. No proxy is required at all in `direct` mode. |

## Accepted threats

These are real, and deliberately not fixed. Each one has a reason, not an excuse.

| Accepted threat | Why it is accepted |
| --- | --- |
| **The password sits in process memory and possibly on the clipboard** | Python cannot guarantee zeroing, and the operator may need to copy the password to sign in by hand. The window is the run; the alternative is not storing a password at all, which the product requires. |
| **A same-user process can read the keyring** | The OS credential store is the boundary. Defending against a process running as the same user is not something an application can do; it is the operating system's job. |
| **Platform detection** | The tool is headed and visible by design. Being seen is not a breach; it is the premise. |
| **A locked keyring blocks the run** | `E-VAULT-LOCKED` pauses and waits. Prompting for a passphrase to work around it would create a second store and a second place to leak. |
| **A screenshot the operator takes** | Out of scope: the operator's own screen. The tool never captures one into the run directory. |
| **An issue comment containing a credential** | GitHub does not run a scanner on comments. The rule is in [SECURITY.md](../SECURITY.md): rotate first, report privately, and never paste the value. |

## What is out of scope for a report

[SECURITY.md](../SECURITY.md) already says it: "automation is against the terms" is a policy
question, detection is expected, and a report that needs the operator's own credentials first is not
a vulnerability. This model does not contradict that page; it explains why each limit is where it is.

## Review

Policies and dependencies change. This page is reviewed quarterly, and whenever a new sink, a new
dependency or a new secret is added — whichever comes first. The date of the last review is the date
of the commit that touched it.
