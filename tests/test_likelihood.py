"""P2-3: vulnerability likelihood and local exploit probability (research.md §10.1–10.3)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from cityrisk.config import load_assumptions
from cityrisk.models import Asset, NetworkEdge, Vulnerability
from engine.likelihood import edge_factor, load_model_predictions, local_probability

ROOT = Path(__file__).resolve().parents[1]
A = load_assumptions()
SAMPLE = ROOT / "tests" / "fixtures" / "cve_model_predictions.sample.json"


def _asset(**kw: Any) -> Asset:
    rec = json.loads((ROOT / "schemas" / "examples" / "asset.example.json").read_text())
    rec.update({"weaknesses": [], "edr": False, **kw})
    return Asset.model_validate(rec)


def _vuln(
    cve: str, epss: float | None, in_kev: bool = False, rw: str | None = None
) -> Vulnerability:
    return Vulnerability.model_validate(
        {
            "asset_id": "WTR-007",
            "cve_id": cve,
            "cvss_base": 9.8,
            "cvss_vector": None,
            "cvss_source": "NVD",
            "epss": epss,
            "epss_percentile": None if epss is None else 0.5,
            "epss_date": None if epss is None else "2026-10-30",
            "epss_model": None if epss is None else "v2026.06.15",
            "in_kev": in_kev,
            "kev_date_added": "2023-12-11" if in_kev else None,
            "kev_ransomware": (rw or "Unknown") if in_kev else None,
            "fix_available": False,
            "fix_type": "none",
            "p_source": "KEV_FLOOR" if in_kev else ("EPSS" if epss is not None else "MODEL"),
        }
    )


def test_epss_combines_by_noisy_or() -> None:
    t = local_probability(
        _asset(), [_vuln("CVE-2020-7540", 0.5), _vuln("CVE-2020-7565", 0.2)], A, {}
    )
    assert t.vuln_p == pytest.approx(1 - 0.5 * 0.8)
    assert t.p_local == pytest.approx(0.6) and t.p_source == "EPSS"


def test_kev_and_ransomware_floors() -> None:
    kev = local_probability(_asset(), [_vuln("CVE-2023-6448", 0.02, in_kev=True)], A, {})
    assert kev.p_local == pytest.approx(A.kev_floor) and kev.p_source == "KEV_FLOOR"
    rw = local_probability(_asset(), [_vuln("CVE-2023-27997", 0.5, True, "Known")], A, {})
    assert rw.p_local == pytest.approx(A.kev_ransomware_floor) and rw.p_source == "KEV_FLOOR"
    assert rw.contributions[0].source == "KEV_RANSOMWARE_FLOOR"


def test_weakness_floor_and_edr_and_cap() -> None:
    t = local_probability(
        _asset(weaknesses=["default_creds"]), [_vuln("CVE-2020-7540", 0.02)], A, {}
    )
    assert t.p_local == pytest.approx(0.6) and t.p_source == "WEAKNESS_FLOOR"
    assert t.floor_weakness == "default_creds"
    edr = local_probability(_asset(weaknesses=["default_creds"], edr=True), [], A, {})
    assert edr.p_local == pytest.approx(0.6 * A.edr_factor)
    none = local_probability(_asset(weaknesses=["legacy_os"]), [], A, {})  # no floor for legacy_os
    assert none.p_local == 0.0 and none.p_source is None
    capped = local_probability(_asset(), [_vuln("CVE-2018-13379", 1.0)], A, {})
    assert capped.p_local <= 1.0


def test_model_branch_uses_predictions_when_epss_missing() -> None:
    preds = load_model_predictions(SAMPLE)
    t = local_probability(_asset(), [_vuln("CVE-2024-27768", None)], A, preds)
    assert t.p_local == pytest.approx(0.12) and t.p_source == "MODEL"
    assert load_model_predictions(ROOT / "models" / "no_such_file.json") == {}


def test_no_epss_no_model_warns_and_contributes_zero() -> None:
    t = local_probability(_asset(), [_vuln("CVE-2024-27769", None)], A, {})
    assert t.p_local == 0.0 and t.warnings and t.contributions[0].source == "NONE"


@pytest.mark.parametrize(
    ("seg", "mfa", "monitored", "expected"),
    [
        ("flat", False, False, 0.8),
        ("firewalled", False, False, 0.1),
        ("flat", True, False, 0.8 * 0.3),
        ("vlan", True, True, 0.5 * 0.3 * 0.7),
        ("unidirectional", False, True, 0.0),
    ],
)
def test_edge_factor(seg: str, mfa: bool, monitored: bool, expected: float) -> None:
    edge = NetworkEdge.model_validate(
        {
            "src": "PWR-001",
            "dst": "PWR-002",
            "segmentation": seg,
            "mfa": mfa,
            "monitored": monitored,
            "crosses_zone": True,
            "protocol": "rdp",
        }
    )
    assert edge_factor(edge, A) == pytest.approx(expected)
