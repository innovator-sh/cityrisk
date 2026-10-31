"""MITRE ATT&CK for ICS technique IDs from the official STIX bundle (P1-A5, research.md §10.3).

P2 attaches technique IDs to attack paths and asserts every ID it uses exists in this cache, so no
ID is ever typed from memory.

© The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE
Corporation. ATT&CK® is a registered trademark of The MITRE Corporation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from feeds.http import FEEDS_DIR, get_json, write_json
from feeds.manifest import write_entry

ATTACK_ICS_URL = (
    "https://raw.githubusercontent.com/mitre-attack/attack-stix-data/master/ics-attack/ics-attack.json"
)
ATTACK_PATH = FEEDS_DIR / "attack_ics.json"


def extract(bundle: dict[str, Any]) -> dict[str, Any]:
    techniques: list[dict[str, str]] = []
    version = None
    for obj in bundle.get("objects", []):
        if obj.get("type") == "x-mitre-collection":
            version = obj.get("x_mitre_version")
        if obj.get("type") != "attack-pattern":
            continue
        if obj.get("revoked") or obj.get("x_mitre_deprecated"):
            continue
        for ref in obj.get("external_references", []):
            ext_id = ref.get("external_id", "")
            if ref.get("source_name") == "mitre-attack" and ext_id.startswith("T"):
                techniques.append(
                    {"technique_id": ext_id, "name": obj["name"], "url": ref.get("url", "")}
                )
    techniques.sort(key=lambda t: t["technique_id"])
    return {"collection_version": version, "techniques": techniques}


def load_attack_ics(path: Path = ATTACK_PATH) -> dict[str, dict[str, str]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {t["technique_id"]: t for t in data["techniques"]}


def fetch() -> dict[str, Any]:
    data = extract(get_json(ATTACK_ICS_URL))
    if not data["techniques"]:
        raise ValueError("ATT&CK ICS bundle contained no techniques")
    write_json(ATTACK_PATH, data)
    return write_entry(
        "attack_ics",
        ATTACK_ICS_URL,
        ATTACK_PATH,
        len(data["techniques"]),
        model_version=data["collection_version"],
    )
