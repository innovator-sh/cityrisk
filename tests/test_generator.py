"""P1 Part B: the synthetic city (research.md §6.6; phase_1 tests)."""

from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Any

import pytest

from cityrisk import config
from cityrisk.io import read_csv, read_json
from cityrisk.models import Asset, Dependency, NetworkEdge, Vendor, Vulnerability
from feeds.cve_list import load_cve_list
from generator.build_city import build, write
from generator.graphs import boolean_closure, groups_of
from generator.narrative import reachable
from generator.scenarios import ScenarioError, apply_scenario
from generator.sectors import scale_composition

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "assets.json",
    "dependencies.csv",
    "network_edges.csv",
    "vulnerabilities.csv",
    "vendors.csv",
    "narrative.json",
    "build_meta.json",
)


@pytest.fixture(scope="module")
def demo() -> dict[str, Any]:
    return build("demo", "baseline")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_demo_has_exact_sector_counts(demo: dict[str, Any]) -> None:
    assert len(demo["assets"]) == 90
    counts = {
        s: sum(a["sector"] == s for a in demo["assets"])
        for s in config.load_profile("demo").sector_counts
    }
    assert counts == {
        "power": 20,
        "water": 16,
        "telecom": 10,
        "health": 12,
        "transport": 12,
        "iccc_iot": 14,
        "it_support": 6,
        "finance": 0,
    }


def test_written_files_round_trip_through_schema(demo: dict[str, Any], tmp_path: Path) -> None:
    write(demo, tmp_path)
    for rec in read_json(tmp_path / "assets.json"):
        Asset.model_validate(rec)
    for name, model in (
        ("dependencies.csv", Dependency),
        ("network_edges.csv", NetworkEdge),
        ("vulnerabilities.csv", Vulnerability),
        ("vendors.csv", Vendor),
    ):
        rows = read_csv(tmp_path / name, model)
        assert rows, name
        for row in rows:
            model.model_validate(row)


def test_two_builds_are_byte_identical(tmp_path: Path) -> None:
    write(build("demo", "baseline"), tmp_path / "a")
    write(build("demo", "baseline"), tmp_path / "b")
    for f in FILES:
        assert _sha(tmp_path / "a" / f) == _sha(tmp_path / "b" / f), f


def test_committed_city_matches_a_fresh_build(demo: dict[str, Any], tmp_path: Path) -> None:
    """`make seed` on a clean checkout must leave no git diff (P1 acceptance)."""
    write(demo, tmp_path)
    committed = ROOT / "data" / "city" / "baseline"
    for f in FILES:
        assert _sha(tmp_path / f) == _sha(committed / f), f"{f} drifted: run `make seed`"


def test_path1_network_and_dependency_chain(demo: dict[str, Any]) -> None:
    n = demo["narrative"]
    pairs = {(e["src"], e["dst"]): e for e in demo["network_edges"]}
    hops = n["path1"]["network"]
    for s, d in zip(hops, hops[1:], strict=False):
        assert pairs[(s, d)]["segmentation"] == "flat"
    by_id = {a["asset_id"]: a for a in demo["assets"]}
    assert [by_id[h]["asset_type"] for h in hops] == [
        "vpn_gateway",
        "jump_host",
        "hmi",
        "plc",
        "pump_station",
    ]
    g = groups_of(demo["dependencies"])
    dep = n["path1"]["dependency"]
    assert dep["plc"] in g[dep["pump_station"]][f"{dep['pump_station']}:control-plc"]
    assert len(dep["hospitals"]) == 3
    for h in dep["hospitals"]:
        assert g[h][f"{h}:water"] == [dep["pump_station"]]


def test_path2_reaches_substations_telecom_and_signals(demo: dict[str, Any]) -> None:
    n = demo["narrative"]
    vpn, scada = n["path2"]["network"]
    pairs = {(e["src"], e["dst"]) for e in demo["network_edges"]}
    subs = n["path2"]["substations"]
    assert (vpn, scada) in pairs and len(subs) >= 6
    assert all((scada, s) in pairs for s in subs)
    by_id = {a["asset_id"]: a for a in demo["assets"]}
    fed_types = {
        by_id[d["dst"]]["asset_type"]
        for d in demo["dependencies"]
        if d["dep_type"] == "power" and d["src"] in subs
    }
    assert {"core_exchange", "traffic_controller"} <= fed_types


def test_narrative_assets_carry_their_cves_and_weaknesses(demo: dict[str, Any]) -> None:
    roles = demo["narrative"]["roles"]
    by_id = {a["asset_id"]: a for a in demo["assets"]}
    vulns: dict[str, list[dict[str, Any]]] = {}
    for v in demo["vulnerabilities"]:
        vulns.setdefault(v["asset_id"], []).append(v)
    assert "shared_vendor_creds" in by_id[roles["vpn_gateway"]]["weaknesses"]
    assert any(v["in_kev"] for v in vulns[roles["vpn_gateway"]])
    plc = roles["unitronics_plc"]
    assert "default_creds" in by_id[plc]["weaknesses"] and by_id[plc]["patchable"] is False
    assert [v["cve_id"] for v in vulns[plc]] == ["CVE-2023-6448"]
    assert vulns[plc][0]["in_kev"] and vulns[plc][0]["p_source"] == "KEV_FLOOR"
    targets = demo["narrative"]["replay_targets"]
    assert vulns.get(targets["hai"]) and vulns.get(targets["msu"])  # p_local > 0 for the LR update
    assert by_id[targets["msu"]]["name"] == "Substation-07"
    assert by_id[targets["hai"]]["name"] == "Water Pump Stn-2"


def test_decoy_is_cvss10_with_no_path_into_ot(demo: dict[str, Any]) -> None:
    mail = demo["narrative"]["roles"]["decoy_mail_server"]
    by_id = {a["asset_id"]: a for a in demo["assets"]}
    assert by_id[mail]["exposure_class"] == "internet"
    assert max(v["cvss_base"] for v in demo["vulnerabilities"] if v["asset_id"] == mail) == 10.0
    assert not any(
        by_id[n]["zone"].startswith("ot_") for n in reachable(demo["network_edges"], mail)
    )
    assert not any(
        e["src"] == mail and by_id[e["dst"]]["zone"].startswith("ot_")
        for e in demo["network_edges"]
    )
    tens = {v["asset_id"] for v in demo["vulnerabilities"] if v["cvss_base"] == 10.0}
    assert tens == {mail}  # the decoy is the only CVSS 10.0 in the demo city


def test_only_vpn_and_mail_face_outside(demo: dict[str, Any]) -> None:
    exposed = {
        a["asset_type"] for a in demo["assets"] if a["exposure_class"] in ("internet", "vendor")
    }
    assert exposed == {"vpn_gateway", "mail_server"}


def test_crossing_edges_default_firewalled_except_narrative(demo: dict[str, Any]) -> None:
    n = demo["narrative"]
    hops = n["path1"]["network"]
    narrative_edges = set(zip(hops, hops[1:], strict=False))
    narrative_edges |= {tuple(n["path2"]["network"])} | {
        (n["path2"]["network"][1], s) for s in n["path2"]["substations"]
    }
    for e in demo["network_edges"]:
        if e["crosses_zone"] and (e["src"], e["dst"]) not in narrative_edges:
            assert e["segmentation"] == "firewalled", e


def test_dual_fed_anchor_survives_either_feeder(demo: dict[str, Any]) -> None:
    h = demo["narrative"]["test_anchors"]["dual_fed_hospital"]
    deps = demo["dependencies"]
    feeders = groups_of(deps)[h][f"{h}:power"]
    assert len(feeders) == 2
    assert all(d["tolerance_hours"] == 24 for d in deps if d["redundancy_group"] == f"{h}:power")
    for f in feeders:
        assert h not in boolean_closure(deps, {f})


def test_diesel_anchor_rides_through_its_feeder_outage(demo: dict[str, Any]) -> None:
    anchors = demo["narrative"]["test_anchors"]
    h, s = anchors["diesel_hospital"], anchors["diesel_provider"]
    deps = demo["dependencies"]
    by_id = {a["asset_id"]: a for a in demo["assets"]}
    assert groups_of(deps)[h][f"{h}:power"] == [s]
    assert [d["tolerance_hours"] for d in deps if d["redundancy_group"] == f"{h}:power"] == [8.0]
    assert by_id[s]["restore_time_hours"] == 6
    assert h not in boolean_closure(deps, {s}, ignore={(h, f"{h}:power")})


def test_hospitals_mix_dual_and_single_fed(demo: dict[str, Any]) -> None:
    g = groups_of(demo["dependencies"])
    hospitals = [a["asset_id"] for a in demo["assets"] if a["asset_type"] == "hospital"]
    sizes = {len(g[h][f"{h}:power"]) for h in hospitals}
    assert sizes == {1, 2}
    for h in hospitals:
        tol = [
            d["tolerance_hours"]
            for d in demo["dependencies"]
            if d["redundancy_group"] == f"{h}:power"
        ][0]
        assert (len(g[h][f"{h}:power"]) == 2 and tol == 24) or 4 <= tol <= 12


def test_vulnerabilities_only_from_cve_list(demo: dict[str, Any]) -> None:
    listed = {e.cve_id for e in load_cve_list()}
    assert {v["cve_id"] for v in demo["vulnerabilities"]} <= listed
    for v in demo["vulnerabilities"]:
        expected = "KEV_FLOOR" if v["in_kev"] else ("EPSS" if v["epss"] is not None else "MODEL")
        assert v["p_source"] == expected


def test_one_product_family_per_asset(demo: dict[str, Any]) -> None:
    family = {e.cve_id: e.family for e in load_cve_list()}
    per_asset: dict[str, set[str]] = {}
    for v in demo["vulnerabilities"]:
        per_asset.setdefault(v["asset_id"], set()).add(family[v["cve_id"]])
    assert all(len(f) == 1 for f in per_asset.values())


def test_provenance_marks_feed_fields(demo: dict[str, Any]) -> None:
    for a in demo["assets"]:
        prov = a["provenance"]
        assert set(prov) == set(a) - {"provenance"}
        assert prov["cpe_list"] == ("FEED" if a["cpe_list"] else "SYNTHETIC")
        assert all(v == "SYNTHETIC" for k, v in prov.items() if k != "cpe_list")


def test_coordinates_inside_bbox(demo: dict[str, Any]) -> None:
    for a in demo["assets"]:
        assert 18.90 <= a["lat"] <= 19.30 and 72.78 <= a["lon"] <= 72.98


@pytest.mark.parametrize("scenario", ["vendor_compromise", "iot_botnet", "insider_sldc"])
def test_scenarios_build_and_match_committed(scenario: str, tmp_path: Path) -> None:
    write(build("demo", scenario), tmp_path)
    committed = ROOT / "data" / "city" / scenario
    for f in FILES:
        assert _sha(tmp_path / f) == _sha(committed / f), f"{scenario}/{f} drifted"


def test_scenario_effects(demo: dict[str, Any]) -> None:
    roles = demo["narrative"]["roles"]
    vc = build("demo", "vendor_compromise")
    by_id = {a["asset_id"]: a for a in vc["assets"]}
    assert by_id[roles["vpn_gateway"]]["exposure_class"] == "internet"
    assert "shared_vendor_creds" in by_id[roles["power_scada"]]["weaknesses"]
    bot = build("demo", "iot_botnet")
    for a in bot["assets"]:
        if a["asset_type"] in ("cctv_vms", "traffic_controller"):
            assert {"snmp_misconfig", "remote_access_unrestricted"} <= set(a["weaknesses"])
    ins = build("demo", "insider_sldc")
    edge = next(
        e
        for e in ins["network_edges"]
        if e["src"] == roles["jump_host"] and e["dst"] == roles["power_scada"]
    )
    assert edge["segmentation"] == "flat" and edge["mfa"] is False


def test_bad_scenario_override_is_rejected(demo: dict[str, Any]) -> None:
    with pytest.raises(ScenarioError):
        apply_scenario(
            [
                {
                    "target": "assets",
                    "select": {"asset_type": ["no_such_type"]},
                    "add_weaknesses": ["snmp_misconfig"],
                }
            ],
            demo["assets"],
            demo["network_edges"],
            demo["vendors"],
            demo["narrative"]["roles"],
        )
    with pytest.raises(KeyError):
        build("demo", "no_such_scenario")


def test_scale_composition_matches_targets() -> None:
    design_power = {
        "vpn_gateway": 1,
        "jump_host": 1,
        "scada_server": 1,
        "hmi": 1,
        "historian": 1,
        "rtu": 3,
        "substation": 12,
    }
    for target in (20, 133, 1111):
        counts = scale_composition(design_power, target)
        assert sum(counts.values()) == target and min(counts.values()) >= 1
    assert scale_composition(design_power, 20) == design_power


def test_city_profile_builds_600_assets_fast() -> None:
    started = time.perf_counter()
    city = build("city", "baseline")
    elapsed = time.perf_counter() - started
    assert len(city["assets"]) == 600
    assert elapsed < 10.0, f"city build took {elapsed:.1f}s"
