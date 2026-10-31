"""Network edges and service dependencies (P1-B3; research.md §6.2, §6.3).

Network edges are attacker movement ``src -> dst``. ``crosses_zone`` is true when the zones differ;
such edges default to ``firewalled`` and same-zone edges are ``flat`` or ``vlan``. Nothing enters
the internet-facing mail server's side of the graph from OT, and the mail server has no outgoing
edges (the decoy has no path into ``ot_*``). Narrative edges are made flat later (narrative.py).

Dependencies are provider -> consumer rows; a redundancy group is lost only when all its providers
are down. Group ids are ``<consumer>:<kind>``.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

import numpy as np

from cityrisk.rng import stream

Asset = dict[str, Any]


def _by_type(assets: list[Asset], scope_sector: str | None = None) -> dict[str, list[Asset]]:
    out: dict[str, list[Asset]] = defaultdict(list)
    for a in sorted(assets, key=lambda x: x["asset_id"]):
        if scope_sector is None or a["sector"] == scope_sector:
            out[a["asset_type"]].append(a)
    return out


def make_edge(
    src: Asset, dst: Asset, design: dict[str, Any], rng: np.random.Generator
) -> dict[str, Any]:
    cfg = design["edges"]
    crosses = src["zone"] != dst["zone"]
    if crosses:
        segmentation = "firewalled"
    else:
        segmentation = "flat" if rng.random() < cfg["p_flat_same_zone"] else "vlan"
    mfa = bool(crosses and rng.random() < cfg["p_mfa_crossing"])
    monitored = bool(rng.random() < cfg["p_monitored"])
    return {
        "src": src["asset_id"],
        "dst": dst["asset_id"],
        "segmentation": segmentation,
        "mfa": mfa,
        "monitored": monitored,
        "crosses_zone": crosses,
        "protocol": design["asset_types"][dst["asset_type"]]["protocol"],
    }


def build_network(assets: list[Asset], design: dict[str, Any], seed: int) -> list[dict[str, Any]]:
    rng = stream(seed, "generator.network")
    edges: dict[tuple[str, str], dict[str, Any]] = {}
    sectors = sorted({a["sector"] for a in assets})

    def add(src: Asset, dst: Asset) -> None:
        key = (src["asset_id"], dst["asset_id"])
        if src["asset_id"] != dst["asset_id"] and key not in edges:
            edges[key] = make_edge(src, dst, design, rng)

    for rule in design["edges"]["rules"]:
        groups = (
            [_by_type(assets, s) for s in sectors]
            if rule["scope"] == "sector"
            else [_by_type(assets)]
        )
        for g in groups:
            srcs, dsts = g.get(rule["src"], []), g.get(rule["dst"], [])
            if not srcs or not dsts:
                continue
            if rule["mode"] == "all":
                # Each dst connects from at most max_fan_in srcs (a round-robin window), so edge
                # counts stay linear in city size (state profile; defects.md D-109). Small groups
                # (every demo group) still get every pair.
                k = min(len(srcs), int(design["edges"]["max_fan_in"]))
                window = {
                    (srcs[(i + j) % len(srcs)]["asset_id"], d["asset_id"])
                    for i, d in enumerate(dsts)
                    for j in range(k)
                }
                # Draw edge attributes in (src, dst) order, independent of how the window was built.
                pairs = [
                    (s, d) for s in srcs for d in dsts if (s["asset_id"], d["asset_id"]) in window
                ]
            else:  # one: each dst gets one src, round-robin
                pairs = [(srcs[i % len(srcs)], d) for i, d in enumerate(dsts)]
            for s, d in pairs:
                add(s, d)
                if rule.get("both"):
                    add(d, s)
    return [edges[k] for k in sorted(edges)]


def _dep(src: str, dst: str, dep_type: str, group: str, tolerance: float) -> dict[str, Any]:
    return {
        "src": src,
        "dst": dst,
        "dep_type": dep_type,
        "redundancy_group": group,
        "tolerance_hours": float(tolerance),
    }


def _exact_share(
    rng: np.random.Generator, assets: list[Asset], share: dict[str, float], enabled: bool
) -> set[str]:
    """Pick exactly round(share x n) assets of each type (without replacement), not a coin flip
    per asset, so the dual/single mix is what the design says (D-113)."""
    chosen: set[str] = set()
    if not enabled:
        return chosen
    for atype in sorted(share):
        pool = [a["asset_id"] for a in assets if a["asset_type"] == atype]
        n = min(len(pool), round(share[atype] * len(pool)))
        if n:
            chosen |= {pool[int(i)] for i in rng.choice(len(pool), size=n, replace=False)}
    return chosen


def _tol(rng: np.random.Generator, spec: Any) -> int:
    if isinstance(spec, list):
        return int(rng.integers(spec[0], spec[1] + 1))
    return int(spec)


def build_dependencies(
    assets: list[Asset], design: dict[str, Any], seed: int
) -> list[dict[str, Any]]:
    rng = stream(seed, "generator.dependencies")
    cfg = design["dependencies"]
    t = _by_type(assets)
    deps: list[dict[str, Any]] = []
    substations = [a for a in t.get("substation", []) if a["sector"] == "power"]

    # Power: substations feed every consumer type listed (power-sector control assets excluded).
    pw = cfg["power"]
    consumers = [
        a
        for a in sorted(assets, key=lambda x: x["asset_id"])
        if pw["tolerance"].get(a["asset_type"]) is not None
        and a["sector"] not in pw["consumers_exclude_sectors"]
    ]
    dual_ids = _exact_share(rng, consumers, pw["dual_fed_share"], enabled=len(substations) > 1)
    for a in consumers if substations else []:
        spec = pw["tolerance"][a["asset_type"]]
        dual = a["asset_id"] in dual_ids
        idx = rng.choice(len(substations), size=2 if dual else 1, replace=False)
        if isinstance(spec, dict):
            tol = spec["dual"] if dual else _tol(rng, spec["single"])
        else:
            tol = _tol(rng, spec)
        for i in sorted(int(j) for j in idx):
            deps.append(
                _dep(
                    substations[i]["asset_id"],
                    a["asset_id"],
                    "power",
                    f"{a['asset_id']}:power",
                    tol,
                )
            )

    # Water: treatment plants feed pump stations; pump stations feed hospitals.
    wt = cfg["water"]
    plants, pumps = t.get("treatment_plant", []), t.get("pump_station", [])
    for i, pump in enumerate(pumps):
        if plants:
            src = plants[i % len(plants)]["asset_id"]
            deps.append(
                _dep(
                    src,
                    pump["asset_id"],
                    "water",
                    f"{pump['asset_id']}:water",
                    wt["treatment_to_pump_tolerance"],
                )
            )
    water_dual = _exact_share(
        rng,
        t.get("hospital", []),
        {"hospital": wt["hospital"]["dual_share"]},
        enabled=len(pumps) > 1,
    )
    for h in t.get("hospital", []) if pumps else []:
        dual = h["asset_id"] in water_dual
        idx = rng.choice(len(pumps), size=2 if dual else 1, replace=False)
        for i in sorted(int(j) for j in idx):
            deps.append(
                _dep(
                    pumps[i]["asset_id"],
                    h["asset_id"],
                    "water",
                    f"{h['asset_id']}:water",
                    wt["hospital"]["tolerance"],
                )
            )

    # Telecom: exchanges feed towers (round-robin) and the listed consumers.
    tc = cfg["telecom"]
    exchanges = t.get("core_exchange", [])
    if exchanges:
        for i, tower in enumerate(t.get("tower_cluster", [])):
            src = exchanges[i % len(exchanges)]["asset_id"]
            deps.append(
                _dep(
                    src,
                    tower["asset_id"],
                    "telecom",
                    f"{tower['asset_id']}:telecom",
                    tc["tower_tolerance"],
                )
            )
        for ctype, tol in tc["consumers"].items():
            for c in t.get(ctype, []):
                src = exchanges[int(rng.integers(len(exchanges)))]["asset_id"]
                deps.append(_dep(src, c["asset_id"], "telecom", f"{c['asset_id']}:telecom", tol))

    # Control (attacker-induced loss of control, tolerance 0).
    ct = cfg["control"]
    for sector in sorted({a["sector"] for a in assets}):
        g = _by_type(assets, sector)
        scadas, subs = g.get("scada_server", []), g.get("substation", [])
        if scadas and subs:
            n = max(1, math.ceil(ct["scada_controls_share"] * len(subs)))
            chosen = sorted(int(j) for j in rng.choice(len(subs), size=n, replace=False))
            for i in chosen:
                sub = subs[i]["asset_id"]
                deps.append(_dep(scadas[0]["asset_id"], sub, "control", f"{sub}:control-scada", 0))
        for rule in ct["rules"]:
            srcs, dsts = g.get(rule["src"], []), g.get(rule["dst"], [])
            if not srcs:
                continue
            for i, d in enumerate(dsts):
                group = f"{d['asset_id']}:control-{rule['src']}"
                if rule.get("redundant"):
                    n_prov = min(len(srcs), int(ct["max_redundant_providers"]))
                    providers = [srcs[(i + j) % len(srcs)] for j in range(n_prov)]
                else:
                    providers = [srcs[i % len(srcs)]]
                for s in providers:
                    deps.append(_dep(s["asset_id"], d["asset_id"], "control", group, 0))
    return sort_deps(deps)


def sort_deps(deps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(deps, key=lambda d: (d["dst"], d["redundancy_group"], d["src"]))


def groups_of(deps: list[dict[str, Any]]) -> dict[str, dict[str, list[str]]]:
    """consumer -> group -> providers."""
    out: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for d in deps:
        out[d["dst"]][d["redundancy_group"]].append(d["src"])
    return out


def boolean_closure(
    deps: list[dict[str, Any]], down: set[str], ignore: set[tuple[str, str]] | None = None
) -> set[str]:
    """Assets that go down when ``down`` are down permanently, ignoring tolerances (conservative).

    ``ignore`` holds (consumer, group) pairs to skip. If an asset is not in the closure, no
    cascade with real tolerances and restore times can take it down either.
    """
    groups = groups_of(deps)
    result = set(down)
    changed = True
    while changed:
        changed = False
        for consumer, gs in groups.items():
            if consumer in result:
                continue
            for group, providers in gs.items():
                if ignore and (consumer, group) in ignore:
                    continue
                if all(p in result for p in providers):
                    result.add(consumer)
                    changed = True
                    break
    return result
