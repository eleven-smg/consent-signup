"""Local research store: public facts only, one folder per handle (#61).

``data/research/<handle>/`` holds:

* ``profile.json`` - the newest public profile;
* ``posts.jsonl`` - every post ever sampled, de-duplicated by id, oldest first;
* ``samples/<timestamp>.json`` - a small growth snapshot (counts and post ids, no captions).

No media, avatar, cookie or page HTML is written. Captions are public text and are kept as
captured; redaction happens on output, not in the store, so a later report is not analysing a
half-masked sentence.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import LabError, Post, Sample, clean_handle
from .parse import parse_post, parse_profile

E_LAB_STORE = "E-LAB-STORE"


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def _json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


class ResearchStore:
    """Read and write samples under ``data/research``."""

    def __init__(self, root: str | Path = "data/research") -> None:
        self.root = Path(root)

    def handle_dir(self, handle: str) -> Path:
        return self.root / clean_handle(handle)

    def save(self, sample: Sample) -> Path:
        directory = self.handle_dir(sample.profile.handle)
        directory.mkdir(parents=True, exist_ok=True)

        _atomic_write(directory / "profile.json", _json(sample.profile.to_dict()))

        known: dict[str, Post] = {}
        posts_path = directory / "posts.jsonl"
        if posts_path.exists():
            for line in posts_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    post = parse_post(json.loads(line))
                except (json.JSONDecodeError, LabError) as exc:
                    raise LabError(
                        f"posts.jsonl for {sample.profile.handle} is corrupt: {exc}",
                        code=E_LAB_STORE,
                    ) from exc
                known[post.id] = post
        for post in sample.posts:
            known[post.id] = post

        ordered = sorted(known.values(), key=lambda item: (item.posted_at, item.id))
        _atomic_write(
            posts_path,
            "".join(json.dumps(post.to_dict(), ensure_ascii=False) + "\n" for post in ordered),
        )

        stamp = sample.captured_at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        snapshot = {
            "captured_at": sample.captured_at.isoformat().replace("+00:00", "Z"),
            "followers": sample.profile.followers,
            "following": sample.profile.following,
            "posts": sample.profile.posts,
            "sampled_posts": len(sample.posts),
            "post_ids": [post.id for post in ordered],
        }
        snapshot_path = directory / "samples" / f"{stamp}.json"
        suffix = 2
        while snapshot_path.exists():
            snapshot_path = directory / "samples" / f"{stamp}-{suffix}.json"
            suffix += 1
        _atomic_write(snapshot_path, _json(snapshot))
        return directory

    def load(self, handle: str) -> Sample:
        directory = self.handle_dir(handle)
        profile_path = directory / "profile.json"
        if not profile_path.exists():
            raise LabError(f"no sample for @{clean_handle(handle)}", code=E_LAB_STORE)
        try:
            profile = parse_profile(json.loads(profile_path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, LabError) as exc:
            raise LabError(f"profile.json is corrupt: {exc}", code=E_LAB_STORE) from exc

        posts: list[Post] = []
        posts_path = directory / "posts.jsonl"
        if posts_path.exists():
            for line in posts_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    posts.append(parse_post(json.loads(line)))
                except (json.JSONDecodeError, LabError) as exc:
                    raise LabError(f"posts.jsonl is corrupt: {exc}", code=E_LAB_STORE) from exc

        snapshots = self.snapshots(profile.handle)
        captured = snapshots[-1]["captured_at"] if snapshots else None
        moment = (
            datetime.fromisoformat(captured.replace("Z", "+00:00"))
            if isinstance(captured, str)
            else datetime.now(tz=timezone.utc)
        )
        return Sample(profile=profile, posts=tuple(posts), captured_at=moment)

    def snapshots(self, handle: str) -> list[dict[str, Any]]:
        directory = self.handle_dir(handle) / "samples"
        if not directory.is_dir():
            return []
        result: list[dict[str, Any]] = []
        for path in sorted(directory.glob("*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise LabError(f"{path.name} is corrupt: {exc}", code=E_LAB_STORE) from exc
            if isinstance(payload, dict):
                result.append(payload)
        return result

    def handles(self) -> Iterator[str]:
        if not self.root.is_dir():
            return
        for path in sorted(self.root.iterdir()):
            if path.is_dir() and (path / "profile.json").exists():
                yield path.name
