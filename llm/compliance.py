"""Compliance references and the incident-report draft (P7-5, P7-6; research.md §12.2).

Every reference comes from ``config/controls.json`` and nothing else (decision §2 row 20: no RAG;
D-004). A reference with ``verified: false`` is served with ``tag: "UNVERIFIED"``. Which groups
apply to an asset (D-707): the refs of each action that applies to it (its candidate actions,
D-405), ``topics.asset_inventory`` always, ``topics.vendor`` when it has a vendor, and
``topics.incident_draft`` (CERT-In incident handling, CEA Regulations 2026) for power assets.

The incident draft's field list and reporting windows also come from ``controls.json``
(``topics.incident_draft``); the values come from the explainer's facts (D-706 for
``first_observed``).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from cityrisk.config import Controls, Ref
from cityrisk.models import Asset
from engine.explain import Facts

UNVERIFIED = "UNVERIFIED"
FOOTER = "Not legal advice."
INCIDENT_SECTORS = ("power",)  # CEA Regulations 2026 cover the power sector


def ref_out(r: Ref) -> dict[str, Any]:
    return {
        "ref": r.ref,
        "title": r.title,
        "note": r.note,
        "url": r.url,
        "verified": r.verified,
        "tag": None if r.verified else UNVERIFIED,
    }


def _group(kind: str, key: str, refs: Sequence[Ref]) -> dict[str, Any]:
    return {"kind": kind, "key": key, "refs": [ref_out(r) for r in refs]}


def refs_for(asset: Asset, action_ids: Sequence[str], controls: Controls) -> list[dict[str, Any]]:
    """``[{kind, key, refs}]``: one group per applicable action with refs, then the topics."""
    groups = [
        _group("action", a, controls.actions[a])
        for a in dict.fromkeys(action_ids)
        if controls.actions.get(a)
    ]
    topics = controls.topics
    groups.append(_group("topic", "asset_inventory", topics.asset_inventory))
    if asset.vendor_id:
        groups.append(_group("topic", "vendor", topics.vendor))
    if asset.sector in INCIDENT_SECTORS:
        groups.append(_group("topic", "incident_draft", topics.incident_draft.refs))
    return groups


# ---- the incident draft (P7-6) ------------------------------------------------------------------


def _vector(t: dict[str, Any]) -> str:
    path = t["path"]
    if path is None:
        return "no attack path from outside reaches this asset"
    how = (
        f"{path['chain']}"
        if path["hops"] != "1"
        else f"{path['entry']} reached directly from outside"
    )
    return f"{how}; techniques {path['attack_ids']}" if path["attack_ids"] else how


def _affected(t: dict[str, Any]) -> str:
    c = t["cascade"]
    if not c["by_sector"]:
        return f"no other asset loses service within {c['horizon']} h"
    return f"{c['count']} other assets lose service within {c['horizon']} h: {c['by_sector']}"


FIELDS: dict[str, Callable[[dict[str, Any], str | None], str | None]] = {
    "asset": lambda t, first: f"{t['asset_id']} ({t['name']})",
    "sector": lambda t, first: str(t["sector"]),
    "suspected_vector": lambda t, first: _vector(t),
    "affected_services": lambda t, first: _affected(t),
    "first_observed": lambda t, first: first,
}


def incident_draft(facts: Facts, controls: Controls, first_observed: str | None) -> dict[str, Any]:
    """The CERT-In / CSIRT-Power report fields, pre-filled; a configured field the code has no
    value for stays None. Windows in hours as configured; the sabotage window for power assets."""
    cfg = controls.topics.incident_draft
    t = facts.text
    power = facts.data["asset"]["sector"] in INCIDENT_SECTORS
    return {
        "asset_id": facts.asset_id,
        "fields": {
            name: (FIELDS[name](t, first_observed) if name in FIELDS else None)
            for name in cfg.fields
        },
        "reporting_window_hours": float(cfg.reporting_window_hours),
        "sabotage_window_hours": float(cfg.sabotage_window_hours) if power else None,
        "refs": [ref_out(r) for r in cfg.refs],
        "footer": FOOTER,
    }
