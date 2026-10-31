"""P1 Part A: the committed feed cache is complete, consistent and usable offline."""

from __future__ import annotations

import gzip
import re

import pytest

from feeds import fetch_all
from feeds.cve_list import load_cve_list
from feeds.fetch_all import stale_feeds
from feeds.fetch_attack_ics import extract, load_attack_ics
from feeds.fetch_epss import load_epss, parse_bulk_header
from feeds.fetch_kev import load_kev, validate_kev
from feeds.fetch_nvd import load_nvd, parse_record, pick_cvss
from feeds.http import NetworkDisabled, get_bytes
from feeds.manifest import read_manifest, verify_manifest

CVES = load_cve_list()


def test_every_listed_cve_is_cached() -> None:
    cached = set(load_kev()) | set(load_nvd())
    missing = [e.cve_id for e in CVES if e.cve_id not in cached]
    assert not missing


def test_unitronics_default_password_cve_is_in_kev() -> None:
    kev = load_kev()
    assert "CVE-2023-6448" in {e.cve_id for e in CVES}
    assert kev["CVE-2023-6448"]["dateAdded"] == "2023-12-11"


def test_manifest_complete_and_hashes_match() -> None:
    feeds = read_manifest()["feeds"]
    for name in ("kev", "epss", "nvd", "attack_ics"):
        entry = feeds[name]
        assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]), name
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", entry["fetched_at"]), name
        assert entry["record_count"] > 0, name
    assert verify_manifest() == []


def test_fetch_all_verifies_cache_offline() -> None:
    assert fetch_all.main([]) == 0  # tests run with the network disabled


def test_every_listed_cve_has_cvss() -> None:
    nvd = load_nvd()
    assert all(nvd[e.cve_id]["cvss"] is not None for e in CVES)


def test_exactly_one_cvss_10_decoy_mail_cve() -> None:
    nvd = load_nvd()
    mail = [e for e in CVES if e.intended_asset_type == "mail_server"]
    assert len(mail) == 1
    assert nvd[mail[0].cve_id]["cvss"]["cvss_base"] == 10.0
    assert mail[0].cve_id not in load_kev()
    ot_types = {
        "plc",
        "hmi",
        "scada_server",
        "historian",
        "rtu",
        "substation",
        "pump_station",
        "treatment_plant",
        "traction_substation",
    }
    ot_tens = [
        e.cve_id
        for e in CVES
        if e.intended_asset_type in ot_types and nvd[e.cve_id]["cvss"]["cvss_base"] == 10.0
    ]
    assert not ot_tens


def test_epss_model_version_recorded() -> None:
    epss = load_epss()
    assert epss["model_version"] and epss["model_version"].startswith("v")
    assert read_manifest()["feeds"]["epss"]["model_version"] == epss["model_version"]
    for cve_id in (e.cve_id for e in CVES):
        s = epss["scores"][cve_id]
        assert s is None or 0.0 <= s["epss"] <= 1.0


def test_attack_ics_has_research_candidates() -> None:
    techniques = load_attack_ics()
    # research.md §10.3 candidates; T0812 is absent from collection 20.0 (defects.md D-105).
    for tid in ("T0883", "T0859", "T0886", "T0866", "T0831"):
        assert tid in techniques


def test_cve_families_are_single_asset_type() -> None:
    types: dict[str, set[str]] = {}
    for e in CVES:
        types.setdefault(e.family, set()).add(e.intended_asset_type)
    assert all(len(t) == 1 for t in types.values())


# ---- parsers, on tiny inline payloads (no network) ----


def _nvd_item(metrics: dict[str, list[dict[str, object]]]) -> dict[str, object]:
    return {
        "cve": {
            "id": "CVE-2000-0001",
            "published": "2020-01-02T00:00:00.000",
            "descriptions": [{"lang": "en", "value": "demo"}],
            "metrics": metrics,
            "weaknesses": [{"description": [{"lang": "en", "value": "CWE-79"}]}],
            "configurations": [
                {
                    "nodes": [
                        {
                            "cpeMatch": [
                                {
                                    "vulnerable": True,
                                    "criteria": "cpe:2.3:a:acme:widget:1.0:*:*:*:*:*:*:*",
                                }
                            ]
                        }
                    ]
                }
            ],
            "references": [{"url": "u", "tags": ["Patch"]}],
        }
    }


def _metric(source: str, kind: str, score: float) -> dict[str, object]:
    return {
        "source": source,
        "type": kind,
        "cvssData": {"version": "3.1", "baseScore": score, "vectorString": "CVSS:3.1/x"},
    }


def test_parse_record_prefers_nvd_primary() -> None:
    rec = parse_record(
        _nvd_item(
            {
                "cvssMetricV31": [
                    _metric("cna@example.com", "Secondary", 9.0),
                    _metric("nvd@nist.gov", "Primary", 7.5),
                ]
            }
        )
    )
    assert rec["cvss"]["cvss_base"] == 7.5 and rec["cvss"]["cvss_source"] == "NVD"
    assert rec["cwes"] == ["CWE-79"] and rec["cpe_products"] == ["acme:widget"]
    assert rec["has_patch_ref"] is True and rec["published"] == "2020-01-02"


def test_pick_cvss_falls_back_to_cna() -> None:
    rows = [
        {
            "metric": "cvssMetricV31",
            "version": "3.1",
            "source": "cna@example.com",
            "type": "Secondary",
            "base_score": 8.6,
            "vector": "v",
        }
    ]
    picked = pick_cvss(rows)
    assert picked is not None and picked["cvss_source"] == "CNA" and picked["cvss_base"] == 8.6
    assert pick_cvss([]) is None


def test_parse_bulk_header() -> None:
    gz = gzip.compress(b"#model_version:v2026.06.15,score_date:2026-10-30T12:03:08Z\ncve,epss\n")
    assert parse_bulk_header(gz) == ("v2026.06.15", "2026-10-30")


def test_validate_kev_rejects_missing_fields() -> None:
    with pytest.raises(ValueError):
        validate_kev({"vulnerabilities": [{"cveID": "CVE-2000-0001"}]})


def test_attack_extract_skips_revoked() -> None:
    bundle = {
        "objects": [
            {"type": "x-mitre-collection", "x_mitre_version": "1.0"},
            {
                "type": "attack-pattern",
                "name": "Live",
                "external_references": [
                    {"source_name": "mitre-attack", "external_id": "T0001", "url": "u"}
                ],
            },
            {
                "type": "attack-pattern",
                "name": "Old",
                "revoked": True,
                "external_references": [
                    {"source_name": "mitre-attack", "external_id": "T0002", "url": "u"}
                ],
            },
        ]
    }
    out = extract(bundle)
    assert [t["technique_id"] for t in out["techniques"]] == ["T0001"]
    assert out["collection_version"] == "1.0"


def test_fetchers_refuse_without_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CITYRISK_ALLOW_NET", raising=False)
    with pytest.raises(NetworkDisabled):
        get_bytes("https://example.com")


def test_stale_feeds_detects_new_listed_cves() -> None:
    have = {name: {} for name in fetch_all.REQUIRED}
    listed = {e.cve_id for e in CVES}
    assert stale_feeds(have, listed) == set()
    assert stale_feeds(have, listed | {"CVE-2099-0001"}) == {"nvd", "epss"}
    assert stale_feeds({"kev": {}}, listed) >= {"epss", "nvd", "attack_ics"}


def test_pick_cvss_labels_cisa_sources() -> None:
    rows = [
        {
            "metric": "cvssMetricV31",
            "version": "3.1",
            "source": "ics-cert@hq.dhs.gov",
            "type": "Secondary",
            "base_score": 8.1,
            "vector": "v",
        }
    ]
    picked = pick_cvss(rows)
    assert picked is not None and picked["cvss_source"] == "CISA"


def test_nvd_records_keep_reference_tags() -> None:
    nvd = load_nvd()
    assert all(isinstance(nvd[e.cve_id].get("reference_tags"), list) for e in CVES)
