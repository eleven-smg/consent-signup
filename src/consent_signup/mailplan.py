"""Which inbox or inboxes this session uses, and which Gmail trick (#50).

The operator's question at the start of a session is simple: "which mail do I want to use?" This
module is the answer as data. One inbox, or several picked from a list, plus the alias trick for
the session - **dot** by default, **plus** as the alternative, **both** for the old behaviour.

Three rules keep it honest:

* **The picker is per session, not per account.** A plan is chosen once, written to
  ``data/mailplan.json`` and reused by everything in that session. There is no per-account override
  that would quietly mix tricks.
* **Several inboxes share the work round-robin.** Two selected inboxes alternate, so one inbox does
  not end up doing every signup while the other sits idle.
* **An alias always knows its inbox.** :class:`AddressChoice` carries the inbox identity, so the
  code reader connects to the mailbox that actually received the message - and each inbox has its
  own app password in the keyring (``consent-signup/mailbox:<identity>``), never in this file.

The plan file holds addresses and the trick only. No app password, no code, no cookie.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .aliases import AliasGenerator, AliasTrick, GmailAddress

#: Where the operator lists the inboxes they own, one per line: ``label=address`` or ``address``.
DEFAULT_MAILBOXES = Path("data/mailboxes.txt")

#: Where the session's choice lives.
DEFAULT_PLAN = Path("data/mailplan.json")

MAILPLAN_SCHEMA = 1


class MailPlanError(ValueError):
    """A mailbox list or a session plan could not be understood."""


@dataclass(frozen=True)
class Inbox:
    """One real mailbox the operator can read."""

    address: str
    label: str = ""

    def __post_init__(self) -> None:
        parsed = GmailAddress.parse(self.address)
        object.__setattr__(self, "address", f"{parsed.local}@{parsed.domain}")

    @property
    def identity(self) -> str:
        """The address Gmail delivers to, dots and tags removed."""
        return GmailAddress.parse(self.address).identity

    @property
    def name(self) -> str:
        return self.label or self.identity

    @property
    def dot_capacity(self) -> int:
        """How many dot-streak spellings this inbox has, which is what the picker should show."""
        from .aliases import DOT_BASE_LIMIT, dot_variants

        bare = GmailAddress.parse(self.address).bare
        if len(bare) > DOT_BASE_LIMIT:
            return 0
        return len(dot_variants(bare))

    def to_dict(self) -> dict[str, str]:
        return {"address": self.address, "label": self.label}

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> Inbox:
        return cls(address=str(data["address"]), label=str(data.get("label", "")))


def parse_inboxes(text: str) -> list[Inbox]:
    """Read the operator's inbox list. Blank lines and ``#`` comments are ignored."""
    inboxes: list[Inbox] = []
    seen: set[str] = set()
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        label, separator, address = line.partition("=")
        if not separator:
            label, address = "", line
        try:
            inbox = Inbox(address=address.strip(), label=label.strip())
        except Exception as exc:
            raise MailPlanError(f"line {number}: {exc}") from exc
        if inbox.identity in seen:
            raise MailPlanError(f"line {number}: {inbox.identity} is listed twice")
        seen.add(inbox.identity)
        inboxes.append(inbox)
    return inboxes


def load_inboxes(path: str | Path) -> list[Inbox]:
    source = Path(path)
    if not source.exists():
        raise MailPlanError(
            f"no inbox list at {source}. Add one Gmail address per line, or 'label=address'."
        )
    inboxes = parse_inboxes(source.read_text(encoding="utf-8"))
    if not inboxes:
        raise MailPlanError(f"{source} lists no inboxes")
    return inboxes


@dataclass
class MailPlan:
    """The session's inboxes and trick. One plan per session, no per-account override."""

    inboxes: tuple[Inbox, ...]
    trick: AliasTrick = AliasTrick.DOT

    def __post_init__(self) -> None:
        self.inboxes = tuple(self.inboxes)
        self.trick = AliasTrick(self.trick)
        if not self.inboxes:
            raise MailPlanError("a session plan needs at least one inbox")
        identities = [inbox.identity for inbox in self.inboxes]
        if len(set(identities)) != len(identities):
            raise MailPlanError("the same inbox is selected twice")

    def generator(
        self,
        *,
        seed: int = 0,
        exclude: tuple[str, ...] = (),
        dot_limit: int = 25,
        max_aliases: int = 1000,
    ) -> MailGenerator:
        return MailGenerator(
            self, seed=seed, exclude=exclude, dot_limit=dot_limit, max_aliases=max_aliases
        )

    def render(self) -> str:
        lines = [f"session mail plan: {len(self.inboxes)} inbox(es), trick {self.trick.value}"]
        for index, inbox in enumerate(self.inboxes, 1):
            lines.append(
                f"  {index}. {inbox.name}  {inbox.address}  ({inbox.dot_capacity} dot aliases)"
            )
        return "\n".join(lines)

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": MAILPLAN_SCHEMA,
            "trick": self.trick.value,
            "inboxes": [inbox.to_dict() for inbox in self.inboxes],
        }

    def save(self, path: str | Path = DEFAULT_PLAN) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        return target

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> MailPlan:
        inboxes_data = data.get("inboxes")
        if not isinstance(inboxes_data, list):
            inboxes_data = []
        inboxes = tuple(Inbox.from_dict(item) for item in inboxes_data)
        trick = data.get("trick", "dot")
        return cls(inboxes=inboxes, trick=AliasTrick(str(trick)))

    @classmethod
    def load(cls, path: str | Path = DEFAULT_PLAN) -> MailPlan:
        target = Path(path)
        if not target.exists():
            raise MailPlanError(f"no session mail plan at {target}; run --mail-pick first")
        return cls.from_dict(json.loads(target.read_text(encoding="utf-8")))


@dataclass(frozen=True)
class AddressChoice:
    """One alias and the inbox that will receive its mail."""

    alias: str
    inbox: Inbox

    @property
    def identity(self) -> str:
        return self.inbox.identity


class MailGenerator:
    """Hand out aliases across the selected inboxes, round-robin, never repeating one."""

    def __init__(
        self,
        plan: MailPlan,
        *,
        seed: int = 0,
        exclude: tuple[str, ...] = (),
        dot_limit: int = 25,
        max_aliases: int = 1000,
    ) -> None:
        self.plan = plan
        self._generators = [
            AliasGenerator(
                inbox.address,
                seed=seed + index,
                dot_limit=dot_limit,
                max_aliases=max_aliases,
                exclude=exclude,
                trick=plan.trick,
            )
            for index, inbox in enumerate(plan.inboxes)
        ]
        self._next = 0
        self._issued: list[AddressChoice] = []

    @property
    def issued(self) -> tuple[AddressChoice, ...]:
        return tuple(self._issued)

    def next_address(self) -> AddressChoice | None:
        """The next alias, alternating inboxes. ``None`` when every inbox is spent."""
        count = len(self._generators)
        for offset in range(count):
            index = (self._next + offset) % count
            alias = self._generators[index].next_alias()
            if alias is not None:
                self._next = (index + 1) % count
                choice = AddressChoice(alias=alias, inbox=self.plan.inboxes[index])
                self._issued.append(choice)
                return choice
        return None


def mailbox_secret_for(address: str) -> str:
    """The keyring ref for one inbox's app password.

    Each inbox has its own app password, because each Google account issues its own. The ref is
    derived from the inbox identity, so an alias and its inbox resolve to the same entry. The old
    shared ``consent-signup/mailbox`` entry remains as the single-inbox fallback.
    """
    identity = GmailAddress.parse(address).identity
    return f"consent-signup/mailbox:{identity}"


__all__ = [
    "DEFAULT_MAILBOXES",
    "DEFAULT_PLAN",
    "MAILPLAN_SCHEMA",
    "AddressChoice",
    "AliasTrick",
    "Inbox",
    "MailGenerator",
    "MailPlan",
    "MailPlanError",
    "load_inboxes",
    "mailbox_secret_for",
    "parse_inboxes",
]
