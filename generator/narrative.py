"""Seeded narratives and test anchors (P1-B4; research.md §6.6, §16.2, §18).

Path 1: vendor VPN (shared creds, KEV CVE) -> jump host (flat) -> water SCADA HMI -> Unitronics PLC
        (CVE-2023-6448, default creds) -> pump station -> 3 single-fed hospitals.
Path 2: same VPN -> power SCADA -> >= 6 substations -> telecom exchanges + traffic signals.

Anchors the later tests rely on (written to ``narrative.json``):
- a dual-fed hospital with 24 h diesel that no single compromised feeder can take down;
- a single-fed hospital with 8 h diesel whose feeder restores in 6 h, isolated from that feeder
  through every other dependency;
- the unpatchable PLC, the segment edge (jump host -> HMI), and the HAI/MSU replay targets.
Anchor checks use ``graphs.boolean_closure`` (permanent, instantaneous outages), which is stricter
than the real cascade.
"""

from __future__ import annotations

from collections import deque
from itertools import combinations
from typing import Any

from cityrisk.rng import stream
from generator.graphs import boolean_closure, groups_of, make_edge, sort_deps
from generator.weaknesses import add_weaknesses

Asset = dict[str, Any]


class NarrativeError(RuntimeError):
    """The generated city cannot carry a required narrative or anchor."""


def _of(assets: list[Asset], sector: str, atype: str) -> list[Asset]:
    return sorted(
        (a for a in assets if a["sector"] == sector and a["asset_type"] == atype),
        key=lambda a: a["asset_id"],
    )


def _pick(assets: list[Asset], sector: str, atype: str, index: int = 0) -> Asset:
    found = _of(assets, sector, atype)
    if not found:
        raise NarrativeError(f"no {atype} in {sector}")
    return found[min(index, len(found) - 1)]


def _replace_group(
    deps: list[dict[str, Any]],
    consumer: str,
    group: str,
    providers: list[str],
    dep_type: str,
    tolerance: float,
) -> list[dict[str, Any]]:
    kept = [d for d in deps if not (d["dst"] == consumer and d["redundancy_group"] == group)]
    kept += [
        {
            "src": p,
            "dst": consumer,
            "dep_type": dep_type,
            "redundancy_group": group,
            "tolerance_hours": float(tolerance),
        }
        for p in providers
    ]
    return sort_deps(kept)


def apply_narrative(
    assets: list[Asset],
    edges: list[dict[str, Any]],
    deps: list[dict[str, Any]],
    design: dict[str, Any],
    seed: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any], dict[str, tuple[str, int]]]:
    """Wire both paths and the anchors. Returns (edges, deps, narrative, forced_families)."""
    cfg = design["narrative"]
    rng = stream(seed, "generator.narrative")
    by_id = {a["asset_id"]: a for a in assets}
    edge_map = {(e["src"], e["dst"]): e for e in edges}

    vpn = _pick(assets, "power", "vpn_gateway")
    jump = _pick(assets, "power", "jump_host")
    scada_p = _pick(assets, "power", "scada_server")
    hmi_w = _pick(assets, "water", "hmi")
    plc = _pick(assets, "water", "plc")
    pump = _pick(assets, "water", "pump_station", 1)  # "Water Pump Stn-2"
    sub07 = _pick(assets, "power", "substation", 6)  # "Substation-07"
    mail = _pick(assets, "it_support", "mail_server")

    for role, asset in (("vpn_gateway", vpn), ("jump_host", jump), ("hmi", hmi_w), ("plc", plc)):
        add_weaknesses(asset, cfg["weaknesses"][role])
    plc["patchable"] = False

    def flat(src: Asset, dst: Asset) -> None:
        key = (src["asset_id"], dst["asset_id"])
        e = edge_map.get(key) or make_edge(src, dst, design, rng)
        e.update({"segmentation": "flat", "mfa": False, "monitored": False})
        edge_map[key] = e

    # Path 1 network.
    for s, d in ((vpn, jump), (jump, hmi_w), (hmi_w, plc), (plc, pump)):
        flat(s, d)
    # Path 1 dependencies: the PLC controls the pump; the pump alone waters 3 hospitals.
    deps = _replace_group(
        deps, pump["asset_id"], f"{pump['asset_id']}:control-plc", [plc["asset_id"]], "control", 0
    )
    hospitals = _of(assets, "health", "hospital")
    current = groups_of(deps)
    # "Single-fed" hospitals (research.md §6.6): prefer single power feeds; their water is then
    # rewired to come from the narrative pump alone (D-113).
    path1_h = sorted(
        hospitals,
        key=lambda h: (
            len(current[h["asset_id"]].get(f"{h['asset_id']}:power", [])) != 1,
            h["asset_id"],
        ),
    )[: cfg["path1_hospitals"]]
    if len(path1_h) < cfg["path1_hospitals"]:
        raise NarrativeError("not enough hospitals for path 1")
    for h in path1_h:
        deps = _replace_group(
            deps,
            h["asset_id"],
            f"{h['asset_id']}:water",
            [pump["asset_id"]],
            "water",
            design["dependencies"]["water"]["hospital"]["narrative_tolerance"],
        )

    # Path 2: VPN -> power SCADA -> the substations it controls (>= min), flat.
    flat(vpn, scada_p)
    subs = _of(assets, "power", "substation")
    controlled = sorted(
        {
            d["dst"]
            for d in deps
            if d["redundancy_group"].endswith(":control-scada") and d["src"] == scada_p["asset_id"]
        }
    )
    for s in subs:
        if len(controlled) >= cfg["path2_min_substations"]:
            break
        if s["asset_id"] not in controlled:
            deps = _replace_group(
                deps,
                s["asset_id"],
                f"{s['asset_id']}:control-scada",
                [scada_p["asset_id"]],
                "control",
                0,
            )
            controlled.append(s["asset_id"])
    controlled.sort()
    for sid in controlled:
        flat(scada_p, by_id[sid])
    # Compromising the SCADA must cascade to telecom exchanges and traffic signals. "Fed by a
    # controlled substation" is not enough for a dual-fed group, so the cascade itself is checked
    # with boolean_closure; a consumer that escapes it gets an all-controlled power group (D-115).
    scada_id = scada_p["asset_id"]
    path2_consumers: dict[str, list[str]] = {}
    for atype, need in cfg["path2_consumers"].items():
        consumers = sorted(
            (a for a in assets if a["asset_type"] == atype), key=lambda a: a["asset_id"]
        )
        down = boolean_closure(deps, {scada_id})
        for c in consumers:
            if sum(x["asset_id"] in down for x in consumers) >= need:
                break
            if c["asset_id"] in down:
                continue
            group = f"{c['asset_id']}:power"
            feeders = groups_of(deps)[c["asset_id"]].get(group, [])
            if not feeders or len(controlled) < len(feeders):
                continue
            tol = next(d["tolerance_hours"] for d in deps if d["redundancy_group"] == group)
            deps = _replace_group(
                deps, c["asset_id"], group, controlled[: len(feeders)], "power", tol
            )
            down = boolean_closure(deps, {scada_id})
        hit_ids = sorted(x["asset_id"] for x in consumers if x["asset_id"] in down)
        if len(hit_ids) < need:
            raise NarrativeError(f"path 2: SCADA compromise reaches only {len(hit_ids)} {atype}")
        path2_consumers[atype] = hit_ids

    # Anchor: dual-fed hospital that survives either feeder being compromised.
    anchors = cfg["anchors"]
    reserved = {h["asset_id"] for h in path1_h}
    pumps = _of(assets, "water", "pump_station")
    dual_anchor = None
    for h in hospitals:
        hid = h["asset_id"]
        feeders = groups_of(deps)[hid].get(f"{hid}:power", [])
        if hid in reserved or len(feeders) != 2:
            continue
        options = [None] + [list(p) for p in combinations([p["asset_id"] for p in pumps], 2)]
        for water_pair in options:
            trial = (
                deps
                if water_pair is None
                else _replace_group(
                    deps,
                    hid,
                    f"{hid}:water",
                    water_pair,
                    "water",
                    design["dependencies"]["water"]["hospital"]["tolerance"],
                )
            )
            if all(hid not in boolean_closure(trial, {f}) for f in feeders):
                deps, dual_anchor = trial, hid
                break
        if dual_anchor:
            break
    if dual_anchor is None:
        raise NarrativeError("no dual-fed hospital survives a single feeder outage")
    deps = _set_tolerance(deps, f"{dual_anchor}:power", anchors["dual_fed_tolerance"])
    reserved.add(dual_anchor)

    # Anchor: single-fed hospital with 8 h diesel whose feeder restores in 6 h, and which depends
    # on that feeder through nothing but its power group.
    diesel = provider = None
    for h in hospitals:
        hid = h["asset_id"]
        feeders = groups_of(deps)[hid].get(f"{hid}:power", [])
        if hid in reserved or len(feeders) != 1:
            continue
        ignore = {(hid, f"{hid}:power")}
        options = [None] + [[p["asset_id"]] for p in pumps]
        for water in options:
            trial = (
                deps
                if water is None
                else _replace_group(
                    deps,
                    hid,
                    f"{hid}:water",
                    water,
                    "water",
                    design["dependencies"]["water"]["hospital"]["tolerance"],
                )
            )
            if hid not in boolean_closure(trial, {feeders[0]}, ignore):
                deps, diesel, provider = trial, hid, feeders[0]
                break
        if diesel:
            break
    if diesel is None or provider is None:
        raise NarrativeError("no single-fed hospital can be isolated for the diesel anchor")
    deps = _set_tolerance(deps, f"{diesel}:power", anchors["diesel_hospital_tolerance"])
    by_id[provider]["restore_time_hours"] = anchors["diesel_provider_restore"]

    forced = {
        vpn["asset_id"]: (cfg["vpn_family"], 99),
        plc["asset_id"]: (cfg["plc_family"], 1),
        pump["asset_id"]: (cfg["pump_family"], 1),
        sub07["asset_id"]: (cfg["substation_family"], 1),
    }
    narrative = {
        "path1": {
            "network": [
                vpn["asset_id"],
                jump["asset_id"],
                hmi_w["asset_id"],
                plc["asset_id"],
                pump["asset_id"],
            ],
            "dependency": {
                "plc": plc["asset_id"],
                "pump_station": pump["asset_id"],
                "hospitals": [h["asset_id"] for h in path1_h],
            },
        },
        "path2": {
            "network": [vpn["asset_id"], scada_p["asset_id"]],
            "substations": controlled,
            "consumers": path2_consumers,
        },
        "roles": {
            "vpn_gateway": vpn["asset_id"],
            "jump_host": jump["asset_id"],
            "power_scada": scada_p["asset_id"],
            "water_hmi": hmi_w["asset_id"],
            "unitronics_plc": plc["asset_id"],
            "pump_station": pump["asset_id"],
            "decoy_mail_server": mail["asset_id"],
        },
        "segment_edge": [jump["asset_id"], hmi_w["asset_id"]],
        "unpatchable_plc": plc["asset_id"],
        "replay_targets": {"hai": hmi_w["asset_id"], "msu": scada_p["asset_id"]},
        "test_anchors": {
            "dual_fed_hospital": dual_anchor,
            "diesel_hospital": diesel,
            "diesel_provider": provider,
        },
    }
    return [edge_map[k] for k in sorted(edge_map)], deps, narrative, forced


def _set_tolerance(
    deps: list[dict[str, Any]], group: str, tolerance: float
) -> list[dict[str, Any]]:
    for d in deps:
        if d["redundancy_group"] == group:
            d["tolerance_hours"] = float(tolerance)
    return deps


def reachable(edges: list[dict[str, Any]], start: str) -> set[str]:
    nxt: dict[str, list[str]] = {}
    for e in edges:
        nxt.setdefault(e["src"], []).append(e["dst"])
    seen, queue = {start}, deque([start])
    while queue:
        for n in nxt.get(queue.popleft(), []):
            if n not in seen:
                seen.add(n)
                queue.append(n)
    return seen


def assert_narrative(
    assets: list[Asset],
    edges: list[dict[str, Any]],
    deps: list[dict[str, Any]],
    narrative: dict[str, Any],
    min_subs: int,
) -> None:
    """Raise NarrativeError unless both paths and the decoy isolation hold."""
    pairs = {(e["src"], e["dst"]) for e in edges}
    net1 = narrative["path1"]["network"]
    for s, d in zip(net1, net1[1:], strict=False):
        if (s, d) not in pairs:
            raise NarrativeError(f"path 1 edge missing: {s} -> {d}")
    g = groups_of(deps)
    dep1 = narrative["path1"]["dependency"]
    if dep1["plc"] not in sum(g[dep1["pump_station"]].values(), []):
        raise NarrativeError("path 1: pump not controlled by the PLC")
    for h in dep1["hospitals"]:
        if g[h].get(f"{h}:water") != [dep1["pump_station"]]:
            raise NarrativeError(f"path 1: hospital {h} is not single-fed by the pump")
    vpn, scada = narrative["path2"]["network"]
    subs = narrative["path2"]["substations"]
    if (vpn, scada) not in pairs or len(subs) < min_subs:
        raise NarrativeError("path 2: VPN -> SCADA edge or substations missing")
    for s in subs:
        if (scada, s) not in pairs or scada not in g[s].get(f"{s}:control-scada", []):
            raise NarrativeError(f"path 2: substation {s} not reached/controlled by SCADA")
    down = boolean_closure(deps, {scada})
    for atype, ids in narrative["path2"]["consumers"].items():
        if not ids or any(i not in down for i in ids):
            raise NarrativeError(f"path 2: SCADA compromise does not reach every {atype} listed")
    zones = {a["asset_id"]: a["zone"] for a in assets}
    mail = narrative["roles"]["decoy_mail_server"]
    if any(zones[n].startswith("ot_") for n in reachable(edges, mail)):
        raise NarrativeError("decoy mail server has a path into OT")
