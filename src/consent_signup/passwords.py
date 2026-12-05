"""Password generation and the supplied-pool vault.

Two ways to get a password:

* **generated** — a local policy, no network call.
* **pool** — ``data/passwords.txt``, the operator's own list, assigned in shuffled rounds.

A round uses every entry once before any entry is used twice. Ten entries across fifty accounts
therefore produce five complete rounds, each entry used exactly five times. ``allow_reuse`` is on
by default because a supplied pool exists to be used; the cost is that reused passwords link those
accounts, so one warning per run says so.

The pool file is read-only. The state sidecar records indices and use counts, never passwords.
The value itself goes to the OS keyring; the account record stores only a reference.
"""

from __future__ import annotations

import importlib
import json
import os
import random
import secrets
import tempfile
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

PASSWORD_SCHEMA = 1
DEFAULT_LENGTH = 20
MIN_LENGTH = 16
SERVICE = "consent-signup"

E_PASSWORD_POOL_EMPTY = "E-PASSWORD-POOL-EMPTY"
E_PASSWORD_POLICY = "E-PASSWORD-POLICY"
E_VAULT_NO_KEYRING = "E-VAULT-NO-KEYRING"
E_VAULT_NO_PASSWORD = "E-VAULT-NO-PASSWORD"
E_VAULT_PLAINTEXT = "E-VAULT-PLAINTEXT"

#: Backends that store the secret in a file with no encryption, or store nothing at all.
#: ``keyring`` falls back to these on some systems without saying so, so the backend name is
#: checked instead of trusting the library default.
PLAINTEXT_BACKENDS: frozenset[str] = frozenset(
    {
        "keyring.backends.fail.Keyring",
        "keyring.backends.null.Keyring",
        "keyrings.alt.file.PlaintextKeyring",
    }
)


def backend_name(backend: Any) -> str:
    """``module.ClassName`` for a keyring backend, without importing keyring."""
    kind = type(backend)
    return f"{kind.__module__}.{kind.__qualname__}"


def is_plaintext_backend(backend: Any) -> bool:
    """True when the backend would write the secret unencrypted, or cannot store it at all."""
    name = backend_name(backend)
    return name in PLAINTEXT_BACKENDS or "plaintext" in name.lower()


# No O/0, I/l/1, quotes or backslashes: a password that cannot be read aloud or typed twice is a
# password the operator will write on a sticky note.
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
DIGITS = "23456789"
SYMBOLS = "!@#$%^&*()-_=+[]{};:,.?"


class PasswordError(RuntimeError):
    """A password cannot be generated, assigned or stored."""

    code = E_PASSWORD_POLICY

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code or type(self).code


class PasswordPoolEmpty(PasswordError):
    """The pool is spent and ``on_empty`` is ``stop``."""

    code = E_PASSWORD_POOL_EMPTY


class VaultUnavailable(PasswordError):
    """No keyring backend, or the backend rejected the request."""

    code = E_VAULT_NO_KEYRING


@dataclass(frozen=True)
class PasswordPolicy:
    """The generated-password policy from #38."""

    length: int = DEFAULT_LENGTH
    min_letters: int = 2
    min_digits: int = 2
    min_symbols: int = 1

    def __post_init__(self) -> None:
        if self.length < MIN_LENGTH:
            raise ValueError(f"password length must be at least {MIN_LENGTH}")
        if min(self.min_letters, self.min_digits, self.min_symbols) < 0:
            raise ValueError("required character counts must not be negative")
        if self.min_letters + self.min_digits + self.min_symbols > self.length:
            raise ValueError("required character counts exceed the password length")

    def generate(self, rng: random.Random | None = None) -> str:
        chooser = rng or secrets.SystemRandom()
        required = [
            *(chooser.choice(LETTERS) for _ in range(self.min_letters)),
            *(chooser.choice(DIGITS) for _ in range(self.min_digits)),
            *(chooser.choice(SYMBOLS) for _ in range(self.min_symbols)),
        ]
        alphabet = LETTERS + DIGITS + SYMBOLS
        chars = required + [chooser.choice(alphabet) for _ in range(self.length - len(required))]
        chooser.shuffle(chars)
        return "".join(chars)


def generate_password(
    policy: PasswordPolicy | None = None, rng: random.Random | None = None
) -> str:
    return (policy or PasswordPolicy()).generate(rng)


@dataclass(frozen=True)
class Assignment:
    """One password handed to one account."""

    password: str
    source: str
    password_ref: str
    reuse_count: int = 0


@dataclass
class PasswordPool:
    """Shuffled-round assignment over ``data/passwords.txt``."""

    source: Path
    state_path: Path
    mode: str = "pool-then-generate"
    allow_reuse: bool = True
    on_empty: str = "generate"
    policy: PasswordPolicy = field(default_factory=PasswordPolicy)
    rng: random.Random = field(default_factory=secrets.SystemRandom)

    def __init__(
        self,
        source: str | Path = "data/passwords.txt",
        state_path: str | Path | None = None,
        *,
        mode: str = "pool-then-generate",
        allow_reuse: bool = True,
        on_empty: str = "generate",
        policy: PasswordPolicy | None = None,
        rng: random.Random | None = None,
    ) -> None:
        if mode not in {"generated", "pool", "pool-then-generate"}:
            raise ValueError(f"unknown password mode: {mode!r}")
        if on_empty not in {"generate", "stop"}:
            raise ValueError(f"unknown on_empty value: {on_empty!r}")
        self.source = Path(source)
        self.state_path = Path(state_path) if state_path else self.source.with_suffix(".state.json")
        self.mode = mode
        self.allow_reuse = allow_reuse
        self.on_empty = on_empty
        self.policy = policy or PasswordPolicy()
        self.rng = rng or secrets.SystemRandom()
        self.pool: list[str] = []
        self.order: list[int] = []
        self.position = 0
        self.round = 0
        self.uses: dict[int, int] = {}
        self._reuse_warned = False
        self.reload()

    # ------------------------------------------------------------------ loading

    def reload(self) -> None:
        self.pool = self._read_source()
        saved = self._read_state()
        raw_order = saved.get("order", [])
        self.order = (
            [int(index) for index in raw_order if isinstance(index, int)]
            if isinstance(raw_order, list)
            else []
        )
        self.position = int(saved.get("position", 0))
        self.round = int(saved.get("round", 0))
        raw_uses = saved.get("uses", {})
        self.uses = (
            {int(index): int(count) for index, count in raw_uses.items()}
            if isinstance(raw_uses, dict)
            else {}
        )
        if not self._order_is_valid():
            self.order = []
            self.position = 0

    def _read_source(self) -> list[str]:
        if not self.source.exists():
            return []
        seen: set[str] = set()
        values: list[str] = []
        for line_number, line in enumerate(
            self.source.read_text(encoding="utf-8-sig").splitlines(), start=1
        ):
            value = line.strip()
            if not value or value.startswith("#"):
                continue
            if value in seen:
                warnings.warn(
                    f"duplicate password at line {line_number} ignored",
                    RuntimeWarning,
                    stacklevel=2,
                )
                continue
            seen.add(value)
            values.append(value)
        return values

    def _read_state(self) -> dict[str, Any]:
        if not self.state_path.exists():
            return {}
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"password state is not valid JSON: {exc}") from exc
        if not isinstance(data, dict) or data.get("schema") != PASSWORD_SCHEMA:
            raise ValueError("unsupported password state schema")
        return data

    def _order_is_valid(self) -> bool:
        return (
            len(self.order) == len(self.pool)
            and 0 <= self.position <= len(self.order)
            and all(0 <= index < len(self.pool) for index in self.order)
            and len(set(self.order)) == len(self.order)
        )

    # ------------------------------------------------------------------ saving

    def save(self) -> Path:
        payload = {
            "schema": PASSWORD_SCHEMA,
            "round": self.round,
            "order": list(self.order),
            "position": self.position,
            "uses": {str(index): count for index, count in sorted(self.uses.items())},
        }
        text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            dir=self.state_path.parent, prefix=".passwords-", suffix=".tmp"
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, self.state_path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
        return self.state_path

    # ------------------------------------------------------------------ assignment

    def next_password(self) -> tuple[str, str, int]:
        """Return ``(password, source, reuse_count)``.

        ``source`` is ``generated``, ``pool:<index>`` or ``pool-reused:<index>``. The index is the
        line's position in the deduplicated pool, not a password.
        """
        if self.mode == "generated":
            return self.policy.generate(self.rng), "generated", 0

        with self._locked():
            self.reload()
            if not self.pool:
                return self._fallback()

            if not self.order or self.position >= len(self.order):
                if not self.allow_reuse and self.position >= len(self.order) and self.order:
                    return self._fallback()
                self._new_round()

            index = self.order[self.position]
            self.position += 1
            self.uses[index] = self.uses.get(index, 0) + 1
            if self.uses[index] > 1 and not self._reuse_warned:
                warnings.warn(
                    "a password from the pool is being reused; accounts that share a password "
                    "can be linked to each other if one leaks",
                    RuntimeWarning,
                    stacklevel=2,
                )
                self._reuse_warned = True
            self.save()
            source = f"pool:{index}" if self.uses[index] == 1 else f"pool-reused:{index}"
            return self.pool[index], source, self.uses[index] - 1

    def _new_round(self) -> None:
        if not self.pool:
            raise PasswordPoolEmpty("password pool is empty")
        previous_last = self.order[-1] if self.order else None
        indices = list(range(len(self.pool)))
        self.rng.shuffle(indices)
        if len(indices) > 1 and indices[0] == previous_last:
            indices[0], indices[1] = indices[1], indices[0]
        self.order = indices
        self.position = 0
        self.round += 1

    def _fallback(self) -> tuple[str, str, int]:
        if self.on_empty == "generate":
            return self.policy.generate(self.rng), "generated", 0
        raise PasswordPoolEmpty(
            f"password pool is empty and on_empty is {self.on_empty!r}",
            code=E_PASSWORD_POOL_EMPTY,
        )

    @contextmanager
    def _locked(self) -> Iterator[None]:
        lock_path = self.state_path.with_name(self.state_path.name + ".lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as exc:
            raise PasswordError(f"password pool is locked by another run: {lock_path}") from exc
        try:
            os.write(descriptor, str(os.getpid()).encode("ascii"))
            os.close(descriptor)
            yield
        finally:
            lock_path.unlink(missing_ok=True)

    def summary(self) -> dict[str, int]:
        return {
            "total": len(self.pool),
            "used": sum(1 for count in self.uses.values() if count > 0),
            "reused": sum(1 for count in self.uses.values() if count > 1),
            "rounds": self.round,
        }


# ---------------------------------------------------------------------- credential stores


def password_ref(account_id: str) -> str:
    return f"{SERVICE}/accounts/{account_id}/password"


#: The one secret that is not an account password: the mailbox app password the reader logs in with.
MAILBOX_SECRET = f"{SERVICE}/mailbox"


class CredentialStore(Protocol):
    def set_password(self, account_id: str, password: str) -> str: ...

    def get_password(self, account_id: str) -> str: ...


@dataclass
class MemoryStore:
    """Test and dry-run store. Never writes to disk."""

    values: dict[str, str] = field(default_factory=dict)

    def set_password(self, account_id: str, password: str) -> str:
        self.values[account_id] = password
        return password_ref(account_id)

    def get_password(self, account_id: str) -> str:
        try:
            return self.values[account_id]
        except KeyError as exc:
            raise PasswordError(
                f"no password stored for {account_id}", code=E_VAULT_NO_PASSWORD
            ) from exc


class KeyringStore:
    """The OS credential store, imported lazily so the package installs anywhere."""

    def __init__(self) -> None:
        try:
            self._module: Any = importlib.import_module("keyring")
            backend = self._module.get_keyring()
        except Exception as exc:  # noqa: BLE001 - any import failure means no backend
            raise VaultUnavailable(
                "no keyring backend; install it with: pip install -e '.[secrets]' "
                "(see docs/VAULT.md)",
                code=E_VAULT_NO_KEYRING,
            ) from exc
        if backend is None:
            raise VaultUnavailable(
                "keyring found no usable backend; see docs/VAULT.md",
                code=E_VAULT_NO_KEYRING,
            )
        if is_plaintext_backend(backend):
            raise VaultUnavailable(
                f"the keyring backend {backend_name(backend)} would store the secret "
                "unencrypted; install a real store (see docs/VAULT.md)",
                code=E_VAULT_PLAINTEXT,
            )

    def set_password(self, account_id: str, password: str) -> str:
        ref = password_ref(account_id)
        try:
            self._module.set_password(SERVICE, ref.removeprefix(f"{SERVICE}/"), password)
        except Exception as exc:  # noqa: BLE001 - the backend raises its own types
            raise VaultUnavailable(
                f"keyring refused the write for {account_id}; see docs/VAULT.md",
                code=E_VAULT_NO_KEYRING,
            ) from exc
        return ref

    def get_password(self, account_id: str) -> str:
        return self.get_secret(password_ref(account_id))

    def get_secret(self, ref: str) -> str:
        """Read a secret by its full ref, for the ones that are not an account password."""
        if not ref.startswith(f"{SERVICE}/"):
            raise ValueError(f"a secret ref starts with {SERVICE}/, not {ref!r}")
        name = ref.removeprefix(f"{SERVICE}/")
        try:
            value = self._module.get_password(SERVICE, name)
        except Exception as exc:  # noqa: BLE001
            raise VaultUnavailable(
                f"keyring could not read {name}; see docs/VAULT.md",
                code=E_VAULT_NO_KEYRING,
            ) from exc
        if not value:
            raise PasswordError(f"no secret stored at {ref}", code=E_VAULT_NO_PASSWORD)
        return str(value)


@dataclass
class PasswordVault:
    """Assign a password and put it in the credential store."""

    pool: PasswordPool
    store: CredentialStore

    def assign(self, account_id: str) -> Assignment:
        password, source, reuse_count = self.pool.next_password()
        ref = self.store.set_password(account_id, password)
        return Assignment(
            password=password,
            source=source,
            password_ref=ref,
            reuse_count=reuse_count,
        )

    def reveal(self, account_id: str) -> str:
        return self.store.get_password(account_id)
