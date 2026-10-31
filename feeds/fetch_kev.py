"""CISA Known Exploited Vulnerabilities catalogue (P1-A2, research.md §7).

The payload is stored byte-for-byte as downloaded, so the manifest sha256 matches the source.
The catalogue size is read from the data, never hard-coded.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from feeds.http import FEEDS_DIR, get_bytes
from feeds.manifest import write_entry

KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
KEV_PATH = FEEDS_DIR / "kev.json"
REQUIRED_FIELDS = ("cveID", "dateAdded", "knownRansomwareCampaignUse")


def validate_kev(payload: dict[str, Any]) -> int:
    vulns = payload.get("vulnerabilities")
    if not isinstance(vulns, list) or not vulns:
        raise ValueError("KEV payload has no 'vulnerabilities' list")
    for i, v in enumerate(vulns):
        missing = [f for f in REQUIRED_FIELDS if f not in v]
        if missing:
            raise ValueError(f"KEV entry {i} missing {missing}")
    return len(vulns)


def load_kev(path: Path = KEV_PATH) -> dict[str, dict[str, Any]]:
    """Map CVE id -> KEV entry from the cached catalogue."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    validate_kev(payload)
    return {v["cveID"]: v for v in payload["vulnerabilities"]}


def fetch() -> dict[str, Any]:
    raw = get_bytes(KEV_URL)
    count = validate_kev(json.loads(raw))
    KEV_PATH.parent.mkdir(parents=True, exist_ok=True)
    KEV_PATH.write_bytes(raw)
    return write_entry("kev", KEV_URL, KEV_PATH, count)


if __name__ == "__main__":
    print(fetch())
