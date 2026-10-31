"""P7-5 and P7-6: compliance references and the incident draft, from config/controls.json only
(llm/compliance.py; research.md §12.2; D-004, D-706, D-707)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from cityrisk.config import Controls, load_assumptions, load_controls
from engine.attack_mc import top_paths
from engine.explain import Facts, build_facts
from engine.likelihood import confidence
from engine.risk import evaluate, gateway_values, urgency_bands
from engine.state import CityState
from engine.whatif import candidate_actions
from llm.compliance import FOOTER, UNVERIFIED, incident_draft, refs_for

ROOT = Path(__file__).resolve().parents[1]
CONTROLS_FILE = ROOT / "config" / "controls.json"


@pytest.fixture(scope="module")
def city() -> CityState:
    return CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())


@pytest.fixture(scope="module")
def controls() -> Controls:
    return load_controls()


def _facts(s: CityState, aid: str) -> Facts:
    risk = evaluate(s)
    g = gateway_values(s, risk.trials, risk.seed)
    u = urgency_bands(g.G, s.assumptions)
    c = [confidence(a, s.vulns[a.asset_id], s.traces[i]) for i, a in enumerate(s.assets)]
    return build_facts(s, risk, g, u, c, aid, top_paths(s, aid, 3))


def _action_ids(s: CityState, aid: str) -> list[str]:
    return list(dict.fromkeys(c.action.id for c in candidate_actions(s, aid)))


def _strings(obj: Any) -> set[str]:
    if isinstance(obj, str):
        return {obj}
    if isinstance(obj, dict):
        return set(obj) | {x for v in obj.values() for x in _strings(v)}
    if isinstance(obj, list):
        return {x for v in obj for x in _strings(v)}
    return set()


def test_compliance_only_from_config(city: CityState, controls: Controls) -> None:
    """Every string in every asset's references is in controls.json (keys or values), apart from
    the response's own field names and the UNVERIFIED tag."""
    allowed = _strings(json.loads(CONTROLS_FILE.read_text(encoding="utf-8")))
    structural = {"kind", "key", "refs", "action", "topic", "tag", UNVERIFIED}
    for a in city.assets:
        groups = refs_for(a, _action_ids(city, a.asset_id), controls)
        assert groups, a.asset_id
        assert _strings(groups) - structural <= allowed, a.asset_id


def test_groups_follow_the_asset(city: CityState, controls: Controls) -> None:
    """D-707: refs for each candidate action, inventory always, vendor with a vendor, the
    incident-reporting refs (CEA Regulations 2026) for power assets only."""
    plc = city.assets[city.index["WTR-004"]]
    groups = refs_for(plc, _action_ids(city, "WTR-004"), controls)
    keys = [(g["kind"], g["key"]) for g in groups]
    assert ("action", "patch_cve") in keys  # refused by the OT rule, but the guidance applies
    assert ("action", "segment") in keys
    assert ("topic", "asset_inventory") in keys and ("topic", "vendor") in keys
    assert ("topic", "incident_draft") not in keys  # water, not power
    scada = city.assets[city.index["PWR-003"]]
    power = {g["key"]: g for g in refs_for(scada, _action_ids(city, "PWR-003"), controls)}
    assert "CEA Regulations 2026" in {r["ref"] for r in power["incident_draft"]["refs"]}
    no_vendor = plc.model_copy(update={"vendor_id": None})
    assert "vendor" not in {g["key"] for g in refs_for(no_vendor, [], controls)}


def test_unverified_refs_are_tagged(city: CityState, controls: Controls) -> None:
    raw = json.loads(CONTROLS_FILE.read_text(encoding="utf-8"))
    raw["actions"]["segment"][0]["verified"] = False
    edited = Controls.model_validate(raw)
    groups = refs_for(city.assets[city.index["WTR-004"]], ["segment"], edited)
    seg = next(g for g in groups if g["key"] == "segment")
    assert seg["refs"][0]["tag"] == UNVERIFIED
    assert all(r["tag"] is None for r in seg["refs"][1:])


def test_unknown_action_has_no_refs(city: CityState, controls: Controls) -> None:
    groups = refs_for(city.assets[0], ["no_such_action"], controls)
    assert all(g["kind"] == "topic" for g in groups)


def test_incident_draft_fields_from_config(city: CityState, controls: Controls) -> None:
    f = _facts(city, "WTR-004")
    draft = incident_draft(f, controls, first_observed="2021-07-07T10:00:00")
    cfg = controls.topics.incident_draft
    assert list(draft["fields"]) == cfg.fields
    assert draft["reporting_window_hours"] == cfg.reporting_window_hours
    assert draft["sabotage_window_hours"] is None  # the CEA 24 h window is for power assets
    assert draft["footer"] == FOOTER == "Not legal advice."
    assert [r["ref"] for r in draft["refs"]] == [r.ref for r in cfg.refs]
    fields = draft["fields"]
    assert fields["asset"].startswith("WTR-004")
    assert fields["sector"] == "water"
    assert "PWR-001 → PWR-002 → WTR-002 → WTR-004" in fields["suspected_vector"]
    assert fields["affected_services"].startswith(f.text["cascade"]["count"])
    assert fields["first_observed"] == "2021-07-07T10:00:00"


def test_incident_draft_follows_an_edited_config(city: CityState, controls: Controls) -> None:
    raw = json.loads(CONTROLS_FILE.read_text(encoding="utf-8"))
    raw["topics"]["incident_draft"]["fields"] = ["sector", "asset", "new_field"]
    raw["topics"]["incident_draft"]["reporting_window_hours"] = 4
    edited = Controls.model_validate(raw)
    draft = incident_draft(_facts(city, "PWR-003"), edited, first_observed=None)
    assert list(draft["fields"]) == ["sector", "asset", "new_field"]
    assert draft["fields"]["new_field"] is None  # a field the code cannot fill stays empty
    assert draft["reporting_window_hours"] == 4
    assert draft["sabotage_window_hours"] == edited.topics.incident_draft.sabotage_window_hours


def test_entry_asset_vector(city: CityState, controls: Controls) -> None:
    draft = incident_draft(_facts(city, "PWR-001"), controls, first_observed=None)
    assert draft["fields"]["suspected_vector"].startswith("PWR-001 reached directly from outside")
    assert draft["fields"]["first_observed"] is None
