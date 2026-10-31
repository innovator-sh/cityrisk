"""Vulnerability join from the feed cache (P1-B6; research.md §6.4, §10.1).

Each asset of a type that has CVEs gets exactly one product family (D-106) and 0..n CVEs of that
family; the narrative pins families for its assets. Every field is filled from the cache:
- CVSS from NVD (NVD score, else CNA score; D-103), else ``data/feeds/cna_cvss.json``;
- EPSS score, percentile, date and model version;
- KEV membership, date added and ransomware use;
- ``fix_available`` / ``fix_type`` from NVD reference tags and the description's version
  wording (``fix_info``; a heuristic, D-110).
``p_source`` = KEV_FLOOR if in KEV, else EPSS if scored, else MODEL. WEAKNESS_FLOOR is set by the
engine, not here. A CVE missing from the cache aborts the build.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from cityrisk.rng import stream
from feeds.cve_list import CveEntry, load_cve_list
from feeds.fetch_epss import load_epss
from feeds.fetch_kev import load_kev
from feeds.fetch_nvd import load_cna_cvss, load_nvd

_FIXED_IN_VERSION = re.compile(
    r"\b(before|prior to|earlier than|through|and earlier|and below)\b", re.I
)


def fix_info(nvd: dict[str, Any] | None) -> tuple[bool, str]:
    """(fix_available, fix_type) from NVD data: a "Patch" reference -> patch; version wording such
    as "before 9.9.00" -> upgrade; a "Vendor Advisory"/"Release Notes" reference -> patch;
    a "Mitigation" reference -> config; otherwise none."""
    if not nvd:
        return False, "none"
    tags = set(nvd.get("reference_tags", []))
    if nvd.get("has_patch_ref") or "Patch" in tags:
        return True, "patch"
    if _FIXED_IN_VERSION.search(nvd.get("description", "")):
        return True, "upgrade"
    if tags & {"Vendor Advisory", "Release Notes"}:
        return True, "patch"
    if "Mitigation" in tags:
        return True, "config"
    return False, "none"


class FeedCacheError(RuntimeError):
    """A listed CVE is missing from the feed cache."""


def load_feed_context() -> dict[str, Any]:
    return {
        "cves": load_cve_list(),
        "kev": load_kev(),
        "nvd": load_nvd(),
        "epss": load_epss(),
        "cna": load_cna_cvss(),
    }


def vulnerability_record(asset_id: str, cve_id: str, ctx: dict[str, Any]) -> dict[str, Any]:
    nvd = ctx["nvd"].get(cve_id)
    kev = ctx["kev"].get(cve_id)
    if nvd is None and kev is None:
        raise FeedCacheError(f"{cve_id} not in the feed cache")
    cvss = (nvd or {}).get("cvss") or ctx["cna"].get(cve_id)
    if not cvss:
        raise FeedCacheError(f"{cve_id} has no CVSS in NVD or cna_cvss.json")
    score = ctx["epss"]["scores"].get(cve_id)
    in_kev = kev is not None
    fix_available, fix_type = fix_info(nvd)
    if in_kev:
        p_source = "KEV_FLOOR"
    elif score is not None:
        p_source = "EPSS"
    else:
        p_source = "MODEL"
    return {
        "asset_id": asset_id,
        "cve_id": cve_id,
        "cvss_base": float(cvss["cvss_base"]),
        "cvss_vector": cvss.get("cvss_vector"),
        "cvss_source": cvss.get("cvss_source", "CNA"),
        "epss": score["epss"] if score else None,
        "epss_percentile": score["percentile"] if score else None,
        "epss_date": score["date"] if score else None,
        "epss_model": ctx["epss"]["model_version"] if score else None,
        "in_kev": in_kev,
        "kev_date_added": kev["dateAdded"] if kev else None,
        "kev_ransomware": kev["knownRansomwareCampaignUse"] if kev else None,
        "fix_available": fix_available,
        "fix_type": fix_type,
        "p_source": p_source,
    }


def join_vulnerabilities(
    assets: list[dict[str, Any]],
    design: dict[str, Any],
    seed: int,
    forced: dict[str, tuple[str, int]],
    ctx: dict[str, Any],
) -> list[dict[str, Any]]:
    rng = stream(seed, "generator.vulns")
    families: dict[str, dict[str, list[CveEntry]]] = defaultdict(lambda: defaultdict(list))
    for e in ctx["cves"]:
        families[e.intended_asset_type][e.family].append(e)
    rows: list[dict[str, Any]] = []
    for a in sorted(assets, key=lambda x: x["asset_id"]):
        available = families.get(a["asset_type"], {})
        if not available:
            continue
        lo, hi = design["asset_types"][a["asset_type"]]["cves"]
        if a["asset_id"] in forced:
            family, minimum = forced[a["asset_id"]]
            if family not in available:
                raise FeedCacheError(
                    f"narrative family {family!r} has no {a['asset_type']} CVEs in cve_list.yaml"
                )
            entries = available[family]
            n = min(len(entries), max(minimum, lo))
        else:
            names = sorted(available)
            family = names[int(rng.integers(len(names)))]
            entries = available[family]
            n = min(len(entries), int(rng.integers(lo, hi + 1)))
        if n == 0:
            continue
        picks = sorted(int(i) for i in rng.choice(len(entries), size=n, replace=False))
        chosen = [entries[i] for i in picks]
        cpes = sorted(
            {p for e in chosen for p in ctx["nvd"].get(e.cve_id, {}).get("cpe_products", [])}
        )
        a["cpe_list"] = cpes[: int(design["cpe_list_max"])]
        rows.extend(vulnerability_record(a["asset_id"], e.cve_id, ctx) for e in chosen)
    return sorted(rows, key=lambda r: (r["asset_id"], r["cve_id"]))
