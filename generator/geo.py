"""Synthetic coordinates (P1-B5; research.md §6.6).

Points are drawn around a per-sector cluster centre inside the Mumbai-like bounding box
(lat 18.90-19.30, lon 72.78-72.98) and clipped to it. They are not derived from any real site and no
OpenStreetMap data is used (so no ATTRIBUTION.txt is needed; see data/geo/README.md).
"""

from __future__ import annotations

from typing import Any

from cityrisk.rng import stream

COORD_DECIMALS = 5


def assign_coordinates(assets: list[dict[str, Any]], design: dict[str, Any], seed: int) -> None:
    (lat_lo, lat_hi), (lon_lo, lon_hi) = design["bbox"]["lat"], design["bbox"]["lon"]
    rng = stream(seed, "generator.geo")
    for a in sorted(assets, key=lambda x: x["asset_id"]):
        c = design["clusters"][a["sector"]]
        lat = c["centre"][0] + rng.normal(0.0, c["spread"])
        lon = c["centre"][1] + rng.normal(0.0, c["spread"])
        a["lat"] = round(min(max(lat, lat_lo), lat_hi), COORD_DECIMALS)
        a["lon"] = round(min(max(lon, lon_lo), lon_hi), COORD_DECIMALS)
