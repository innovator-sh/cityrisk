"""Sector builders (P1-B1) and CERT-In weaknesses (P1-B2).

Counts per sector come from ``config/profiles.yaml``; how a sector is composed (asset types, zones,
ranges) comes from ``config/city_design.yaml``. One builder serves every sector because the sectors
differ only in configuration. Draws use a stream per sector, so changing one sector's composition
never shifts another sector's assets.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from cityrisk.config import config_dir
from cityrisk.rng import stream

DESIGN_FILE = "city_design.yaml"


def load_design(path: Path | None = None) -> dict[str, Any]:
    design: dict[str, Any] = yaml.safe_load((path or config_dir() / DESIGN_FILE).read_text())
    return design


def scale_composition(template: dict[str, int], target: int) -> dict[str, int]:
    """Scale a demo composition to ``target`` assets by largest remainder, at least 1 per type."""
    if target == 0 or not template:
        return dict.fromkeys(template, 0)
    total = sum(template.values())
    if target == total:
        return dict(template)
    if target < len(template):
        raise ValueError(f"cannot fit {len(template)} asset types into {target} assets")
    spare = target - len(template)  # one of each type is reserved first
    weights = {t: c / total for t, c in template.items()}
    raw = {t: spare * w for t, w in weights.items()}
    counts = {t: 1 + math.floor(v) for t, v in raw.items()}
    remainder = target - sum(counts.values())
    order = sorted(template, key=lambda t: (-(raw[t] - math.floor(raw[t])), t))
    for t in order[:remainder]:
        counts[t] += 1
    return counts


def _draw(rng: np.random.Generator, bounds: list[int]) -> int:
    lo, hi = bounds
    return int(rng.integers(lo, hi + 1)) if hi > lo else int(lo)


def asset_id(prefix: str, n: int) -> str:
    return f"{prefix}-{n:03d}"


def build_sector(
    sector: str, count: int, design: dict[str, Any], seed: int
) -> list[dict[str, Any]]:
    """Return the sector's assets (no coordinates yet; geo.py adds them in P1-B5)."""
    composition = scale_composition(design["composition"].get(sector, {}), count)
    rng = stream(seed, f"generator.sector.{sector}")
    prefix = design["id_prefix"][sector]
    title = sector.replace("_", " ").title()
    assets: list[dict[str, Any]] = []
    seq = 0
    for atype, n_type in composition.items():
        spec = design["asset_types"][atype]
        for k in range(1, n_type + 1):
            seq += 1
            assets.append(
                {
                    "asset_id": asset_id(prefix, seq),
                    "name": spec["name"].format(n=k, sector_title=title),
                    "sector": sector,
                    "asset_type": atype,
                    "zone": spec["zone"],
                    "purdue_level": design["purdue_by_zone"][spec["zone"]],
                    "exposure_class": spec["exposure"],
                    "exposed_services": [spec["protocol"]],
                    "os_firmware": None,
                    "vendor_id": None,
                    "cpe_list": [],
                    "weaknesses": [],
                    "edr": bool(spec["edr"]),
                    "patchable": bool(spec["patchable"]),
                    "patch_window_days": int(spec["patch_window_days"]),
                    "population_served": _draw(rng, spec["population"]),
                    "life_safety": int(spec["life_safety"]),
                    "icu_beds": _draw(rng, spec["icu"]) if "icu" in spec else 0,
                    "txn_per_hr": _draw(rng, spec["txn"]) if "txn" in spec else 0,
                    "restore_time_hours": _draw(rng, spec["restore"]),
                    "owner": f"Synthetic {title} Operator",
                    "provenance": {},
                }
            )
    return assets


def assign_vendors(assets: list[dict[str, Any]], design: dict[str, Any]) -> list[dict[str, Any]]:
    """Attach each asset to its sector's vendor; return the vendor records (vendors.csv)."""
    by_sector = {s: v["vendor_id"] for v in design["vendors"] for s in v["sectors"]}
    for a in assets:
        a["vendor_id"] = by_sector.get(a["sector"])
    keep = ("vendor_id", "name", "remote_access", "shared_creds", "sbom_format")
    return [{k: v[k] for k in keep} for v in design["vendors"]]
