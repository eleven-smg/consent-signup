"""Gmail alias generation: plus tags and dot streaks.

X will send a verification code to any address that reaches a mailbox. One Gmail mailbox is
reachable at every spelling of its local part:

* ``johndoe@gmail.com`` — the address itself
* ``johndoe+shop@gmail.com`` — a plus tag; Gmail ignores everything from ``+`` onwards
* ``j.d.ohndoe@gmail.com`` — dots are ignored, any placement works
* ``john.doe+shop@gmail.com`` — both at once

So a single inbox can serve many signups without logging in anywhere else. This module hands
out those spellings predictably and refuses to hand out the same spelling twice.

The mailbox identity (what Gmail actually delivers to) is the local part with dots removed and
the plus tag dropped: ``j.d+shop@gmail.com`` and ``jd@gmail.com`` are one inbox. That identity is
useful for *matching* a message to the address that was used; it is not the deduplication key,
because two different spellings are exactly what we are trying to produce.
"""

from __future__ import annotations

import itertools
import random
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import Enum

GMAIL_DOMAINS = frozenset({"gmail.com", "googlemail.com"})


class AliasTrick(str, Enum):
    """Which Gmail spelling trick the session uses, chosen by the operator up front.

    ``DOT`` is the default: it needs no tag to remember, and a dot-streak address looks like an
    ordinary address rather than a tagged one. ``PLUS`` is the fallback when the dot variants of a
    short local part run out. ``BOTH`` is the historical behaviour: dots first, then tags.
    """

    DOT = "dot"
    PLUS = "plus"
    BOTH = "both"

    @classmethod
    def _missing_(cls, value: object) -> AliasTrick | None:
        if isinstance(value, str):
            return cls(value.lower())
        return None


#: Dot streaking multiplies by 2**(n-1). Past this length the list is not worth building, and the
#: generator falls back to plus tags only.
DOT_BASE_LIMIT = 12

_LOCAL_ALLOWED = re.compile(r"^[a-z0-9._+-]+$")
_TAG_ALLOWED = re.compile(r"[^a-z0-9]")


class AddressError(ValueError):
    """Raised when an address is not a usable Gmail address."""


@dataclass(frozen=True)
class GmailAddress:
    """A parsed Gmail address."""

    local: str
    domain: str

    @classmethod
    def parse(cls, raw: str) -> GmailAddress:
        """Parse and validate, raising :class:`AddressError` with a usable message."""
        address = raw.strip().lower()
        if address.count("@") != 1:
            raise AddressError(f"not an email address: {raw!r}")

        local, domain = address.split("@")
        if domain not in GMAIL_DOMAINS:
            raise AddressError(
                f"not a Gmail address: {raw!r} (expected one of {', '.join(sorted(GMAIL_DOMAINS))})"
            )
        if not local or not _LOCAL_ALLOWED.match(local):
            raise AddressError(f"unsupported local part: {local!r}")

        return cls(local=local, domain=domain)

    @property
    def identity(self) -> str:
        """What Gmail actually delivers to: dots removed, plus tag dropped."""
        base = self.local.split("+", 1)[0].replace(".", "")
        return f"{base}@{self.domain}"

    @property
    def bare(self) -> str:
        """The undecorated local part, no dots and no tag."""
        return self.local.split("+", 1)[0].replace(".", "")

    def with_tag(self, tag: str) -> str:
        return f"{self.bare}+{_normalise_tag(tag)}@{self.domain}"


def _normalise_tag(tag: str) -> str:
    cleaned = _TAG_ALLOWED.sub("", tag.strip().lower())
    return cleaned or "x"


def dot_variants(bare: str) -> list[str]:
    """Every dotted spelling of ``bare`` except the undotted one, in a stable order.

    ``abc`` gives ``a.bc``, ``ab.c``. ``abcde`` gives 15 spellings (2**(5-1) - 1). Long
    local parts are capped by :class:`AliasGenerator`; the full list can be enormous.
    """
    letters = list(bare)
    if len(letters) < 2:
        return []

    variants: list[str] = []
    for pattern in itertools.product((False, True), repeat=len(letters) - 1):
        out = letters[0]
        for letter, dotted in zip(letters[1:], pattern, strict=True):
            out += ("." if dotted else "") + letter
        if out != bare:
            variants.append(out)
    return variants


class AliasGenerator:
    """Yield distinct addresses that all reach one Gmail inbox.

    Order: a sample of dot-streak spellings, then plus tags from ``tags``, then generated
    numeric tags. The generator never repeats an address it has already produced.
    """

    def __init__(
        self,
        address: str,
        *,
        tags: tuple[str, ...] = (),
        seed: int = 0,
        dot_limit: int = 25,
        max_aliases: int = 1000,
        exclude: Iterable[str] = (),
        trick: AliasTrick = AliasTrick.BOTH,
    ) -> None:
        self.address = GmailAddress.parse(address)
        self.trick = AliasTrick(trick)
        self._tags = tuple(_normalise_tag(tag) for tag in tags)
        self._seed = seed
        self._dot_limit = dot_limit
        self._max_aliases = max_aliases
        self._issued: set[str] = {
            f"{self.address.local}@{self.address.domain}",
            *(item.strip().lower() for item in exclude),
        }
        self._count = 0

    def __iter__(self) -> Iterator[str]:
        return self

    def __next__(self) -> str:
        alias = self.next_alias()
        if alias is None:
            raise StopIteration
        return alias

    def next_alias(self) -> str | None:
        """Return the next unused address, or ``None`` once the budget is spent."""
        if self._count >= self._max_aliases:
            return None

        for candidate in self._candidates():
            if candidate not in self._issued:
                self._issued.add(candidate)
                self._count += 1
                return candidate
        return None

    def _candidates(self) -> Iterator[str]:
        variants = (
            dot_variants(self.address.bare)
            if self.trick is not AliasTrick.PLUS and len(self.address.bare) <= DOT_BASE_LIMIT
            else []
        )
        if variants:
            # Seeded on purpose: the same operator should get the same order after a restart.
            # This is ordering, not a secret, so a deterministic PRNG is the right tool.
            random.Random(self._seed).shuffle(variants)  # noqa: S311
            for local in variants[: self._dot_limit]:
                yield f"{local}@{self.address.domain}"

        if self.trick is AliasTrick.DOT:
            # The operator picked dots only. Running out is a visible "switch trick or add an
            # inbox", never a silent change of trick mid-session.
            return

        for tag in self._tags:
            yield self.address.with_tag(tag)

        for index in range(1, self._max_aliases + 1):
            yield self.address.with_tag(f"x{index:04d}")
