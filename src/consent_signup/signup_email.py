"""A registered address costs one address, not one run (#42).

The audited tools submit the address, hit "already in use", and either abort the run or retry the
same address forever. With an alias queue, a collision should cost exactly one entry.

Three rules shape this module:

* **The signup form is the only oracle.** There is no password-reset probe, no account-existence
  check and no second request: those are enumeration, they are noisy, and they look like an attack.
  The module has one call into the page, :meth:`SignupForm.submit_email`.
* **Detection is by page state, not by string matching at the call site.** The classifier in
  :mod:`consent_signup.browser.pages` names ``email-in-use`` once; this module compares the enum.
* **The bound is small and it pauses.** Three collisions (configurable) means the queue is not
  healthy, and the run stops with a masked list instead of spending the whole vault.

What this module does not do: submit the password, read the code, or decide that a page is
successful. It hands the reserved address and the observed state back to the step layer.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

from .accounts import Account
from .browser.pages import PageState
from .failures import lookup
from .redact import mask_address
from .vault import EmailVault

#: Three collisions is enough to show the queue is unhealthy; the issue asks for 3.
DEFAULT_MAX_ATTEMPTS = 3

#: The reason written to a vault entry the platform rejected.
REGISTERED = "registered"

E_EMAIL_IN_USE = "E-EMAIL-IN-USE"
E_VAULT_EXHAUSTED = "E-VAULT-EXHAUSTED"


class EmailStepError(RuntimeError):
    """The email step could not choose an address. ``code`` is the taxonomy code."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = lookup(code).code


class EmailInUseError(EmailStepError):
    """The attempt bound was reached. ``tried`` holds masked addresses only."""

    def __init__(self, tried: Iterable[str], *, max_attempts: int) -> None:
        masked = tuple(mask_address(address) for address in tried)
        self.tried = masked
        self.max_attempts = max_attempts
        super().__init__(
            f"{len(masked)} address(es) were already registered in {max_attempts} attempt(s): "
            + ", ".join(masked),
            code=E_EMAIL_IN_USE,
        )


class EmailQueueEmpty(EmailStepError):
    """No usable address is left in the vault."""

    def __init__(self) -> None:
        super().__init__(
            "the email queue has no usable address left; add addresses or let the alias "
            "generator fill it",
            code=E_VAULT_EXHAUSTED,
        )


class SignupForm(Protocol):
    """The one thing this module needs from the page.

    ``url`` is recorded with every attempt so a test can prove the only page opened is the signup
    form. A driver implements this with the visible browser (#6, #14).
    """

    @property
    def url(self) -> str: ...

    def submit_email(self, address: str) -> PageState: ...


@dataclass(frozen=True)
class Attempt:
    """One address, the state the page answered with, and where it happened."""

    address: str = field(repr=False)
    state: PageState
    url: str

    @property
    def masked(self) -> str:
        return mask_address(self.address)

    def to_dict(self) -> dict[str, Any]:
        return {"address": self.masked, "state": self.state.value, "url": self.url}


@dataclass(frozen=True)
class Rotation:
    """The address that got past the email step, and the attempts that led to it."""

    address: str = field(repr=False)
    state: PageState
    attempts: tuple[Attempt, ...]

    @property
    def collisions(self) -> int:
        return sum(1 for attempt in self.attempts if attempt.state is PageState.EMAIL_IN_USE)

    def to_dict(self) -> dict[str, Any]:
        return {
            "address": mask_address(self.address),
            "state": self.state.value,
            "collisions": self.collisions,
            "attempts": [attempt.to_dict() for attempt in self.attempts],
        }


class EmailStep:
    """Pick the next address, submit it, and rotate once on a registered address."""

    def __init__(
        self,
        vault: EmailVault,
        *,
        accounts: Iterable[Account] = (),
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        now: datetime | None = None,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least one")
        self.vault = vault
        self.max_attempts = max_attempts
        self.now = now
        self._registered = _registered_addresses(accounts)

    # ---------------------------------------------------------------- choosing

    def _retire(self, address: str) -> None:
        """An address already attached to a confirmed account is ``used``, never retried."""
        account_id = self._registered[address.strip().lower()]
        self.vault.mark_used(address, account=account_id, now=self.now)

    def next_address(self) -> str:
        """Reserve the next usable address, retiring any the account record already owns."""
        while True:
            address = self.vault.next_address(now=self.now)
            if address is None:
                raise EmailQueueEmpty
            if address.strip().lower() not in self._registered:
                return self.vault.reserve(address, now=self.now).address
            self._retire(address)

    # ---------------------------------------------------------------- the step

    def run(self, form: SignupForm) -> Rotation:
        """Submit addresses until one is not already registered, or the bound is reached."""
        attempts: list[Attempt] = []
        for _ in range(self.max_attempts):
            address = self.next_address()
            state = form.submit_email(address)
            attempts.append(Attempt(address=address, state=state, url=form.url))
            if state is PageState.EMAIL_IN_USE:
                self.vault.mark_failed(address, reason=REGISTERED, now=self.now)
                continue
            return Rotation(address=address, state=state, attempts=tuple(attempts))

        raise EmailInUseError(
            (attempt.address for attempt in attempts),
            max_attempts=self.max_attempts,
        )


def _registered_addresses(accounts: Iterable[Account]) -> dict[str, str]:
    """Addresses already attached to a confirmed account, mapped to that account id."""
    registered: dict[str, str] = {}
    for account in accounts:
        if account.status != "confirmed":
            continue
        for value in (account.email, account.alias_used):
            key = value.strip().lower()
            if key:
                registered.setdefault(key, account.account_id)
    return registered


__all__ = [
    "DEFAULT_MAX_ATTEMPTS",
    "E_EMAIL_IN_USE",
    "E_VAULT_EXHAUSTED",
    "REGISTERED",
    "Attempt",
    "EmailInUseError",
    "EmailQueueEmpty",
    "EmailStep",
    "EmailStepError",
    "Rotation",
    "SignupForm",
]
