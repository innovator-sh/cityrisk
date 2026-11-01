"""Fill the demo script's numbers from the real API (phase_8_ship.md P8-5; research.md §18).

Reads ``docs/DEMO_SCRIPT.template.md``, replaces every ``{{name}}`` placeholder and writes
``docs/DEMO_SCRIPT.md``. No number is typed by hand: each one is read in-process from the API
(``create_app`` with its lifespan, rate limit off) and printed with the badge the API gave it.
Asset IDs come from ``narrative.json`` and names from ``/api/assets``. The script also checks the
claims the template makes in words (the path, the hospitals, the decoy, the threat levels) and
stops with an error if the data no longer supports them.

The HAI and MSU replays are played in-process at the API's top speed to find the threat level each
reaches. Only the content of the readings is used, never wall-clock time, so the output is
byte-identical from run to run (same seed, same data).

    .venv/bin/python scripts/fill_demo_script.py           # write docs/DEMO_SCRIPT.md
    .venv/bin/python scripts/fill_demo_script.py --check   # exit 1 if docs/DEMO_SCRIPT.md is stale
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from api.main import create_app
from api.schemas import MAX_REPLAY_SPEED
from ml.replay import MODELS

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "docs" / "DEMO_SCRIPT.template.md"
OUTPUT = ROOT / "docs" / "DEMO_SCRIPT.md"
PROFILE = "demo"  # the profile docker-compose.yml serves
SCENARIO = "baseline"  # the scenario the dashboard opens on
PLACEHOLDER = re.compile(r"\{\{([a-z0-9_]+)\}\}")

# research.md §1 and §6.1: the six PS 03 sectors (cityrisk.models.Sector adds support sectors).
PS_SECTORS = ("power", "water", "telecom", "health", "transport", "iccc_iot")
# Words the dashboard shows (web/src/format.ts SECTOR_LABEL and fmtUrgency, web/src/layout/Nav.tsx).
SECTOR_LABEL = {
    "power": "Power",
    "water": "Water",
    "telecom": "Telecom",
    "health": "Health",
    "transport": "Transport",
    "iccc_iot": "Smart city and IoT",
    "it_support": "IT support",
    "finance": "Finance",
}
URGENCY_LABEL = {"24h": "24 h", "7d": "7 d", "30d": "30 d"}
LEVELS = ("baseline", "elevated", "high")  # engine.timeline.ThreatLevel, lowest first
LEVEL_LABEL = {"baseline": "Normal", "elevated": "Elevated", "high": "High"}

POLL_S = 0.25  # how often the replay loop reads /api/timeline
REPLAY_TIMEOUT_S = 900.0  # give up if a replay never shows what the script waits for
MSU_SCAN_READINGS = 1500  # D-519 measured the first 1,500 readings of each MSU file

Json = dict[str, Any]


# ---- display formats: the dashboard's own rules, so the script matches the screen -------------


def js_fixed(v: float, digits: int) -> str:
    """``Number.prototype.toFixed`` for ``v >= 0``: the exact binary value, ties rounded up."""
    return str(Decimal(v).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP))


def fmt_phe(v: float) -> str:
    """web/src/format.ts ``fmtPhe`` on the magnitude: 17 874 513 -> "17.9 M", 104.4 -> "104"."""
    a = abs(v)
    if a >= 1e9:
        return f"{js_fixed(a / 1e9, 1)} B"
    if a >= 1e6:
        return f"{js_fixed(a / 1e6, 1)} M"
    if a >= 1e4:
        return f"{js_fixed(a / 1e3, 0)} k"
    if a >= 1e3:
        return f"{js_fixed(a / 1e3, 1)} k"
    if a >= 100:
        return js_fixed(a, 0)
    return js_fixed(a, 1)


def fmt_pct(v: float) -> str:
    """web/src/format.ts ``fmtPct`` with one digit, on the magnitude (the script says the sign)."""
    return f"{js_fixed(abs(v), 1)}%"


def fmt_prob(p: float) -> str:
    """web/src/format.ts ``fmtProb``: 0.704 -> "70%", 0.004 -> "<1%"."""
    if p <= 0:
        return "0%"
    if p < 0.01:
        return "<1%"
    return f"{js_fixed(p * 100, 0)}%"


def fmt_hours(h: float) -> str:
    """web/src/format.ts ``fmtHours``."""
    return f"{int(h)} h" if float(h).is_integer() else f"{js_fixed(h, 1)} h"


def fmt_exact(v: float | str) -> str:
    """The raw value for the audit table: thousands separators, at most six decimals."""
    if isinstance(v, str):
        return v
    if float(v).is_integer():
        return f"{int(v):,}"
    return f"{v:,.6f}".rstrip("0").rstrip(".")


def phe(n: Json) -> str:
    return f"{fmt_phe(n['value'])} PHE"


# ---- placeholders ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Figure:
    key: str
    what: str
    shown: str
    value: float | str
    kind: str
    detail: str
    route: str


def _cell(s: str) -> str:
    return s.replace("|", "\\|")


@dataclass
class Fill:
    text: dict[str, str] = field(default_factory=dict)
    figures: list[Figure] = field(default_factory=list)

    def label(self, key: str, text: str) -> None:
        """Words and IDs (asset names, CVE IDs, levels): no badge."""
        if key in self.text:
            raise SystemExit(f"placeholder {key!r} filled twice")
        self.text[key] = text

    def number(self, key: str, what: str, n: Json, shown: str, route: str) -> None:
        """An API ``Number {value, badge}``, formatted as on screen, followed by its badge kind."""
        self.badged(key, what, shown, float(n["value"]), n["badge"], route)

    def badged(
        self, key: str, what: str, shown: str, value: float | str, badge: Json, route: str
    ) -> None:
        self.label(key, f"{shown} [{badge['kind']}]")
        self.figures.append(Figure(key, what, shown, value, badge["kind"], badge["detail"], route))

    def table(self) -> str:
        rows = [
            "| Key | What | Shown as | Exact value | Badge | Badge detail | From |",
            "|---|---|---|---|---|---|---|",
        ]
        for f in self.figures:
            rows.append(
                f"| `{f.key}` | {_cell(f.what)} | {_cell(f.shown)} | {fmt_exact(f.value)} "
                f"| {f.kind} | {_cell(f.detail)} | `{f.route}` |"
            )
        return "\n".join(rows)


def render(template: str, fill: Fill) -> str:
    used = set(PLACEHOLDER.findall(template))
    missing = sorted(used - fill.text.keys())
    unused = sorted(fill.text.keys() - used)
    if missing or unused:
        raise SystemExit(f"template and script disagree: missing {missing}, unused {unused}")
    return PLACEHOLDER.sub(lambda m: fill.text[m.group(1)], template)


# ---- API helpers -----------------------------------------------------------------------------


def get(c: TestClient, path: str, **params: str) -> Any:
    r = c.get(path, params=params or None)
    if r.status_code != 200:
        raise SystemExit(f"GET {path} -> {r.status_code}: {r.text[:300]}")
    return r.json()


def post(c: TestClient, path: str, body: Json) -> Any:
    r = c.post(path, json=body)
    if r.status_code != 200:
        raise SystemExit(f"POST {path} -> {r.status_code}: {r.text[:300]}")
    return r.json()


def check(ok: bool, claim: str) -> None:
    """A sentence in the template that the data must support."""
    if not ok:
        raise SystemExit(f"the template says something the data no longer supports: {claim}")


def first(points: list[Json], pred: Callable[[Json], bool]) -> int | None:
    return next((i for i, p in enumerate(points) if pred(p)), None)


def replay(
    c: TestClient, source: str, done: Callable[[list[Json]], bool]
) -> tuple[Json, list[Json]]:
    """Play one replay at top speed until ``done(points)``; stop it and wait for its cleanup."""
    start = post(c, "/api/replay/start", {"source": source, "speed": MAX_REPLAY_SPEED})
    check(
        start["fallback"] is None, f"the {source} replay plays real data, not the synthetic stream"
    )
    rid, asset = start["replay_id"], start["asset_id"]

    def status() -> tuple[list[Json], bool]:
        tl = get(c, "/api/timeline")
        run = next(r for r in tl["replays"] if r["replay_id"] == rid)
        return [p for p in tl["points"] if p["asset_id"] == asset], bool(run["done"])

    deadline = time.monotonic() + REPLAY_TIMEOUT_S
    points, finished = status()
    while not (done(points) or finished):
        if time.monotonic() > deadline:
            raise SystemExit(f"{source} replay: nothing to report after {REPLAY_TIMEOUT_S:.0f} s")
        time.sleep(POLL_S)
        points, finished = status()
    post(c, "/api/replay/stop", {"replay_id": rid})
    while not status()[1]:
        time.sleep(POLL_S)  # its evidence is cleared before the next replay starts (D-525)
    return start, points


# ---- the beats -------------------------------------------------------------------------------


@dataclass(frozen=True)
class City:
    narrative: Json
    roles: dict[str, str]
    assets: list[Json]
    names: dict[str, str]
    sector: dict[str, str]
    assumptions: dict[str, Json]


def load(c: TestClient) -> City:
    path = ROOT / "data" / "city" / SCENARIO / "narrative.json"
    narrative = json.loads(path.read_text(encoding="utf-8"))
    assets = get(c, "/api/assets")
    return City(
        narrative=narrative,
        roles=narrative["roles"],
        assets=assets,
        names={a["asset_id"]: a["name"] for a in assets},
        sector={a["asset_id"]: a["sector"] for a in assets},
        assumptions={r["key"]: r["value"] for r in get(c, "/api/assumptions")["rows"]},
    )


def beat_city(c: TestClient, city: City, f: Fill) -> None:
    """0:50: the city, its sectors and the headline number."""
    route = "GET /api/assumptions"
    for key, what in (("seed", "seed"), ("mc_trials", "Monte Carlo trials")):
        n = city.assumptions[key]
        f.number(key, what, n, fmt_exact(n["value"]), route)
    n = city.assumptions["horizon_hours"]
    f.number("horizon", "cascade horizon", n, fmt_hours(n["value"]), route)
    get(c, "/api/uncertainty")  # the band: cached by make precompute, computed here otherwise
    resp = c.get("/api/city")
    data = resp.json()
    check(data["profile"] == PROFILE and data["scenario"] == SCENARIO, "demo profile, baseline")
    route = "GET /api/city"
    f.number("city_risk", "city risk", data["city_risk"], phe(data["city_risk"]), route)
    band = data["band"]
    check(band is not None, "the header shows the P10-P90 band")
    f.number("band_p10", "city risk P10", band["p10"], fmt_phe(band["p10"]["value"]), route)
    f.number("band_p90", "city risk P90", band["p90"], fmt_phe(band["p90"]["value"]), route)
    origin = resp.headers["x-data-provenance"]
    synthetic = {"kind": origin.upper(), "detail": f"generated city (X-Data-Provenance: {origin})"}
    f.badged("asset_count", "assets", fmt_exact(data["count"]), data["count"], synthetic, route)
    counts = {s["sector"]: s["count"] for s in data["sectors"]}
    check(set(PS_SECTORS) <= counts.keys(), "all six PS sectors are present")
    support = sorted(counts.keys() - set(PS_SECTORS))
    parts = []
    for s in [*PS_SECTORS, *support]:
        what = f"{SECTOR_LABEL[s]} assets"
        f.figures.append(
            Figure(f"sector.{s}", what, str(counts[s]), counts[s], **_kd(synthetic), route=route)
        )
        parts.append(f"{SECTOR_LABEL[s]} {counts[s]}")
    f.label("sector_counts", f"{', '.join(parts)} [{synthetic['kind']}]")
    f.label("support_sectors", " and ".join(SECTOR_LABEL[s] for s in support))


def _kd(badge: Json) -> dict[str, str]:
    return {"kind": badge["kind"], "detail": badge["detail"]}


def beat_why(c: TestClient, city: City, f: Fill) -> None:
    """1:20: why the vendor VPN is high risk; the path into water and the cascade to hospitals."""
    r, n = city.roles, city.names
    vpn, jump, hmi = r["vpn_gateway"], r["jump_host"], r["water_hmi"]
    plc, pump = r["unitronics_plc"], r["pump_station"]
    route = f"GET /api/assets/{vpn}"
    d = get(c, f"/api/assets/{vpn}")
    check(city.assets[0]["asset_id"] == vpn, "the VPN gateway is first by gateway value")
    for key, value in (("vpn_id", vpn), ("vpn_name", n[vpn]), ("jump_id", jump)):
        f.label(key, value)
    for key, value in (("jump_name", n[jump]), ("hmi_id", hmi), ("hmi_name", n[hmi])):
        f.label(key, value)
    f.label("pump_id", pump)
    f.label("pump_name", n[pump])
    f.number("vpn_p", "VPN chance of compromise", d["P"], fmt_prob(d["P"]["value"]), route)
    share = d["G_share"]
    f.number(
        "vpn_share", "VPN share of risk removed if secured", share, fmt_pct(share["value"]), route
    )
    urgency = get(c, f"/api/explain/{vpn}")["sources"]["urgency"]  # the API's badge for urgency
    shown = URGENCY_LABEL[d["urgency"]]
    f.badged(
        "vpn_urgency",
        "VPN fix-within band",
        shown,
        d["urgency"],
        urgency,
        f"GET /api/explain/{vpn}",
    )
    kev = [v for v in d["vulns"] if v["in_kev"]]
    check(
        sorted(v["cve_id"] for v in kev) == sorted(city.narrative["vpn_kev_cves"]), "VPN KEV CVEs"
    )
    f.label("vpn_kev", ", ".join(f"{v['cve_id']} (KEV since {v['kev_date_added']})" for v in kev))
    check("shared_vendor_creds" in d["asset"]["weaknesses"], "the VPN has a shared vendor login")
    seg = city.narrative["segment_edge"]
    check(seg == [jump, hmi], "the segment link in narrative.json is jump host -> HMI")
    edges = get(c, "/api/graph", kind="network")["elements"]["edges"]
    link = next(e["data"] for e in edges if [e["data"]["source"], e["data"]["target"]] == seg)
    check(link["segmentation"] == "flat", "the jump host -> HMI link is flat")
    hops = [h["asset_id"] for h in get(c, f"/api/paths/{pump}")["paths"][0]["hops"]]
    check(hops == city.narrative["path1"]["network"], "the top path to the pump is the narrative's")
    check(hops[0] == vpn and plc in hops, "the path starts at the VPN and runs through the PLC")
    f.label("path_chain", " → ".join(f"{n[i]} ({i})" for i in hops))
    route = f"GET /api/cascade/{pump}"
    cas = get(c, f"/api/cascade/{pump}")
    health = [[a for a in s["down"] if city.sector[a] == "health"] for s in cas["steps"]]
    peak = max(range(len(health)), key=lambda k: len(health[k]))
    hospitals = sorted(city.narrative["path1"]["dependency"]["hospitals"])
    check(sorted(health[peak]) == hospitals, "the pump's cascade reaches the narrative's hospitals")
    deps = get(c, "/api/graph", kind="dependency")["elements"]["edges"]
    feeds = {
        e["data"]["target"]: e["data"]["dep_type"] for e in deps if e["data"]["source"] == pump
    }
    check(
        all(feeds.get(h) == "water" for h in hospitals), "the pump supplies those hospitals water"
    )
    count = {
        "kind": cas["impact"]["badge"]["kind"],
        "detail": f"health assets down at the peak step of the 24 h cascade ({route})",
    }
    what = "hospitals out of service at the peak"
    f.badged("hospitals_peak", what, str(len(hospitals)), len(hospitals), count, route)
    f.label("hospital_names", ", ".join(f"{n[i]} ({i})" for i in hospitals))
    impact = cas["impact"]
    shown = f"{fmt_phe(impact['value'])} person-hours"
    f.number("pump_impact", "expected loss if the pump attack succeeds", impact, shown, route)


def beat_whatif(c: TestClient, city: City, f: Fill) -> tuple[Json, str]:
    """2:00: patch the CVSS-10 decoy (barely moves), then segment jump host -> HMI (big drop)."""
    catalogue = {a["id"]: a for a in get(c, "/api/actions")}
    decoy = city.roles["decoy_mail_server"]
    cve = city.narrative["decoy"]["cve_ids"][0]
    route = f"GET /api/assets/{decoy}"
    d = get(c, f"/api/assets/{decoy}")
    top = d["cvss_max"]["value"]
    others = [a["cvss_max"]["value"] for a in city.assets if a["cvss_max"]]
    check(top >= max(others), "the decoy has the highest CVSS in the city")
    (patch,) = [a for a in catalogue.values() if a["target"] == "vuln"]
    targets = [t for x in d["controls"] if x["action_id"] == patch["id"] for t in x["targets"]]
    (target,) = [
        t["target"] for t in targets if t["target"].endswith(f":{cve}") and not t["refused"]
    ]
    for key, value in (("decoy_id", decoy), ("decoy_name", city.names[decoy])):
        f.label(key, value)
    f.label("decoy_cve", cve)
    f.label("decoy_target", target)
    f.number("decoy_cvss", "decoy CVSS", d["cvss_max"], js_fixed(top, 1), route)
    share = d["G_share"]
    f.number(
        "decoy_share",
        "decoy share of risk removed if secured",
        share,
        fmt_pct(share["value"]),
        route,
    )
    route = "GET /api/actions"
    for key, action in (("patch_effort", patch), ("segment_effort", catalogue["segment"])):
        effort = action["effort_hours"]
        f.number(key, f"effort of {action['id']}", effort, fmt_hours(effort["value"]), route)
    route = "POST /api/whatif"
    w = post(c, "/api/whatif", {"actions": [{"id": patch["id"], "target": target}]})
    check(not w["refusals"] and w["delta"]["value"] <= 0, "the decoy patch is allowed")
    f.number("decoy_delta", "risk removed by the decoy patch", w["delta"], phe(w["delta"]), route)
    f.number(
        "decoy_pct", "decoy patch, change", w["delta_pct"], fmt_pct(w["delta_pct"]["value"]), route
    )
    f.number("decoy_after", "city risk after the decoy patch", w["after"], phe(w["after"]), route)
    check(catalogue["segment"]["target"] == "edge", "segment acts on a link")
    seg = "->".join(city.narrative["segment_edge"])
    s = post(c, "/api/whatif", {"actions": [{"id": "segment", "target": seg}]})
    check(not s["refusals"] and s["delta"]["value"] < 0, "segmenting the link lowers city risk")
    f.label("segment_target", seg)
    f.number("segment_delta", "risk removed by the segment", s["delta"], phe(s["delta"]), route)
    f.number(
        "segment_pct", "segment, change", s["delta_pct"], fmt_pct(s["delta_pct"]["value"]), route
    )
    f.number("segment_after", "city risk after the segment", s["after"], phe(s["after"]), route)
    f.number(
        "segment_se",
        "paired standard error of the segment delta",
        s["delta_se"],
        phe(s["delta_se"]),
        route,
    )
    return patch, target


def beat_plan(c: TestClient, city: City, f: Fill, patch: Json, decoy_target: str) -> None:
    """2:40: CVSS-first vs CityRisk at the configured budget."""
    budget = city.assumptions["planner.budget_hours"]
    p = post(c, "/api/plan", {"budget_hours": budget["value"]})
    check(p["budget_hours"]["value"] == budget["value"], "the plan used the configured budget")
    route = "POST /api/plan"
    f.number(
        "budget", "planner budget", p["budget_hours"], fmt_hours(p["budget_hours"]["value"]), route
    )
    f.number("plan_before", "city risk before any work", p["before"], phe(p["before"]), route)
    ours, base = p["ours_curve"][-1], p["baseline_curve"][-1]
    for key, what, point in (
        ("ours", "the CityRisk plan", ours),
        ("base", "patching by CVSS", base),
    ):
        risk, hours = point["city_risk"], point["hours"]
        f.number(f"{key}_left", f"risk left after {what}", risk, phe(risk), route)
        f.number(f"{key}_hours", f"hours {what} uses", hours, fmt_hours(hours["value"]), route)
    first_step = p["baseline"][0]["action"]
    check(
        first_step == {"id": patch["id"], "target": decoy_target},
        "CVSS-first starts with the decoy",
    )
    check(
        base["hours"]["value"] + patch["effort_hours"]["value"] <= budget["value"],
        "CVSS-first stops because no patchable CVE is left, not because the budget ran out",
    )


def beat_threat(c: TestClient, city: City, f: Fill) -> None:
    """3:00: the replays feed the control chain (D-519); the threat level each one reaches."""
    sources = get(c, "/api/replay/sources")
    targets = sources["targets"]
    check(targets == city.narrative["replay_targets"], "replay targets match narrative.json")
    check(targets["hai"] == city.roles["water_hmi"], "HAI feeds the water HMI")
    check(targets["msu"] == city.roles["power_scada"], "MSU feeds the power SCADA server")
    metrics = {m["model"]: m for m in get(c, "/api/model-card")["metrics"]}
    for key in ("hai", "msu"):
        f.label(f"{key}_target", targets[key])
        f.label(f"{key}_target_name", city.names[targets[key]])
        m = metrics[MODELS[key]]
        check(m["gate_passed"], f"{m['model']} passed its quality gate")
        f.label(f"{key}_model", m["model"])
        shown = f"{m['metric']} {js_fixed(m['value']['value'], 2)} on {m['split']}"
        what = f"{m['model']} held-out {m['metric']}"
        f.number(f"{key}_metric", what, m["value"], shown, "GET /api/model-card")

    def hai_done(pts: list[Json]) -> bool:
        k = first(pts, lambda p: p["attack"])
        return k is not None and first(pts[k:], lambda p: not p["attack"]) is not None

    start, pts = replay(c, "hai", hai_done)
    check(hai_done(pts), "the HAI file reaches the end of its first labelled attack")
    k = first(pts, lambda p: p["attack"]) or 0
    end = k + (first(pts[k:], lambda p: not p["attack"]) or 0)
    peak = max((p["threat_level"] for p in pts[k:end]), key=LEVELS.index)
    check(peak == "elevated", "HAI alone reaches Elevated during its first attack, not High")
    f.label("hai_file", start["file"])
    f.label("hai_peak", LEVEL_LABEL[peak])
    reading = f"position in the {start['file']} replay of the first reading labelled attack"
    score = pts[k]["score"]["badge"]
    badge = {"kind": score["kind"], "detail": f"{reading}; score badge: {score['detail']}"}
    f.badged(
        "hai_first_attack",
        "first labelled HAI attack, reading",
        str(k + 1),
        k + 1,
        badge,
        "GET /api/timeline",
    )
    alarms = sum(p["threat_level"] != "baseline" for p in pts[:k])
    level = pts[0]["city_risk"]["badge"]
    badge = {
        "kind": level["kind"],
        "detail": "readings before the first labelled attack whose threat level is not baseline "
        "(city risk / baseline against threat_level_ratios)",
    }
    f.badged(
        "hai_pre_alarms",
        "readings before the attack at Elevated",
        str(alarms),
        alarms,
        badge,
        "GET /api/timeline",
    )

    def msu_done(pts: list[Json]) -> bool:
        hit = first(pts, lambda p: p["attack"] and p["threat_level"] == "high")
        return hit is not None or len(pts) >= MSU_SCAN_READINGS

    start, pts = replay(c, "msu", msu_done)
    hi = first(pts, lambda p: p["attack"] and p["threat_level"] == "high")
    check(hi is not None and hi < MSU_SCAN_READINGS, "MSU reaches High during a labelled attack")
    hi = hi or 0
    ka = first(pts, lambda p: p["attack"]) or 0
    f.label("msu_file", start["file"])
    reading = f"position in the {start['file']} replay of the first reading labelled attack"
    score = pts[ka]["score"]["badge"]
    badge = {"kind": score["kind"], "detail": f"{reading}; score badge: {score['detail']}"}
    f.badged(
        "msu_first_attack",
        "first labelled MSU attack, reading",
        str(ka + 1),
        ka + 1,
        badge,
        "GET /api/timeline",
    )
    level = pts[hi]["city_risk"]["badge"]
    badge = {
        "kind": level["kind"],
        "detail": f"position in the {start['file']} replay of the first attack-labelled reading "
        "at threat level high (city risk / baseline against threat_level_ratios)",
    }
    f.badged(
        "msu_first_high", "first reading at High", str(hi + 1), hi + 1, badge, "GET /api/timeline"
    )


def beat_india(c: TestClient, city: City, f: Fill) -> None:
    """3:30: the incident clock and the references the Compliance tab lists for the SCADA server."""
    scada = city.roles["power_scada"]
    f.label("scada_id", scada)
    f.label("scada_name", city.names[scada])
    route = f"GET /api/report/incident-draft/{scada}"
    clock = get(c, f"/api/report/incident-draft/{scada}")["clock"]["reporting_window_hours"]
    f.number("report_hours", "CERT-In reporting window", clock, fmt_hours(clock["value"]), route)
    refs: list[str] = []
    for group in get(c, f"/api/compliance/{scada}")["groups"]:
        refs += [r["ref"] for r in group["refs"] if r["ref"] not in refs]
    f.label("scada_refs", "; ".join(refs))


def build() -> str:
    f = Fill()
    with TestClient(create_app(PROFILE, SCENARIO, rate_limit="off")) as c:
        city = load(c)
        beat_city(c, city, f)
        beat_why(c, city, f)
        patch, decoy_target = beat_whatif(c, city, f)
        beat_plan(c, city, f, patch, decoy_target)
        beat_threat(c, city, f)
        beat_india(c, city, f)
    f.label("numbers_table", f.table())
    return render(TEMPLATE.read_text(encoding="utf-8"), f)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fill docs/DEMO_SCRIPT.md from the API.")
    ap.add_argument("--check", action="store_true", help="exit 1 if the output file is stale")
    args = ap.parse_args(argv)
    text = build()
    name = OUTPUT.relative_to(ROOT)
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != text:
            print(f"{name} is stale: run scripts/fill_demo_script.py")
            return 1
        print(f"{name} is up to date")
        return 0
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
