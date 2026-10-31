"""Load and validate ``feeds/cve_list.yaml`` (P1-A6)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

CVE_LIST_PATH = Path(__file__).resolve().parent / "cve_list.yaml"
_CVE = re.compile(r"^CVE-\d{4}-\d{4,}$")


@dataclass(frozen=True)
class CveEntry:
    cve_id: str
    intended_asset_type: str
    family: str
    note: str


def load_cve_list(path: Path = CVE_LIST_PATH) -> list[CveEntry]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    entries = [CveEntry(**e) for e in raw["cves"]]
    ids = [e.cve_id for e in entries]
    bad = [i for i in ids if not _CVE.match(i)]
    if bad:
        raise ValueError(f"malformed CVE ids in cve_list.yaml: {bad}")
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate CVE ids in cve_list.yaml")
    return entries
