"""One browser identity per account (#34).

Chrome's profile picker is built for a handful of people sharing a laptop, not for a queue of
accounts. The answer is not more Chrome profiles: it is one isolated browser *context* per account,
owned by the run and disposed of afterwards.

This module owns the bookkeeping half of that:

* a registry at ``data/identities.state.json`` mapping an account id to its profile directory, the
  proxy label it was created with, and when it was created and last used;
* a refusal to put a profile anywhere inside the operator's real Chrome, Edge or Firefox data,
  because the audited tools delete from there and one of them kills every browser on the machine;
* a hard ``max_profiles`` cap, so the fifty-first account is refused instead of filling the disk;
* reset, which closes nothing by name, removes the directory and checks that it is gone.

The isolation itself comes from ``launch_persistent_context(user_data_dir=...)``: a separate
directory means separate cookies, localStorage, cache and service workers. What this module
guarantees is that two accounts can never be handed the same directory.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .failures import lookup

#: Where the registry lives unless the caller says otherwise.
DEFAULT_STATE = Path("data/identities.state.json")

#: Profile directories live under the run tree, never under a browser's own data directory.
DEFAULT_PROFILES_ROOT = Path(".runs/profiles")

#: The schema version written into the file. A file with another version is refused.
SCHEMA = 1

#: Refuse the fifty-first profile rather than fill the disk without saying so.
DEFAULT_MAX_PROFILES = 50

#: An account id becomes a directory name, so it may not escape the profiles root.
ACCOUNT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

E_PROFILE_LIMIT = "E-PROFILE-LIMIT"
E_PROFILE_DIR = "E-PROFILE-DIR"
E_PROFILE_UNKNOWN = "E-PROFILE-UNKNOWN"
E_PROFILE_STATE = "E-PROFILE-STATE"
E_PROFILE_ROUTE = "E-PROFILE-ROUTE"


class IdentityError(RuntimeError):
    """A registry refusal with a stable code. ``str`` includes the code, like the other layers."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = lookup(code).code

    def __str__(self) -> str:
        return f"{self.code}: {super().__str__()}"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def system_browser_roots(
    *,
    platform: str | None = None,
    home: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> tuple[Path, ...]:
    """The operator's real browser data directories for this platform, resolved.

    These are the paths this tool must never read, write or delete: the audited repositories clear
    browsing data from them and one stops every browser on the machine by name. Missing directories
    are still returned, because "it does not exist yet" is not a permission.
    """
    platform = platform or os.name
    home = home or Path.home()
    env = dict(os.environ if env is None else env)

    candidates: list[Path] = []
    if platform == "nt":
        local = env.get("LOCALAPPDATA", "")
        roaming = env.get("APPDATA", "")
        if local:
            base = Path(local)
            candidates += [
                base / "Google" / "Chrome" / "User Data",
                base / "Chromium" / "User Data",
                base / "Microsoft" / "Edge" / "User Data",
                base / "BraveSoftware" / "Brave-Browser" / "User Data",
            ]
        if roaming:
            candidates.append(Path(roaming) / "Mozilla" / "Firefox" / "Profiles")
    elif platform == "darwin":
        support = home / "Library" / "Application Support"
        candidates += [
            support / "Google" / "Chrome",
            support / "Chromium",
            support / "Microsoft Edge",
            support / "BraveSoftware" / "Brave-Browser",
            support / "Firefox" / "Profiles",
        ]
    else:
        config = home / ".config"
        candidates += [
            config / "google-chrome",
            config / "chromium",
            config / "microsoft-edge",
            config / "BraveSoftware" / "Brave-Browser",
            home / ".mozilla" / "firefox",
        ]
    return tuple(path.expanduser().resolve() for path in candidates)


def _inside(child: Path, parent: Path) -> bool:
    """True when ``child`` is ``parent`` or lives under it, after resolving both."""
    try:
        child.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def refuse_system_browser_root(profile: Path, roots: tuple[Path, ...]) -> None:
    """Refuse a profile directory that overlaps the operator's own browser data.

    Both directions matter: a profile inside the browser's directory would be read by the operator's
    browser, and a profile *containing* that directory would delete it on reset.
    """
    for root in roots:
        if _inside(profile, root):
            raise IdentityError(
                f"{profile} is inside the operator's browser data at {root}; choose a profile "
                "directory outside Chrome, Edge and Firefox",
                code=E_PROFILE_DIR,
            )
        if _inside(root, profile):
            raise IdentityError(
                f"resetting {profile} would delete the operator's browser data at {root}; choose "
                "a profile directory that does not contain it",
                code=E_PROFILE_DIR,
            )


@dataclass(frozen=True)
class Identity:
    """One account's isolated browser profile."""

    account_id: str
    profile: str
    proxy: str = ""
    created_at: str = ""
    last_used: str = ""

    def __post_init__(self) -> None:
        if not ACCOUNT_ID.match(self.account_id):
            raise ValueError(f"account id {self.account_id!r} is not a directory name")
        if not self.profile.strip():
            raise ValueError(f"identity {self.account_id!r} needs a profile directory")

    @property
    def path(self) -> Path:
        return Path(self.profile)

    def to_dict(self) -> dict[str, Any]:
        return {
            "account_id": self.account_id,
            "profile": self.profile,
            "proxy": self.proxy,
            "created_at": self.created_at,
            "last_used": self.last_used,
        }

    @classmethod
    def from_dict(cls, payload: Any) -> Identity:
        if not isinstance(payload, dict):
            raise IdentityError("an identity must be an object", code=E_PROFILE_STATE)
        known = {"account_id", "profile", "proxy", "created_at", "last_used"}
        extra = sorted(set(payload) - known)
        if extra:
            raise IdentityError(
                f"identity fields this version does not know: {', '.join(extra)}",
                code=E_PROFILE_STATE,
            )
        values = {key: payload.get(key, "") for key in known}
        if any(not isinstance(value, str) for value in values.values()):
            raise IdentityError("identity fields must be strings", code=E_PROFILE_STATE)
        return cls(**values)


@dataclass
class IdentityRegistry:
    """The account id to profile mapping, saved atomically after every change."""

    path: Path = DEFAULT_STATE
    max_profiles: int = DEFAULT_MAX_PROFILES
    identities: dict[str, Identity] | None = None

    def __post_init__(self) -> None:
        if self.identities is None:
            self.identities = {}
        if self.max_profiles < 1:
            raise ValueError("max_profiles must be at least 1")

    # ------------------------------------------------------------------ loading

    @classmethod
    def load(
        cls, path: Path | str = DEFAULT_STATE, *, max_profiles: int = DEFAULT_MAX_PROFILES
    ) -> IdentityRegistry:
        """Read the registry. A missing file is an empty registry, not an error."""
        target = Path(path)
        if not target.exists():
            return cls(path=target, max_profiles=max_profiles)
        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise IdentityError(f"{target} is not valid JSON: {exc}", code=E_PROFILE_STATE) from exc
        if not isinstance(payload, dict):
            raise IdentityError(f"{target} must contain an object", code=E_PROFILE_STATE)
        extra = sorted(set(payload) - {"schema", "identities"})
        if extra:
            raise IdentityError(
                f"registry fields this version does not know: {', '.join(extra)}",
                code=E_PROFILE_STATE,
            )
        if payload.get("schema") != SCHEMA:
            raise IdentityError(
                f"{target} has schema {payload.get('schema')!r}; this version writes {SCHEMA}",
                code=E_PROFILE_STATE,
            )
        raw = payload.get("identities")
        if not isinstance(raw, dict):
            raise IdentityError(f"{target} needs an identities object", code=E_PROFILE_STATE)
        identities = {str(key): Identity.from_dict(value) for key, value in raw.items()}
        return cls(path=target, max_profiles=max_profiles, identities=identities)

    def save(self) -> Path:
        """Write the registry atomically, owner-readable, with a trailing newline."""
        assert self.identities is not None
        payload = {
            "schema": SCHEMA,
            "identities": {key: item.to_dict() for key, item in sorted(self.identities.items())},
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        with contextlib.suppress(OSError):  # Windows may refuse the mode; the file is still private
            temporary.chmod(0o600)
        temporary.replace(self.path)
        return self.path

    # ------------------------------------------------------------------ access

    def get(self, account_id: str) -> Identity | None:
        assert self.identities is not None
        return self.identities.get(account_id)

    def require(self, account_id: str) -> Identity:
        found = self.get(account_id)
        if found is None:
            raise IdentityError(
                f"no profile is registered for {account_id!r}; create it first",
                code=E_PROFILE_UNKNOWN,
            )
        return found

    def __len__(self) -> int:
        assert self.identities is not None
        return len(self.identities)

    def __iter__(self) -> Iterator[Identity]:
        assert self.identities is not None
        return iter(sorted(self.identities.values(), key=lambda item: item.account_id))

    # ------------------------------------------------------------------ changes

    def reserve(
        self,
        account_id: str,
        *,
        profiles_root: Path,
        proxy: str = "",
        now: str = "",
        roots: tuple[Path, ...] | None = None,
    ) -> Identity:
        """Create one account's profile directory, or return the one it already has.

        A restart finds the same directory instead of making a second one, which is what keeps a
        signed-in account signed in. The cap is checked before anything is created.
        """
        assert self.identities is not None
        if not ACCOUNT_ID.match(account_id):
            raise ValueError(f"account id {account_id!r} is not a directory name")

        existing = self.identities.get(account_id)
        if existing is not None:
            if proxy and existing.proxy and proxy != existing.proxy:
                raise IdentityError(
                    f"{account_id!r} was created with proxy {existing.proxy!r}; refusing to "
                    f"reuse it with {proxy!r}, because the route is bound when the profile is made",
                    code=E_PROFILE_ROUTE,
                )
            return existing

        if len(self.identities) >= self.max_profiles:
            raise IdentityError(
                f"the registry already holds {len(self.identities)} profiles (max_profiles="
                f"{self.max_profiles}); reset one before adding another",
                code=E_PROFILE_LIMIT,
            )

        profile = (Path(profiles_root) / account_id).resolve()
        if not _inside(profile, Path(profiles_root)):
            raise IdentityError(
                f"{account_id!r} would put the profile outside {profiles_root}",
                code=E_PROFILE_DIR,
            )
        refuse_system_browser_root(profile, roots if roots is not None else system_browser_roots())
        profile.mkdir(mode=0o700, parents=True, exist_ok=True)

        stamp = now or _now()
        identity = Identity(
            account_id=account_id,
            profile=str(profile),
            proxy=proxy,
            created_at=stamp,
            last_used=stamp,
        )
        self.identities[account_id] = identity
        self.save()
        return identity

    def touch(self, account_id: str, *, now: str = "") -> Identity:
        """Record that an account's profile was just used, and save."""
        assert self.identities is not None
        found = self.require(account_id)
        updated = replace(found, last_used=now or _now())
        self.identities[account_id] = updated
        self.save()
        return updated

    def reset(self, account_id: str, *, roots: tuple[Path, ...] | None = None) -> bool:
        """Forget an account and delete its profile directory. Returns whether it existed.

        The directory is removed before the entry, so a failed removal leaves the registry honest:
        the account is still listed, and the next reset retries instead of losing the path.
        """
        assert self.identities is not None
        found = self.identities.get(account_id)
        if found is None:
            return False
        profile = found.path
        refuse_system_browser_root(profile, roots if roots is not None else system_browser_roots())
        if profile.exists():
            shutil.rmtree(profile)
        if profile.exists():  # pragma: no cover - rmtree either works or raises
            raise IdentityError(
                f"{profile} is still there after a reset; close the browser and try again",
                code=E_PROFILE_DIR,
            )
        del self.identities[account_id]
        self.save()
        return True

    def reset_all(self, *, roots: tuple[Path, ...] | None = None) -> int:
        """Reset every account. Returns how many were removed."""
        assert self.identities is not None
        removed = 0
        for account_id in sorted(self.identities):
            if self.reset(account_id, roots=roots):
                removed += 1
        return removed


def render_identities(registry: IdentityRegistry) -> str:
    """A short table for the CLI and the tour. Paths are absolute; no secret is involved."""
    lines = [f"{len(registry)} profile(s) of {registry.max_profiles}  {registry.path}"]
    if not len(registry):
        lines.append("no profiles yet; the first account creates one")
        return "\n".join(lines)
    for item in registry:
        proxy = item.proxy or "direct"
        lines.append(f"  {item.account_id:<24} {proxy:<12} {item.profile}")
        lines.append(f"  {'':<24} created {item.created_at}  last used {item.last_used}")
    return "\n".join(lines)
