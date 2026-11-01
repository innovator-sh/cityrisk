"""P7-1: the explainer's facts bundle (engine/explain.py; research.md §15; D-703..D-705)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from cityrisk.config import load_actions, load_assumptions
from engine.attack_mc import top_paths
from engine.cascade import cascade
from engine.explain import Facts, build_facts, fmt_pct, fmt_phe, fmt_prob, mask_ids, tokens
from engine.likelihood import confidence
from engine.provenance import Badge
from engine.risk import evaluate, gateway_values, urgency_bands
from engine.state import CityState
from engine.whatif import ActionInstance, candidate_actions, run_whatif

ROOT = Path(__file__).resolve().parents[1]
EFFORT = {a.id: a.effort_hours for a in load_actions()}


@pytest.fixture(scope="module")
def demo() -> CityState:
    return CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())


@pytest.fixture(scope="module")
def results(demo: CityState) -> dict[str, object]:
    risk = evaluate(demo)
    g = gateway_values(demo, risk.trials, risk.seed)
    conf = [
        confidence(a, demo.vulns[a.asset_id], demo.traces[i]) for i, a in enumerate(demo.assets)
    ]
    return {
        "risk": risk,
        "gateway": g,
        "urgency": urgency_bands(g.G, demo.assumptions),
        "confidence": conf,
    }


def _facts(demo: CityState, results: dict[str, object], aid: str) -> Facts:
    return build_facts(
        demo,
        results["risk"],
        results["gateway"],
        results["urgency"],  # type: ignore[arg-type]
        results["confidence"],
        aid,
        top_paths(demo, aid, 3),
    )  # type: ignore[arg-type]


# ---- tokenizer and identifier masking (D-031, D-705) -------------------------------------------


def test_identifiers_are_masked_before_numbers() -> None:
    text = "CVE-2023-6448 via T0883 and T0866.001 on WTR-004, KEV 2023-12-11, P50 is 2.1%, §6.1"
    masked, found = mask_ids(text)
    assert set(found) == {
        "CVE-2023-6448",
        "T0883",
        "T0866.001",
        "WTR-004",
        "2023-12-11",
        "P50",
        "§6.1",
    }
    assert tokens(text) == {"2.1%"}


def test_tokens_read_plain_numbers() -> None:
    assert tokens("removes 3.65M PHE in 6 h across 12,000 beds (47.9%)") == {
        "3.65M",
        "6",
        "12,000",
        "47.9%",
    }


# ---- the bundle ---------------------------------------------------------------------------------


def test_facts_carry_engine_numbers(demo: CityState, results: dict[str, object]) -> None:
    f = _facts(demo, results, "PWR-001")
    risk, g = results["risk"], results["gateway"]
    i = demo.index["PWR-001"]
    assert f.data["asset"]["asset_id"] == "PWR-001"
    assert f.data["p"]["value"] == float(risk.P[i])  # type: ignore[attr-defined]
    assert f.data["g"]["rank"] == 1  # the VPN gateway carries the most city risk
    share = 100 * g.G[i] / risk.city_risk  # type: ignore[attr-defined]
    assert f.data["g"]["share_pct"] == pytest.approx(share)
    assert f.data["urgency"] == results["urgency"][i]  # type: ignore[index]
    assert f.data["confidence"] == results["confidence"][i]  # type: ignore[index]


def test_every_display_token_is_in_numbers(demo: CityState, results: dict[str, object]) -> None:
    """D-705: `numbers` is exactly what the validator will find in the display strings."""
    for aid in ("PWR-001", "ITS-001", "WTR-004", "PWR-003", "HLT-002"):
        f = _facts(demo, results, aid)
        for text in f.display_strings():
            assert tokens(text) <= f.numbers, (aid, text)
        assert f.numbers  # never empty: P and rank are always there


def test_ids_cover_what_the_facts_name(demo: CityState, results: dict[str, object]) -> None:
    f = _facts(demo, results, "WTR-004")
    assert "WTR-004" in f.ids and "CVE-2023-6448" in f.ids
    assert {k["cve_id"] for k in f.data["kev"]} <= f.ids
    for hop in f.data["path"]["hops"] if f.data["path"] else []:
        assert hop["asset_id"] in f.ids
    assert set(f.data["path"]["attack_ids"] if f.data["path"] else []) <= f.ids
    for text in f.display_strings():
        assert set(mask_ids(text)[1]) <= f.ids, text


def test_facts_cascade_victims(demo: CityState, results: dict[str, object]) -> None:
    """D-704: assets losing service in the single-asset cascade, by sector; health among them."""
    aid = "PWR-003"
    f = _facts(demo, results, aid)
    down0 = np.zeros((1, demo.V), dtype=bool)
    down0[0, demo.index[aid]] = True
    hours = cascade(demo, down0)[0]
    victims = [demo.assets[j] for j in np.flatnonzero(hours > 0) if demo.ids[j] != aid]
    by_sector: dict[str, int] = {}
    for a in victims:
        by_sector[a.sector] = by_sector.get(a.sector, 0) + 1
    assert f.data["cascade"]["by_sector"] == dict(sorted(by_sector.items()))
    assert f.data["cascade"]["count"] == len(victims) > 0
    assert f.data["cascade"]["health"] == by_sector.get("health", 0)


def test_best_action_is_the_planner_choice(demo: CityState, results: dict[str, object]) -> None:
    """D-703: the candidate with the most city risk removed per hour; delta equals run_whatif."""
    aid = "PWR-002"
    f = _facts(demo, results, aid)
    best = f.data["fix"]
    assert best is not None
    cands = [c.action for c in candidate_actions(demo, aid) if not c.refused]
    ratios = {(c.id, c.target): -run_whatif(demo, [c]).delta / EFFORT[c.id] for c in cands}
    chosen = (best["action"]["id"], best["action"]["target"])
    assert chosen in ratios
    assert ratios[chosen] == pytest.approx(max(ratios.values()), rel=1e-9)  # ties: either one
    full = run_whatif(demo, [ActionInstance(*chosen)])
    assert best["delta"] == pytest.approx(full.delta, rel=1e-9, abs=1e-6) and best["delta"] < 0
    assert best["delta_pct"] == pytest.approx(full.delta_pct, rel=1e-9, abs=1e-9)
    assert best["effort_hours"] == EFFORT[chosen[0]]


def test_refused_patch_names_its_compensating_alternative(
    demo: CityState, results: dict[str, object]
) -> None:
    f = _facts(demo, results, "WTR-004")  # unpatchable Unitronics PLC
    refused = f.data["refused"]
    assert refused and refused[0]["cve_id"] == "CVE-2023-6448"
    assert refused[0]["reason"].startswith("OT rule")
    assert f.data["fix"] is not None and f.data["fix"]["action"]["id"] != "patch_cve"
    alts = {(a["id"], a["target"]) for a in refused[0]["alternatives"]}
    alt = refused[0]["alternative"]
    assert alt is not None and (alt["action"]["id"], alt["action"]["target"]) in alts
    assert alt["delta"] < 0
    assert f.text["refused"][0]["alternative"]["action"] in " ".join(f.display_strings())


def test_band_is_shown_when_cached(demo: CityState, results: dict[str, object]) -> None:
    badge = Badge("GRAPH", "uncertainty band")
    f = build_facts(
        demo,
        results["risk"],
        results["gateway"],
        results["urgency"],  # type: ignore[arg-type]
        results["confidence"],
        "PWR-001",
        [],
        band=((0.5, 0.7, 0.82), badge),
    )  # type: ignore[arg-type]
    assert f.text["p_band"] == {"low": "P10 50%", "mid": "P50 70%", "high": "P90 82%"}
    assert {"50%", "70%", "82%"} <= f.numbers and f.badges["p_band"] == badge
    assert {"P10", "P50", "P90"} <= f.ids  # the labels the brief prints (D-710)
    assert f.data["path"] is None and f.text["path"] is None


def test_display_formats_match_the_dashboard() -> None:
    assert [fmt_phe(v) for v in (17_874_513, 104.4, 12_345, 1_234, 45.25, 2.5e9)] == [
        "17.9 M",
        "104",
        "12 k",
        "1.2 k",
        "45.3",
        "2.5 B",
    ]
    assert [fmt_prob(p) for p in (0.0, 0.004, 0.704, 0.125)] == ["0%", "<1%", "70%", "13%"]
    assert fmt_pct(-20.42) == "20.4%"
    # JavaScript toFixed rounds the exact binary value, half away from zero (D-705)
    assert [fmt_phe(1.45), fmt_pct(20.45), fmt_phe(4.35e6), fmt_phe(2.5), fmt_phe(0.25)] == [
        "1.4",
        "20.4%",
        "4.3 M",
        "2.5",
        "0.3",
    ]
    assert [fmt_prob(0.125), fmt_prob(0.115), fmt_prob(0.0049999)] == ["13%", "12%", "<1%"]


def test_kev_cves_with_dates(demo: CityState, results: dict[str, object]) -> None:
    f = _facts(demo, results, "PWR-001")
    kev = {k["cve_id"]: k["date_added"] for k in f.data["kev"]}
    expected = {v.cve_id: v.kev_date_added for v in demo.vulns["PWR-001"] if v.in_kev}
    assert kev == expected and kev


def test_decoy_facts_say_it_is_inert(demo: CityState, results: dict[str, object]) -> None:
    """The CVSS-10 mail server: no path, no city risk to remove."""
    f = _facts(demo, results, "ITS-001")
    assert f.data["g"]["share_pct"] < 1.0
    assert f.data["cvss_max"] == 10.0


def test_unknown_asset(demo: CityState, results: dict[str, object]) -> None:
    with pytest.raises(KeyError):
        _facts(demo, results, "NOPE-001")
