"""FIRST EPSS scores for the CVE list (P1-A3, research.md §7).

Scores come from the API in batches of 100 (no auth). The API reports only its own version
("1.0"), not the EPSS model version, so the model version is read from the first line of the daily
bulk CSV (``#model_version:...,score_date:...``) and cross-checked against the API score date
(defects.md D-104). A CVE missing from EPSS is stored as ``null``.

EPSS data: FIRST.org, https://www.first.org/epss
"""

from __future__ import annotations

import json
import re
import urllib.parse
import zlib
from pathlib import Path
from typing import Any

from feeds.http import FEEDS_DIR, get_bytes, get_json, write_json
from feeds.manifest import write_entry

EPSS_API = "https://api.first.org/data/v1/epss"
EPSS_BULK = "https://epss.empiricalsecurity.com/epss_scores-current.csv.gz"
EPSS_PATH = FEEDS_DIR / "epss.json"
BATCH = 100
_HEADER = re.compile(r"#model_version:(?P<model>[^,]+),score_date:(?P<date>\d{4}-\d{2}-\d{2})")


def parse_bulk_header(gz_prefix: bytes) -> tuple[str, str] | None:
    """Return (model_version, score_date) from the first bytes of the gzip CSV."""
    text = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(gz_prefix).decode("utf-8", "replace")
    m = _HEADER.search(text.splitlines()[0] if text else "")
    return (m.group("model"), m.group("date")) if m else None


def fetch_model_version() -> tuple[str, str] | None:
    try:
        prefix = get_bytes(EPSS_BULK, headers={"Range": "bytes=0-4095", "Accept": "*/*"})
    except Exception:  # noqa: BLE001 - the version is optional metadata
        return None
    return parse_bulk_header(prefix)


def fetch_scores(cve_ids: list[str]) -> dict[str, dict[str, Any] | None]:
    ids = sorted(set(cve_ids))
    scores: dict[str, dict[str, Any] | None] = dict.fromkeys(ids)
    for i in range(0, len(ids), BATCH):
        query = urllib.parse.urlencode({"cve": ",".join(ids[i : i + BATCH]), "limit": str(BATCH)})
        payload = get_json(f"{EPSS_API}?{query}")
        for row in payload.get("data", []):
            scores[row["cve"]] = {
                "epss": float(row["epss"]),
                "percentile": float(row["percentile"]),
                "date": row["date"],
            }
    return scores


def load_epss(path: Path = EPSS_PATH) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def fetch(cve_ids: list[str]) -> dict[str, Any]:
    scores = fetch_scores(cve_ids)
    version = fetch_model_version()
    dates = {s["date"] for s in scores.values() if s}
    model_version = None
    if version and (not dates or version[1] in dates):
        model_version = version[0]
    write_json(
        EPSS_PATH,
        {
            "api_version": "1.0",
            "model_version": model_version,
            "model_version_source": EPSS_BULK if model_version else None,
            "score_dates": sorted(dates),
            "scores": scores,
        },
    )
    count = sum(1 for s in scores.values() if s)
    return write_entry("epss", EPSS_API, EPSS_PATH, count, model_version=model_version)
