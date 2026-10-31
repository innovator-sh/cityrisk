"""Feed manifest (P1-A1, research.md §7).

``data/feeds/manifest.json`` records, per cached feed: url, path, sha256, fetched_at (UTC),
record_count and model_version. Every ``FEED`` badge reads its name and fetch date from here and
nowhere else.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from feeds.http import FEEDS_DIR, ROOT, write_json

MANIFEST_PATH = FEEDS_DIR / "manifest.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_manifest(path: Path = MANIFEST_PATH) -> dict[str, Any]:
    if not path.exists():
        return {"feeds": {}}
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def write_entry(
    name: str,
    url: str,
    path: Path,
    record_count: int,
    model_version: str | None = None,
    manifest_path: Path = MANIFEST_PATH,
) -> dict[str, Any]:
    """Hash ``path``, stamp the fetch time and upsert the entry for ``name``."""
    entry: dict[str, Any] = {
        "name": name,
        "url": url,
        "path": path.resolve().relative_to(ROOT).as_posix(),
        "sha256": sha256_file(path),
        "fetched_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "record_count": record_count,
        "model_version": model_version,
    }
    manifest = read_manifest(manifest_path)
    manifest.setdefault("feeds", {})[name] = entry
    write_json(manifest_path, manifest)
    return entry


def verify_manifest(manifest_path: Path = MANIFEST_PATH) -> list[str]:
    """Return problems (missing file or sha256 mismatch); empty means the cache is intact."""
    problems: list[str] = []
    for name, entry in read_manifest(manifest_path).get("feeds", {}).items():
        file_path = ROOT / entry["path"]
        if not file_path.exists():
            problems.append(f"{name}: missing {entry['path']}")
        elif sha256_file(file_path) != entry["sha256"]:
            problems.append(f"{name}: sha256 mismatch for {entry['path']}")
    return problems
