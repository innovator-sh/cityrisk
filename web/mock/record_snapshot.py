"""Record the merged P2 engine's output on the demo city as mock fixtures (defects.md D-601).

Run from the repository root:  python web/mock/record_snapshot.py [--out web/mock/fixtures]

The baseline scenario gets the full set (health, city, assets, per-asset detail, graphs, cascades,
what-ifs, plan, assumptions). The other scenarios get `city.json` and `assets.json` so the scenario
switcher changes the ranking. Every number is `{value, badge}` and every badge detail ends with
"(recorded snapshot)". Pieces the engine cannot produce yet (timeline, replay, uncertainty, model
card, explain) are hand-written and say so in their badge detail. Shapes follow web/src/api/types.ts.
This is a dev-time tool: it never runs in the browser and is not part of the Python test suite.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from cityrisk.config import load_assumptions  # noqa: E402
from engine import risk  # noqa: E402
from engine.attack_mc import top_paths  # noqa: E402
from engine.bench import effective_targets  # noqa: E402
from engine.cascade import cascade  # noqa: E402
from engine.provenance import (  # noqa: E402
    Badge,
    assumption_badge,
    feed_badge,
    graph_badge,
    synthetic_badge,
)
from engine.state import CityState  # noqa: E402
from engine.whatif import ActionInstance, _actions, run_whatif  # noqa: E402

SUFFIX = " (recorded snapshot)"
SCENARIOS = ["baseline", "vendor_compromise", "iot_botnet", "insider_sldc"]
PROB_KEYS = ("kev_", "weakness_floor.", "edr_factor", "entry_weight.", "seg_base.", "mfa_factor")
PROB_KEYS += ("monitored_factor",)


def badge(b: Badge, suffix: str = SUFFIX) -> dict[str, str]:
    return {"kind": b.kind, "detail": b.detail + suffix}


def num(value: float, b: Badge, suffix: str = SUFFIX) -> dict[str, Any]:
    v = float(value)
    return {"value": round(v, 6) if abs(v) < 1e6 else round(v, 2), "badge": badge(b, suffix)}


def write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as fh:  # LF on every OS
        fh.write(text)


def confidence(p_source: str | None, in_kev: bool, exposure: str) -> str:
    """P4 guide: High = a KEV vuln on an internet/vendor-exposed asset; Medium = EPSS (or KEV
    elsewhere); Low = MODEL / weakness floor / no probability."""
    if in_kev and exposure in ("internet", "vendor"):
        return "High"
    if p_source in ("EPSS", "KEV_FLOOR"):
        return "Medium"
    return "Low"


def top_driver(p_source: str | None, floor_weakness: str | None) -> str:
    return {
        "KEV_FLOOR": "Flaw on the CISA exploited list",
        "EPSS": "Known flaw with an exploit score",
        "MODEL": "Flaw rated by the exploit model",
        "WEAKNESS_FLOOR": f"Weakness: {(floor_weakness or '').replace('_', ' ')}",
        None: "Reached only through other assets",
    }[p_source]


def decile(rank: int, n: int) -> int:
    """10 = top tenth by gateway value."""
    return max(1, 10 - int((rank - 1) * 10 / n))


def evaluate(scenario: str) -> tuple[CityState, risk.RiskResult, risk.GatewayResult, list[str]]:
    state = CityState.from_dir(ROOT / "data" / "city" / scenario, load_assumptions())
    res = risk.evaluate(state)
    g = risk.gateway_values(state, res.trials, res.seed)
    return state, res, g, risk.urgency_bands(g.G, state.assumptions)


def asset_summaries(state: CityState, res: risk.RiskResult, g: risk.GatewayResult, urg: list[str]):
    n = state.V
    order = sorted(range(n), key=lambda i: (-g.G[i], state.ids[i]))
    rank = {i: r + 1 for r, i in enumerate(order)}
    nvd = feed_badge("nvd")
    out: list[dict[str, Any]] = []
    for i in order:
        a = state.assets[i]
        tr = state.trace(a.asset_id)
        vs = state.vulns[a.asset_id]
        cvss = max((v.cvss_base for v in vs), default=None)
        out.append(
            {
                "asset_id": a.asset_id,
                "name": a.name,
                "sector": a.sector,
                "asset_type": a.asset_type,
                "zone": a.zone,
                "exposure_class": a.exposure_class,
                "lat": a.lat,
                "lon": a.lon,
                "rank": rank[i],
                "P": num(res.P[i], res.badges["P"]),
                "G": num(g.G[i], g.badges["G"]),
                "G_share": num(100.0 * g.G[i] / res.city_risk, graph_badge(["mc_trials"])),
                "R": num(res.R[i], res.badges["R"]),
                "cvss_max": num(cvss, nvd) if cvss is not None else None,
                "urgency": urg[i],
                "confidence": confidence(tr.p_source, any(v.in_kev for v in vs), a.exposure_class),
                "top_driver": top_driver(tr.p_source, tr.floor_weakness),
                "patchable": a.patchable,
                "weaknesses": list(a.weaknesses),
            }
        )
    return out


def city_payload(state, res, g, summaries, scenario: str) -> dict[str, Any]:
    sectors: dict[str, int] = {}
    for a in state.assets:
        sectors[a.sector] = sectors.get(a.sector, 0) + 1
    return {
        "profile": state.assumptions.profile,
        "scenario": scenario,
        "asset_count": state.V,
        "sector_counts": sectors,
        "city_risk": num(res.city_risk, res.badges["city_risk"]),
        "city_risk_se": num(res.city_risk_se, res.badges["city_risk_se"]),
        "band": None,
        "threat_level": {"level": "baseline", "ratio": None},
        "top": summaries[:5],
    }


# ---- what-if table ---------------------------------------------------------------------------


def whatif_payload(state: CityState, r) -> dict[str, Any]:
    changed = sorted(r.changed_assets, key=lambda c: -abs(c.p_after - c.p_before))[:12]
    gb = r.badges
    return {
        "before": num(r.before, gb["before"]),
        "after": num(r.after, gb["after"]),
        "delta": num(r.delta, gb["delta"]),
        "delta_pct": num(r.delta_pct, gb["delta_pct"]),
        "changed_assets": [
            {
                "asset_id": c.asset_id,
                "p_before": num(c.p_before, c.badges["p_before"]),
                "p_after": num(c.p_after, c.badges["p_after"]),
            }
            for c in changed
        ],
        "refusals": [
            {
                "action": {"id": x.action.id, "target": x.action.target},
                "reason": x.reason,
                "alternatives": [{"id": y.id, "target": y.target} for y in x.alternatives],
            }
            for x in r.refusals
        ],
    }


def target_assets(action_id: str, target: str) -> list[str]:
    if "->" in target:
        return target.split("->")
    return [target.split(":")[0]]


def record_whatifs(state: CityState) -> dict[str, Any]:
    table: dict[str, Any] = {}
    specs = _actions()
    for aid in specs:
        for act in effective_targets(state, aid, 100_000):
            table[f"{act.id}|{act.target}"] = whatif_payload(state, run_whatif(state, [act]))
    # OT-rule refusals: patching a CVE on an unpatchable asset
    for a in state.assets:
        if not a.patchable:
            for v in state.vulns[a.asset_id]:
                act = ActionInstance("patch_cve", f"{a.asset_id}:{v.cve_id}")
                table[f"{act.id}|{act.target}"] = whatif_payload(state, run_whatif(state, [act]))
    return table


# ---- per-asset detail ------------------------------------------------------------------------


def impact_by_sector(state: CityState, i: int) -> list[dict[str, Any]]:
    down0 = np.zeros((1, state.V), dtype=bool)
    down0[0, i] = True
    hours = cascade(state, down0)[0]
    phe: dict[str, float] = {}
    for j, a in enumerate(state.assets):
        v = float(hours[j] * state.loss_rate[j])
        if v > 0:
            phe[a.sector] = phe.get(a.sector, 0.0) + v
    b = graph_badge(["horizon_hours", "cascade_step_hours", "life_safety_multiplier"])
    return [{"sector": s, "phe": num(v, b)} for s, v in sorted(phe.items(), key=lambda kv: -kv[1])]


def controls_for(asset, vulns, edges, deps, controls: dict[str, list[dict[str, Any]]]):
    applicable = []
    if any(v.fix_available for v in vulns):
        applicable.append("patch_cve")
    if edges:
        applicable += ["segment", "enable_mfa", "monitor", "unidirectional_gateway"]
    if "default_creds" in asset.weaknesses:
        applicable.append("remove_default_creds")
    if {"snmp_misconfig", "remote_access_unrestricted"} & set(asset.weaknesses):
        applicable.append("disable_service")
    if asset.exposure_class in ("internet", "vendor"):
        applicable.append("remove_exposure")
    if deps:
        applicable.append("backup_upgrade")
    out = []
    for act in dict.fromkeys(applicable):
        for r in controls.get(act, []):
            out.append(
                {"action": act, "ref": r["ref"], "title": r.get("title"), "url": r.get("url"),
                 "verified": bool(r.get("verified"))}
            )
    return out


def asset_details(state, res, g, summaries, whatifs, controls) -> dict[str, Any]:
    by_id = {s["asset_id"]: s for s in summaries}
    specs = _actions()
    nvd, epss = feed_badge("nvd"), feed_badge("epss")
    in_edges: dict[str, list] = {}
    for e in state.edges:
        in_edges.setdefault(e.src, []).append(e)
        in_edges.setdefault(e.dst, []).append(e)
    out_deps: dict[str, list] = {}
    for d in state.deps:
        out_deps.setdefault(d.dst, []).append(d)
        out_deps.setdefault(d.src, []).append(d)
    # fixes: single-action what-ifs touching the asset, best first
    fixes_for: dict[str, list[dict[str, Any]]] = {}
    for key, w in whatifs.items():
        action, target = key.split("|", 1)
        if w["delta"]["value"] >= 0:
            continue
        fix = {
            "action": {"id": action, "target": target},
            "effort_hours": num(specs[action].effort_hours,
                                assumption_badge(f"actions.{action}.effort_hours")),
            "delta": w["delta"],
            "delta_pct": w["delta_pct"],
        }
        for aid in target_assets(action, target):
            if aid in by_id:
                fixes_for.setdefault(aid, []).append(fix)
    details: dict[str, Any] = {}
    for i, a in enumerate(state.assets):
        tr = state.trace(a.asset_id)
        vs = state.vulns[a.asset_id]
        reach = float(res.P[i] / tr.p_local) if tr.p_local > 0 else 0.0
        refusals = []
        for v in vs:
            w = whatifs.get(f"patch_cve|{a.asset_id}:{v.cve_id}")
            if w and w["refusals"]:
                refusals += w["refusals"]
        detail = dict(by_id[a.asset_id])
        detail.update(
            {
                "vulns": [
                    {
                        "cve_id": v.cve_id,
                        "cvss": num(v.cvss_base, nvd),
                        "cvss_source": v.cvss_source,
                        "epss": num(v.epss, epss) if v.epss is not None else None,
                        "in_kev": v.in_kev,
                        "kev_date_added": v.kev_date_added,
                        "kev_ransomware": v.kev_ransomware,
                        "fix_available": v.fix_available,
                        "fix_type": v.fix_type,
                        "p_source": v.p_source,
                    }
                    for v in sorted(vs, key=lambda x: x.cve_id)
                ],
                "why": {
                    "contributions": [
                        {"cve_id": c.cve_id, "p_v": num(c.p_v, c.badges["p_v"]), "source": c.source}
                        for c in tr.contributions
                    ],
                    "vuln_p": num(tr.vuln_p, tr.badges["vuln_p"]),
                    "weakness_floor": num(tr.weakness_floor, tr.badges["weakness_floor"]),
                    "floor_weakness": tr.floor_weakness,
                    "edr_factor": num(tr.edr_factor, tr.badges["edr_factor"]),
                    "p_local": num(tr.p_local, tr.badges["p_local"]),
                    "p_source": tr.p_source,
                    "entry_weight": num(
                        state.entry_w[i], assumption_badge(f"entry_weight.{a.exposure_class}")
                    ),
                    "reach": num(reach, graph_badge(["seg_base", "mfa_factor", "monitored_factor"])),
                    "impact_single": num(res.impact_single[i], res.badges["impact_single"]),
                    "impact_by_sector": impact_by_sector(state, i),
                    "warnings": list(tr.warnings),
                },
                "paths": [
                    {
                        "hops": [
                            {
                                "asset_id": h.asset_id,
                                "name": state.assets[state.index[h.asset_id]].name,
                                "p_local": num(h.p_local, h.badges["p_local"]),
                                "f_in": num(h.f_in, h.badges["f_in"]),
                                "attack_ids": h.attack_ids,
                            }
                            for h in p.hops
                        ],
                        "prob": num(p.prob, p.badges["prob"]),
                    }
                    for p in top_paths(state, a.asset_id, 3)
                ],
                "controls": controls_for(
                    a, vs, in_edges.get(a.asset_id, []), out_deps.get(a.asset_id, []), controls
                ),
                "fixes": sorted(fixes_for.get(a.asset_id, []), key=lambda f: f["delta"]["value"])[:6],
                "refusals": refusals,
            }
        )
        details[a.asset_id] = detail
    return details


# ---- graphs, cascades ------------------------------------------------------------------------


def graphs(state: CityState, summaries) -> dict[str, Any]:
    rank = {s["asset_id"]: s for s in summaries}
    n = state.V
    nodes = []
    for a in state.assets:
        s = rank[a.asset_id]
        nodes.append(
            {
                "data": {
                    "id": a.asset_id,
                    "label": a.name,
                    "sector": a.sector,
                    "zone": a.zone,
                    "asset_type": a.asset_type,
                    "lat": a.lat,
                    "lon": a.lon,
                    "g_decile": num(decile(s["rank"], n), graph_badge(["mc_trials"]),
                                    " (recorded snapshot; decile of G, 10 = top)"),
                    "G_share": s["G_share"],
                }
            }
        )
    fb = graph_badge(["seg_base", "mfa_factor", "monitored_factor"])
    net_edges = [
        {
            "data": {
                "id": f"n:{e.src}->{e.dst}",
                "source": e.src,
                "target": e.dst,
                "kind": "network",
                "f": num(state.f[k], fb),
                "segmentation": e.segmentation,
                "mfa": e.mfa,
                "monitored": e.monitored,
                "protocol": e.protocol,
                "crosses_zone": e.crosses_zone,
            }
        }
        for k, e in enumerate(state.edges)
    ]
    dep_edges = [
        {
            "data": {
                "id": f"d:{d.src}->{d.dst}:{d.dep_type}",
                "source": d.src,
                "target": d.dst,
                "kind": "dependency",
                "dep_type": d.dep_type,
                "tolerance_hours": num(d.tolerance_hours, synthetic_badge("generated backup")),
                "redundancy_group": d.redundancy_group,
            }
        }
        for d in state.deps
    ]
    return {
        "network": {"kind": "network", "elements": {"nodes": nodes, "edges": net_edges}},
        "dependency": {"kind": "dependency", "elements": {"nodes": nodes, "edges": dep_edges}},
    }


def with_horizon(state: CityState, hours: float) -> CityState:
    s = state.copy()
    s.assumptions = state.assumptions.model_copy(update={"horizon_hours": hours})
    return s


def cascades(state: CityState, res) -> dict[str, Any]:
    step = state.assumptions.cascade_step_hours
    n_steps = int(round(state.assumptions.horizon_hours / step))
    gb = graph_badge(["horizon_hours", "cascade_step_hours"])
    horizons = [with_horizon(state, k * step) for k in range(n_steps + 1)]
    out: dict[str, Any] = {}
    for i, a in enumerate(state.assets):
        down0 = np.zeros((1, state.V), dtype=bool)
        down0[0, i] = True
        lost = [cascade(h, down0)[0] if k > 0 else np.zeros(state.V) for k, h in enumerate(horizons)]
        steps = []
        for k in range(n_steps):
            down = [state.ids[j] for j in np.nonzero(lost[k + 1] - lost[k] > 1e-9)[0]]
            steps.append({"t": num(k * step, gb), "down": down})
        total = lost[-1]
        out[a.asset_id] = {
            "asset_id": a.asset_id,
            "impact": num(res.impact_single[i], res.badges["impact_single"]),
            "steps": steps,
            "hours_lost": [
                {"asset_id": state.ids[j], "hours": num(total[j], gb)}
                for j in np.nonzero(total > 0)[0]
            ],
        }
    return out


# ---- plan (recorded greedy, mock planner) ----------------------------------------------------


def plan(state: CityState, res, whatifs, budget: float = 40.0) -> dict[str, Any]:
    specs = _actions()
    mb = lambda d: Badge("GRAPH", d)  # noqa: E731
    note = "mock planner: greedy on recorded engine what-ifs, not the P5 planner"

    def curve_and_steps(order: list[ActionInstance]):
        chosen: list[ActionInstance] = []
        hours = 0.0
        steps, curve = [], [{"hours": num(0, mb(note)), "city_risk": num(res.city_risk, mb(note))}]
        prev = res.city_risk
        for act in order:
            cost = specs[act.id].effort_hours
            if hours + cost > budget:
                continue
            chosen.append(act)
            hours += cost
            r = run_whatif(state, chosen)
            steps.append(
                {
                    "action": {"id": act.id, "target": act.target},
                    "asset_id": target_assets(act.id, act.target)[0],
                    "effort_hours": num(cost, assumption_badge(f"actions.{act.id}.effort_hours")),
                    "delta": num(r.after - prev, mb(note)),
                    "cumulative_hours": num(hours, mb(note)),
                    "cumulative_removed": num(res.city_risk - r.after, mb(note)),
                    "compensating_for": None,
                }
            )
            curve.append({"hours": num(hours, mb(note)), "city_risk": num(r.after, mb(note))})
            prev = r.after
        return steps, curve

    ranked = sorted(
        (k for k, w in whatifs.items() if w["delta"]["value"] < 0 and not w["refusals"]),
        key=lambda k: whatifs[k]["delta"]["value"] / specs[k.split("|")[0]].effort_hours,
    )
    ours_order = [ActionInstance(*k.split("|", 1)) for k in ranked[:40]]
    # CVSS-first baseline: patch_cve by descending CVSS (the OT rule refuses unpatchable assets)
    by_cvss = sorted(
        ((v.cvss_base, a.asset_id, v.cve_id) for a in state.assets for v in state.vulns[a.asset_id]
         if a.patchable), reverse=True)
    base_order = [ActionInstance("patch_cve", f"{aid}:{cve}") for _, aid, cve in by_cvss]
    ours, ours_curve = curve_and_steps(ours_order)
    base, base_curve = curve_and_steps(base_order)
    refusals = [r for k, w in whatifs.items() if k.startswith("patch_cve|") for r in w["refusals"]]
    return {
        "budget_hours": num(budget, assumption_badge("planner.budget_hours")),
        "ours": ours,
        "baseline": base,
        "ours_curve": ours_curve,
        "baseline_curve": base_curve,
        "ot_refusals": refusals,
    }


# ---- hand-written pieces ---------------------------------------------------------------------


def assumptions_payload(state: CityState) -> dict[str, Any]:
    flat: dict[str, float] = {}

    def walk(prefix: str, value: Any) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                walk(f"{prefix}.{k}" if prefix else k, v)
        elif isinstance(value, bool) or not isinstance(value, int | float):
            return
        else:
            flat[prefix] = float(value)

    walk("", state.assumptions.model_dump())
    items = []
    for key, v in flat.items():
        editable = key.startswith(PROB_KEYS)
        b = assumption_badge(key)
        items.append(
            {
                "key": key,
                "value": num(v, b, ""),
                "default": num(v, b, ""),
                "min": num(0.0, b, "") if editable else None,
                "max": num(1.0, b, "") if editable else None,
            }
        )
    specs = _actions()
    actions = [
        {
            "id": aid,
            "target": s.target,
            "effort_hours": num(s.effort_hours, assumption_badge(f"actions.{aid}.effort_hours"), ""),
            "ot_rule_applies": s.ot_rule_applies,
            "description": s.description,
        }
        for aid, s in specs.items()
    ]
    return {"items": items, "actions": actions}


def timeline_payload(state: CityState, res, summaries) -> dict[str, Any]:
    """Hand-written replay series scaled to the real city risk; KEV markers are real (from P1)."""
    mock = Badge("GRAPH", "mock series scaled to the recorded city risk, not engine output")
    base = res.city_risk
    shape = [1.0, 1.0, 1.0, 1.0, 1.0, 1.002, 1.035, 1.097, 1.16, 1.211, 1.242, 1.25, 1.245, 1.238,
             1.234, 1.23]
    points = []
    for k, m in enumerate(shape):
        level = "high" if m >= 1.3 else "elevated" if m >= 1.1 else "baseline"
        points.append(
            {
                "ts": f"2026-10-31T14:{k * 2:02d}:00Z",
                "asset_id": "WTR-009",
                "score": num(0.2 + 0.05 * k, Badge("MODEL", "mock replay score")),
                "lr": num(1 + 0.4 * k, mock),
                "p_before": num(0.003, mock),
                "p_after": num(0.003 * (1 + 0.4 * k), mock),
                "city_risk": num(base * m, mock),
                "threat_level": level,
            }
        )
    kev = []
    for a in state.assets:
        for v in state.vulns[a.asset_id]:
            if v.in_kev and v.kev_date_added:
                kev.append({"cve_id": v.cve_id, "asset_id": a.asset_id,
                            "date_added": v.kev_date_added})
    return {"points": points, "kev_markers": sorted(kev, key=lambda k: k["date_added"])}


def uncertainty_payload(state: CityState, res) -> dict[str, Any]:
    mock = Badge("GRAPH", "mock band: +/-12 % around the recorded value")
    c = res.city_risk
    return {
        "computed_at": "2026-10-31T14:00:00Z",
        "city_risk": {"p10": num(c * 0.88, mock), "p50": num(c, mock), "p90": num(c * 1.14, mock)},
        "assets": [],
    }


def model_card_payload() -> dict[str, Any]:
    stub = Badge("SYNTHETIC", "contract stub: no model has passed its gate")
    metric = lambda name, split: {  # noqa: E731
        "metric": name, "value": num(0.0, stub, ""), "split": split, "gate_passed": False}
    return {
        "markdown": (
            "# Model card (contract stub)\n\nNo trained model has passed its gate yet, so no MODEL "
            "badge is shown anywhere. This text is served by the mock API.\n\n"
            "**Not for operational use.**\n"
        ),
        "metrics": {
            "hai_if": metric("PR-AUC", "test4-5"),
            "msu_rf": metric("macro-F1", "held-out files"),
            "cve_xgb": metric("PR-AUC", "2024"),
        },
    }


def health_payload(startup_ms: int) -> dict[str, Any]:
    manifest_path = ROOT / "data" / "feeds" / "manifest.json"
    manifest = json.loads(manifest_path.read_text("utf-8"))
    return {
        "status": "ok",
        "version": "mock-snapshot",
        "profile": "demo",
        "scenario": "baseline",
        "seed": 42,
        "manifest_sha": hashlib.sha256(manifest_path.read_bytes()).hexdigest()[:16],
        "models_loaded": [],
        "startup_ms": startup_ms,
        "feeds": [
            {"name": n, "fetched_at": e["fetched_at"][:10]}
            for n, e in sorted(manifest.get("feeds", {}).items())
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(ROOT / "web" / "mock" / "fixtures"))
    ap.add_argument("--quick", action="store_true", help="skip what-ifs, cascades and the plan")
    args = ap.parse_args()
    out = Path(args.out)
    controls = json.loads((ROOT / "config" / "controls.json").read_text("utf-8"))["actions"]
    t0 = time.time()
    for scenario in SCENARIOS:
        state, res, g, urg = evaluate(scenario)
        summaries = asset_summaries(state, res, g, urg)
        write(out / scenario / "city.json", city_payload(state, res, g, summaries, scenario))
        write(out / scenario / "assets.json", summaries)
        print(f"{scenario}: city_risk {res.city_risk:,.0f}; top {summaries[0]['name']}")
        if scenario != "baseline":
            continue
        startup_ms = int((time.time() - t0) * 1000)
        write(out / "health.json", health_payload(startup_ms))
        gr = graphs(state, summaries)
        write(out / "graph_network.json", gr["network"])
        write(out / "graph_dependency.json", gr["dependency"])
        write(out / "assumptions.json", assumptions_payload(state))
        write(out / "model_card.json", model_card_payload())
        write(out / "timeline.json", timeline_payload(state, res, summaries))
        write(out / "uncertainty.json", uncertainty_payload(state, res))
        if args.quick:
            continue
        whatifs = record_whatifs(state)
        write(out / "whatifs.json", whatifs)
        print(f"  what-ifs recorded: {len(whatifs)}")
        write(out / "plan.json", plan(state, res, whatifs))
        details = asset_details(state, res, g, summaries, whatifs, controls)
        for aid, d in details.items():
            write(out / "assets" / f"{aid}.json", d)
        casc = cascades(state, res)
        for aid, c in casc.items():
            write(out / "cascade" / f"{aid}.json", c)
        print(f"  details {len(details)}, cascades {len(casc)}")
    print(f"done in {time.time() - t0:.0f} s -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
