"""NVD CVE API 2.0: CVSS, CWE, references and CPE products per CVE (P1-A4, research.md §7).

Rate limit: 5 requests / 30 s without a key, 50 / 30 s with ``NVD_API_KEY`` (sent as the
``apiKey`` header). Records are trimmed to what CityRisk uses; the source of the CVSS score is kept:
``NVD`` for NVD's own (Primary) metric, ``CNA`` for the CNA's (Secondary) metric when NVD has none
(defects.md D-103). A CVE with no metric at all falls back to ``data/feeds/cna_cvss.json``.

This product uses data from the NVD API but is not endorsed or certified by the NVD.
"""

from __future__ import annotations

import json
import time
import urllib.parse
from pathlib import Path
from typing import Any

from feeds.http import FEEDS_DIR, env_value, get_json, write_json
from feeds.manifest import write_entry

NVD_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
NVD_PATH = FEEDS_DIR / "nvd.json"
CNA_CVSS_PATH = FEEDS_DIR / "cna_cvss.json"
NVD_PRIMARY_SOURCE = "nvd@nist.gov"
# CISA-operated CNA identities seen in NVD records (scores from these are labelled CISA, D-111).
CISA_SOURCE_SUFFIXES = ("@hq.dhs.gov", "@cisa.dhs.gov")
# Preference among CVSS versions when picking the single cvss_base for a CVE.
_VERSION_ORDER = ("cvssMetricV31", "cvssMetricV30", "cvssMetricV40", "cvssMetricV2")


def _headers() -> dict[str, str]:
    key = env_value("NVD_API_KEY")
    return {"apiKey": key} if key else {}


def _pause() -> float:
    return 0.7 if env_value("NVD_API_KEY") else 6.5


def _metric_rows(cve: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for key in _VERSION_ORDER:
        for m in cve.get("metrics", {}).get(key, []):
            data = m.get("cvssData", {})
            rows.append(
                {
                    "metric": key,
                    "version": data.get("version"),
                    "source": m.get("source"),
                    "type": m.get("type"),
                    "base_score": data.get("baseScore"),
                    "vector": data.get("vectorString"),
                }
            )
    return rows


def pick_cvss(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """NVD Primary first, then CNA/Secondary; within each, v3.1 > v3.0 > v4.0 > v2."""
    for want_primary in (True, False):
        for key in _VERSION_ORDER:
            for r in rows:
                is_primary = r["source"] == NVD_PRIMARY_SOURCE
                matches = r["metric"] == key and is_primary == want_primary
                if matches and r["base_score"] is not None:
                    if is_primary:
                        kind = "NVD"
                    elif str(r["source"]).endswith(CISA_SOURCE_SUFFIXES):
                        kind = "CISA"
                    else:
                        kind = "CNA"
                    return {
                        "cvss_base": float(r["base_score"]),
                        "cvss_vector": r["vector"],
                        "cvss_version": r["version"],
                        "cvss_source": kind,
                        "cvss_source_id": r["source"],
                    }
    return None


def parse_record(item: dict[str, Any]) -> dict[str, Any]:
    """Trim one ``vulnerabilities[]`` item of an NVD 2.0 response."""
    cve = item["cve"]
    descriptions = [d["value"] for d in cve.get("descriptions", []) if d.get("lang") == "en"]
    cwes = sorted(
        {
            d["value"]
            for w in cve.get("weaknesses", [])
            for d in w.get("description", [])
            if d.get("value", "").startswith("CWE-")
        }
    )
    products: set[str] = set()
    for conf in cve.get("configurations", []):
        for node in conf.get("nodes", []):
            for match in node.get("cpeMatch", []):
                parts = match.get("criteria", "").split(":")
                if match.get("vulnerable") and len(parts) > 4:
                    products.add(f"{parts[3]}:{parts[4]}")
    refs = cve.get("references", [])
    tags = {t for r in refs for t in r.get("tags", [])}
    rows = _metric_rows(cve)
    return {
        "cve_id": cve["id"],
        "published": cve.get("published", "")[:10],
        "last_modified": cve.get("lastModified", "")[:10],
        "vuln_status": cve.get("vulnStatus"),
        "source_identifier": cve.get("sourceIdentifier"),
        "description": descriptions[0] if descriptions else "",
        "cwes": cwes,
        "cpe_products": sorted(products),
        "reference_count": len(refs),
        "reference_tags": sorted(tags),
        "has_patch_ref": "Patch" in tags,
        "has_exploit_ref": "Exploit" in tags,
        "metrics": rows,
        "cvss": pick_cvss(rows),
    }


def fetch_cve(cve_id: str) -> dict[str, Any] | None:
    query = urllib.parse.urlencode({"cveId": cve_id})
    payload = get_json(f"{NVD_URL}?{query}", headers=_headers())
    items = payload.get("vulnerabilities", [])
    return parse_record(items[0]) if items else None


def search(params: dict[str, str], max_results: int = 2000) -> list[dict[str, Any]]:
    """Paged NVD search (dev-time discovery only, e.g. ``{"keywordSearch": "SIPROTEC"}``)."""
    out: list[dict[str, Any]] = []
    start = 0
    while True:
        paging = {"resultsPerPage": "2000", "startIndex": str(start)}
        query = urllib.parse.urlencode({**params, **paging})
        payload = get_json(f"{NVD_URL}?{query}", headers=_headers())
        out.extend(parse_record(i) for i in payload.get("vulnerabilities", []))
        start += int(payload.get("resultsPerPage", 0))
        if start >= int(payload.get("totalResults", 0)) or len(out) >= max_results:
            return out
        time.sleep(_pause())


def load_nvd(path: Path = NVD_PATH) -> dict[str, dict[str, Any]]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    records: dict[str, dict[str, Any]] = data["records"]
    return records


def load_cna_cvss(path: Path = CNA_CVSS_PATH) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    data: dict[str, dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    return data


def fetch(cve_ids: list[str]) -> dict[str, Any]:
    records: dict[str, Any] = {}
    missing: list[str] = []
    for i, cve_id in enumerate(sorted(set(cve_ids))):
        if i:
            time.sleep(_pause())
        rec = fetch_cve(cve_id)
        if rec is None:
            missing.append(cve_id)
        else:
            records[cve_id] = rec
    write_json(NVD_PATH, {"records": records, "not_found": missing})
    if not CNA_CVSS_PATH.exists():
        write_json(CNA_CVSS_PATH, {})
    return write_entry("nvd", NVD_URL, NVD_PATH, len(records))
