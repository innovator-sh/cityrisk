"""Provenance badges for every engine number (P2-9; research.md §0.2).

- ``FEED``: feed name + fetch date from the manifest;
- ``MODEL``: model + held-out metric from ``models/metrics.json``, only when its gate passed;
- ``GRAPH``: engine output + the assumption keys used;
- ``ASSUMPTION``: a config key; ``SYNTHETIC``: generated data.
Engine results carry ``badges: dict[field, Badge]``; ``unbadged_numeric_fields`` lists any numeric
field without one.
"""

from __future__ import annotations

import dataclasses
import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import numpy as np

BadgeKind = Literal["FEED", "MODEL", "GRAPH", "ASSUMPTION", "SYNTHETIC"]
ROOT = Path(os.environ.get("CITYRISK_ROOT", Path(__file__).resolve().parents[1]))
MANIFEST = ROOT / "data" / "feeds" / "manifest.json"
METRICS = ROOT / "models" / "metrics.json"


@dataclass(frozen=True)
class Badge:
    kind: BadgeKind
    detail: str


@lru_cache(maxsize=8)
def _read(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def feed_badge(name: str, manifest: Path = MANIFEST) -> Badge:
    entry = _read(manifest).get("feeds", {}).get(name)
    if entry is None:
        raise KeyError(f"feed {name!r} not in {manifest}")
    return Badge("FEED", f"{name} fetched {entry['fetched_at'][:10]}")


def assumption_badge(key: str) -> Badge:
    return Badge("ASSUMPTION", key)


def graph_badge(keys: list[str]) -> Badge:
    return Badge("GRAPH", "engine; assumptions: " + ", ".join(sorted(keys)))


def synthetic_badge(detail: str = "synthetic city") -> Badge:
    return Badge("SYNTHETIC", detail)


def model_badge(name: str, metrics: Path | None = None) -> Badge | None:
    """``"<model>: <metric> <value> on <split>"`` from metrics.json; None without a passed gate."""
    entry = _read(metrics or METRICS).get(name)
    if not entry or not entry.get("gate_passed"):
        return None
    return Badge("MODEL", f"{name}: {entry['metric']} {entry['value']} on {entry['split']}")


def _is_numeric(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int | float | np.floating | np.integer):
        return True
    return isinstance(value, np.ndarray) and value.dtype.kind in "fiu"


def unbadged_numeric_fields(obj: Any, prefix: str = "") -> list[str]:
    """Numeric fields of a result dataclass (recursively) that have no entry in ``obj.badges``."""
    missing: list[str] = []
    if not dataclasses.is_dataclass(obj) or isinstance(obj, type):
        return missing
    badges: dict[str, Badge] = getattr(obj, "badges", {})
    for f in dataclasses.fields(obj):
        if f.name == "badges":
            continue
        value = getattr(obj, f.name)
        if _is_numeric(value) and f.name not in badges:
            missing.append(prefix + f.name)
        elif dataclasses.is_dataclass(value):
            missing += unbadged_numeric_fields(value, f"{prefix}{f.name}.")
        elif isinstance(value, list | tuple):
            for i, item in enumerate(value):
                missing += unbadged_numeric_fields(item, f"{prefix}{f.name}[{i}].")
    return missing
