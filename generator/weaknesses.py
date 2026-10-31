"""Configuration weaknesses from the CERT-In 20-smart-city findings (P1-B2; research.md §6.6, E8).

Wording follows the guideline, not "exposed RDP" (erratum E8):
- ``remote_access_unrestricted``: "allowing remote connections to unauthorized computers"
  (observed in west/central/north cities, CERT-In Smart City Guidelines §2.3);
- ``snmp_misconfig``: "SNMP misconfiguration" (south, §2.3).
``default_creds`` (the Unitronics PLC, cf. CISA AA23-335A) and ``shared_vendor_creds`` (the vendor
VPN) are placed by the narrative (P1-B4). Probabilities per asset type are SYNTHETIC design values
in ``config/city_design.yaml``.
"""

from __future__ import annotations

from typing import Any

from cityrisk.rng import stream

CERT_IN_WORDING = {
    "remote_access_unrestricted": "allowing remote connections to unauthorized computers",
    "snmp_misconfig": "SNMP misconfiguration",
}


def apply_weaknesses(assets: list[dict[str, Any]], design: dict[str, Any], seed: int) -> None:
    """Draw each type's weaknesses with its configured probability (sorted, unique)."""
    rng = stream(seed, "generator.weaknesses")
    for a in sorted(assets, key=lambda x: x["asset_id"]):
        probs: dict[str, float] = design["asset_types"][a["asset_type"]].get("weaknesses", {})
        drawn = {w for w, p in sorted(probs.items()) if rng.random() < p}
        a["weaknesses"] = sorted(set(a["weaknesses"]) | drawn)


def add_weaknesses(asset: dict[str, Any], weaknesses: list[str]) -> None:
    asset["weaknesses"] = sorted(set(asset["weaknesses"]) | set(weaknesses))
