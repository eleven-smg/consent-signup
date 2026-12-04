"""Profile fields from local sources.

Everything here comes from files the operator provides, or from small built-in generic lists.
No name is copied from a real person, no avatar is fetched, and no image API is called.

The seed is derived from ``account_id`` and recorded, so the same account regenerates the same
profile. Every field can be skipped or regenerated independently; skipping leaves the platform
default rather than writing a blank value.

Avatar rules: local files only, PNG/JPEG/WebP/GIF, not SVG, at most 5 MB, decodable, and at least
200×200. Pillow is the optional ``[profiles]`` dependency; without it, avatar selection refuses with
``E-PROFILE-NO-PILLOW`` instead of guessing.
"""

from __future__ import annotations

import hashlib
import importlib
import random
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

DEFAULT_AGE_MIN = 21
DEFAULT_AGE_MAX = 35
DEFAULT_BIO_MAX = 160
DEFAULT_AVATAR_MIN = 200
DEFAULT_AVATAR_MAX_BYTES = 5 * 1024 * 1024

E_PROFILE_NO_PILLOW = "E-PROFILE-NO-PILLOW"
E_PROFILE_AVATAR_INVALID = "E-PROFILE-AVATAR-INVALID"
E_PROFILE_AVATAR_MISSING = "E-PROFILE-AVATAR-MISSING"
E_PROFILE_OUTSIDE_DATA = "E-PROFILE-OUTSIDE-DATA"

AVATAR_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif"})

FIRST_NAMES = (
    "Alex",
    "Casey",
    "Jordan",
    "Morgan",
    "Riley",
    "Taylor",
    "Avery",
    "Quinn",
    "Rowan",
    "Sasha",
    "Jamie",
    "Drew",
    "Hayden",
    "Parker",
    "Reese",
)
LAST_NAMES = (
    "Bennett",
    "Carter",
    "Dawson",
    "Ellis",
    "Foster",
    "Hayes",
    "Ivers",
    "Keller",
    "Lawson",
    "Mercer",
    "Nolan",
    "Osborne",
    "Porter",
    "Reeves",
    "Sutton",
)
HOBBIES = (
    "baking",
    "cycling",
    "film photography",
    "gardening",
    "hiking",
    "mechanical keyboards",
    "open-source software",
    "podcasts",
    "reading",
    "running",
    "sketching",
    "tabletop games",
)
BIO_TEMPLATES = (
    "{hobby} most days. Learning in public.",
    "Probably thinking about {hobby}.",
    "Here for the long reads and {hobby}.",
    "Quiet account. {hobby}, books and coffee.",
)

LINK_PATTERN = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)


class ProfileError(RuntimeError):
    """A profile cannot be built from the sources given."""

    code = "E-PROFILE-INVALID"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code or type(self).code


@dataclass(frozen=True)
class ProfileConfig:
    """The local rules from #39. Every value is optional."""

    age_min: int = DEFAULT_AGE_MIN
    age_max: int = DEFAULT_AGE_MAX
    bio_max: int = DEFAULT_BIO_MAX
    bio_links: bool = False
    avatar_min: int = DEFAULT_AVATAR_MIN
    avatar_max_bytes: int = DEFAULT_AVATAR_MAX_BYTES
    crop_square: bool = False

    def __post_init__(self) -> None:
        if not (1 <= self.age_min <= self.age_max <= 120):
            raise ValueError("age_min and age_max must satisfy 1 <= min <= max <= 120")
        if self.bio_max < 1:
            raise ValueError("bio_max must be positive")
        if self.avatar_min < 1 or self.avatar_max_bytes < 1:
            raise ValueError("avatar limits must be positive")


@dataclass(frozen=True)
class Profile:
    """One generated profile, plus the seed that reproduces it."""

    display_name: str
    birthdate: str
    bio: str
    avatar: str = ""
    seed: str = ""
    skipped: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "display_name": self.display_name,
            "birthdate": self.birthdate,
            "bio": self.bio,
            "avatar": self.avatar,
            "seed": self.seed,
            "skipped": list(self.skipped),
        }


def seed_for(account_id: str, *, nonce: str = "") -> str:
    """A stable hex seed from the account id and an optional nonce."""
    digest = hashlib.sha256(f"{account_id}\x00{nonce}".encode()).hexdigest()
    return digest[:32]


def _read_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    values: list[str] = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        value = line.strip()
        if value and not value.startswith("#"):
            values.append(value)
    return values


def _clean_bio(text: str, *, allow_links: bool, limit: int) -> str:
    value = " ".join(text.split())
    if not allow_links:
        value = LINK_PATTERN.sub("", value)
    value = " ".join(value.split())
    if len(value) > limit:
        value = value[:limit].rstrip(" ,.;:-")
    return value


def _birthdate(rng: random.Random, config: ProfileConfig, today: date) -> str:
    for _ in range(50):
        age = rng.randint(config.age_min, config.age_max)
        year = today.year - age
        month = rng.randint(1, 12)
        day = rng.randint(1, 28)
        candidate = date(year, month, day)
        if age_on(candidate.isoformat(), today=today) == age:
            return candidate.isoformat()
    # Fall back to a fixed middle age, still inside the range.
    age = (config.age_min + config.age_max) // 2
    return date(today.year - age, 1, 1).isoformat()


class ProfileBuilder:
    """Build one profile from the local sources under ``data_dir``."""

    def __init__(
        self,
        data_dir: str | Path = "data",
        *,
        config: ProfileConfig | None = None,
        today: date | None = None,
    ) -> None:
        self.data_dir = Path(data_dir).resolve()
        self.config = config or ProfileConfig()
        self.today = today or date.today()

    # ------------------------------------------------------------------ sources

    def _source(self, name: str) -> Path:
        path = (self.data_dir / name).resolve()
        if self.data_dir not in path.parents and path != self.data_dir:
            raise ProfileError(
                f"profile source escapes the data directory: {path}",
                code=E_PROFILE_OUTSIDE_DATA,
            )
        return path

    def names(self) -> list[str]:
        return _read_lines(self._source("names.txt"))

    def hobbies(self) -> list[str]:
        return _read_lines(self._source("hobbies.txt")) or list(HOBBIES)

    def bio_templates(self) -> list[str]:
        return _read_lines(self._source("bios.txt")) or list(BIO_TEMPLATES)

    def avatars(self) -> list[Path]:
        directory = self._source("avatars")
        if not directory.exists():
            return []
        return sorted(
            path
            for path in directory.iterdir()
            if path.is_file() and path.suffix.lower() in AVATAR_EXTENSIONS
        )

    # ------------------------------------------------------------------ fields

    def build(
        self,
        account_id: str,
        *,
        nonce: str = "",
        skip: set[str] | None = None,
    ) -> Profile:
        """Build every field, or skip named fields.

        ``skip`` names fields to leave at the platform default: ``display_name``, ``birthdate``,
        ``bio`` or ``avatar``.
        """
        skipped = set(skip or ())
        unknown = skipped - {"display_name", "birthdate", "bio", "avatar"}
        if unknown:
            raise ProfileError(f"unknown profile field(s): {', '.join(sorted(unknown))}")

        seed = seed_for(account_id, nonce=nonce)
        # Deterministic by design; this seed selects names, not secrets.
        rng = random.Random(seed)  # noqa: S311

        display_name = "" if "display_name" in skipped else self._display_name(rng)
        birthdate = "" if "birthdate" in skipped else _birthdate(rng, self.config, self.today)
        bio = "" if "bio" in skipped else self._bio(rng, display_name)
        avatar = "" if "avatar" in skipped else self._avatar(rng)

        return Profile(
            display_name=display_name,
            birthdate=birthdate,
            bio=bio,
            avatar=avatar,
            seed=seed,
            skipped=tuple(sorted(skipped)),
        )

    def _display_name(self, rng: random.Random) -> str:
        provided = self.names()
        if provided:
            return rng.choice(provided)
        return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"

    def _bio(self, rng: random.Random, display_name: str) -> str:
        template = rng.choice(self.bio_templates())
        hobby = rng.choice(self.hobbies())
        short_name = display_name.split(" ")[0] if display_name else "there"
        text = template.format(name=short_name, hobby=hobby)
        return _clean_bio(text, allow_links=self.config.bio_links, limit=self.config.bio_max)

    def _avatar(self, rng: random.Random) -> str:
        candidates = self.avatars()
        if not candidates:
            return ""
        path = rng.choice(candidates)
        validate_avatar(path, config=self.config)
        return str(path)

    # ------------------------------------------------------------------ review

    def regenerate(self, account_id: str, field_name: str, *, round_number: int) -> Profile:
        """A single-field regeneration; the round number makes the new value reproducible."""
        if field_name not in {"display_name", "birthdate", "bio", "avatar"}:
            raise ProfileError(f"unknown profile field to regenerate: {field_name!r}")
        base = self.build(account_id)
        fresh = self.build(account_id, nonce=f"{field_name}:{round_number}")
        values = base.to_dict()
        values[field_name] = fresh.to_dict()[field_name]
        return Profile(
            display_name=str(values["display_name"]),
            birthdate=str(values["birthdate"]),
            bio=str(values["bio"]),
            avatar=str(values["avatar"]),
            seed=fresh.seed,
            skipped=base.skipped,
        )


def validate_avatar(path: str | Path, *, config: ProfileConfig | None = None) -> Path:
    """Refuse anything that is not a local, decodable, large-enough raster image."""
    config = config or ProfileConfig()
    candidate = Path(path)
    if not candidate.exists() or not candidate.is_file():
        raise ProfileError(f"avatar does not exist: {candidate}", code=E_PROFILE_AVATAR_MISSING)
    if candidate.suffix.lower() not in AVATAR_EXTENSIONS:
        raise ProfileError(
            f"avatar must be PNG, JPEG, WebP or GIF (not {candidate.suffix or 'no extension'})",
            code=E_PROFILE_AVATAR_INVALID,
        )
    if candidate.stat().st_size > config.avatar_max_bytes:
        raise ProfileError(
            f"avatar is larger than {config.avatar_max_bytes} bytes",
            code=E_PROFILE_AVATAR_INVALID,
        )

    try:
        module: Any = importlib.import_module("PIL.Image")
    except Exception as exc:  # noqa: BLE001 - any import failure means no Pillow
        raise ProfileError(
            "avatar validation needs Pillow; install consent-signup[profiles]",
            code=E_PROFILE_NO_PILLOW,
        ) from exc

    try:
        with module.open(candidate) as image:
            image.verify()
        with module.open(candidate) as image:
            width, height = image.size
    except Exception as exc:  # noqa: BLE001 - Pillow raises its own types
        raise ProfileError(
            f"avatar cannot be decoded: {candidate}", code=E_PROFILE_AVATAR_INVALID
        ) from exc

    if width < config.avatar_min or height < config.avatar_min:
        raise ProfileError(
            f"avatar must be at least {config.avatar_min}x{config.avatar_min}; "
            f"got {width}x{height}",
            code=E_PROFILE_AVATAR_INVALID,
        )
    return candidate


def crop_square(path: str | Path, destination: str | Path) -> Path:
    """Write a square centre crop next to the run, never over the source."""
    source = Path(path)
    target = Path(destination)
    try:
        module: Any = importlib.import_module("PIL.Image")
    except Exception as exc:  # noqa: BLE001
        raise ProfileError(
            "square cropping needs Pillow; install consent-signup[profiles]",
            code=E_PROFILE_NO_PILLOW,
        ) from exc

    with module.open(source) as image:
        width, height = image.size
        side = min(width, height)
        left = (width - side) // 2
        top = (height - side) // 2
        cropped = image.crop((left, top, left + side, top + side))
        target.parent.mkdir(parents=True, exist_ok=True)
        cropped.save(target)
    return target


def age_on(birthdate: str, *, today: date | None = None) -> int:
    """Age in whole years; useful for the review screen and tests."""
    born = datetime.strptime(birthdate, "%Y-%m-%d").date()
    reference = today or date.today()
    return reference.year - born.year - ((reference.month, reference.day) < (born.month, born.day))
