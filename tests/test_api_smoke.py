"""P4-6: API smoke suite (``make smoke``; phase_4_api.md, research.md §13).

One app per module, started with ``with TestClient(create_app(...))`` so the lifespan precompute
runs (D-026), with the rate limit off (D-027). Requests run under the conftest network guard.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from api import schemas
from api.main import create_app
from api.openapi_export import OUT, render
from api.overrides import LOCKED
from cityrisk.config import load_actions, load_assumptions, load_controls
from engine.provenance import MANIFEST
from engine.state import CityState
from engine.whatif import ActionInstance, run_whatif

pytestmark = pytest.mark.smoke

ROOT = Path(__file__).resolve().parents[1]
# Present only once P3-INT swaps in a verified ML drop.
METRICS = ROOT / "models/metrics.json"
BADGE_KINDS = {"FEED", "MODEL", "GRAPH", "ASSUMPTION", "SYNTHETIC"}
ALLOWED_BARE = {
    "asset_id",
    "lat",
    "lon",
    "rank",
    "count",
    "seed",
    "version",
    "schema_version",
    "trials",
    "stripped",  # /explain grounding: sentences the validator removed (D-701)
}

GET_ROUTES: list[tuple[str, type[BaseModel] | None]] = [
    ("/api/health", schemas.HealthOut),
    ("/api/city", schemas.CityOut),
    ("/api/city?scenario=iot_botnet", schemas.CityOut),
    ("/api/assets", None),
    ("/api/assets?sector=water&sort=p&limit=5", None),
    ("/api/assets?sort=impact", None),
    ("/api/assets/PWR-001", schemas.AssetDetailOut),
    ("/api/assets/WTR-004", schemas.AssetDetailOut),
    ("/api/assets/HLT-002", schemas.AssetDetailOut),
    ("/api/graph?kind=dependency", schemas.GraphOut),
    ("/api/graph?kind=network", schemas.GraphOut),
    ("/api/paths/WTR-009?k=3", schemas.PathsOut),
    ("/api/paths/PWR-003?k=5", schemas.PathsOut),
    ("/api/cascade/PWR-003", schemas.CascadeOut),
    ("/api/scenario/vendor_compromise", schemas.CityOut),
    ("/api/scenario/iot_botnet", schemas.CityOut),
    ("/api/scenario/insider_sldc", schemas.CityOut),
    ("/api/assumptions", schemas.AssumptionsOut),
    ("/api/model-card", schemas.ModelCardOut),
    ("/api/uncertainty", schemas.UncertaintyOut),
    ("/api/timeline", schemas.TimelineOut),
    ("/api/replay/sources", schemas.ReplaySourcesOut),
    ("/api/explain/WTR-004", schemas.ExplainOut),
    ("/api/explain/ITS-001", schemas.ExplainOut),
    ("/api/compliance/PWR-003", schemas.ComplianceOut),
    ("/api/compliance/WTR-004", schemas.ComplianceOut),
    ("/api/report/incident-draft/PWR-003", schemas.IncidentDraftOut),
    ("/api/report/incident-draft/WTR-004", schemas.IncidentDraftOut),
]
# P5 acceptance: startup including the planner precompute < 40 s (D-304: 8 s on an M3,
# 25-28 s on a loaded Windows laptop).
STARTUP_BUDGET_MS = 40_000
SEGMENT = {"id": "segment", "target": "PWR-002->WTR-002"}
PLC_PATCH = {"id": "patch_cve", "target": "WTR-004:CVE-2023-6448"}


@pytest.fixture(scope="module")
def cache_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("cityrisk_cache")


@pytest.fixture(scope="module")
def client(cache_dir: Path) -> Iterator[TestClient]:
    with pytest.MonkeyPatch.context() as mp:  # P5 caches go to a temp dir, never into the repo
        mp.setenv("CITYRISK_CACHE_DIR", str(cache_dir))
        with TestClient(create_app(rate_limit="off")) as c:
            yield c


@pytest.fixture
def fresh(client: TestClient) -> Iterator[TestClient]:
    """A second browser on the same running app: no cookies, so a new session."""
    yield TestClient(client.app)


# ---- the badge rule ----------------------------------------------------------------------------


def _bare_ok(key: str | None) -> bool:
    return key is not None and (key in ALLOWED_BARE or key.endswith(("_at", "_ms")))


def bare_numbers(obj: Any, path: str = "$", key: str | None = None) -> list[str]:
    """Paths of numeric leaves that are neither a badged Number nor on the allow-list (D-028)."""
    if isinstance(obj, dict):
        if set(obj) == {"value", "badge"}:
            b = obj["badge"]
            ok = (
                isinstance(obj["value"], int | float)
                and not isinstance(obj["value"], bool)
                and isinstance(b, dict)
                and b.get("kind") in BADGE_KINDS
                and isinstance(b.get("detail"), str)
                and b["detail"].strip()
            )
            return [] if ok else [path + " (malformed Number)"]
        out: list[str] = []
        for k, v in obj.items():
            out += bare_numbers(v, f"{path}.{k}", k)
        return out
    if isinstance(obj, list):
        return [p for i, v in enumerate(obj) for p in bare_numbers(v, f"{path}[{i}]", key)]
    if isinstance(obj, int | float) and not isinstance(obj, bool):
        return [] if _bare_ok(key) else [path]
    return []


def test_badge_walker_catches_bare_numbers() -> None:
    assert bare_numbers({"P": 0.3}) == ["$.P"]
    assert bare_numbers({"xs": [{"G": 1}]}) == ["$.xs[0].G"]
    assert bare_numbers({"P": {"value": 0.3, "badge": {"kind": "NOPE", "detail": "x"}}})
    assert bare_numbers({"P": {"value": 0.3, "badge": {"kind": "GRAPH", "detail": ""}}})
    assert not bare_numbers(
        {
            "P": {"value": 0.3, "badge": {"kind": "GRAPH", "detail": "e"}},
            "lat": 19.0,
            "seed": 42,
            "startup_ms": 3.0,
            "fetched_at": "x",
        }
    )


def _all_responses(client: TestClient) -> list[tuple[str, Any]]:
    out = [(url, client.get(url).json()) for url, _ in GET_ROUTES]
    out.append(("/api/actions", client.get("/api/actions").json()))
    out.append(("POST /api/whatif", client.post("/api/whatif", json={"actions": [SEGMENT]}).json()))
    out.append(("POST /api/twin", client.post("/api/twin", json={"asset_id": "WTR-004"}).json()))
    out.append(("/api/lab", client.get("/api/lab").json()))
    out.append(
        (
            "POST /api/whatif (refusal)",
            client.post("/api/whatif", json={"actions": [PLC_PATCH]}).json(),
        )
    )
    out.append(
        ("PUT /api/assumptions", client.put("/api/assumptions", json={"mfa_factor": 0.2}).json())
    )
    out.append(("DELETE /api/assumptions", client.delete("/api/assumptions").json()))
    out.append(("POST /api/plan", client.post("/api/plan", json={}).json()))
    session = TestClient(client.app)  # numbers computed under session and request overrides
    session.put("/api/assumptions", json={"mfa_factor": 0.2, "kev_floor": 0.8})
    for url in (
        "/api/city",
        "/api/assets/WTR-004",
        "/api/graph?kind=network",
        "/api/cascade/PWR-003",
        "/api/paths/WTR-009",
    ):
        out.append((f"session {url}", session.get(url).json()))
    out.append(
        (
            "session POST /api/whatif",
            session.post(
                "/api/whatif",
                json={"actions": [SEGMENT], "assumption_overrides": {"monitored_factor": 0.5}},
            ).json(),
        )
    )
    return out


def _badges(obj: Any) -> list[dict[str, str]]:
    if isinstance(obj, dict):
        if set(obj) == {"value", "badge"}:
            return [obj["badge"]]
        return [b for v in obj.values() for b in _badges(v)]
    if isinstance(obj, list):
        return [b for v in obj for b in _badges(v)]
    return []


ASSUMPTION_PREFIXES = (
    "config/actions.json: ",
    "config/twin.json: ",  # P9 failover twin (defects D-901)
    "config/lab_events.yaml: ",  # P9 lab replay (defects D-902)
    "profiles.",
    "mc_trials override",
    "validation bound of ",
    "API bound: ",
    "config/controls.json: ",
)


def _assumption_key_ok(detail: str, keys: set[str]) -> bool:
    if detail.startswith(ASSUMPTION_PREFIXES):
        return True
    return detail.split(" ")[0] in keys


def test_every_number_has_badge(client: TestClient) -> None:
    responses = _all_responses(client)
    problems = {url: bad for url, body in responses if (bad := bare_numbers(body))}
    assert not problems, json.dumps({k: v[:5] for k, v in problems.items()}, indent=1)
    # Details, not just kinds (D-415): ASSUMPTION names a real key, FEED carries a fetch date.
    from api.overrides import flatten

    keys = set(flatten(load_assumptions())) | {"seed", "profile"}
    badges = [b for _, body in responses for b in _badges(body)]
    bad_assumption = {
        b["detail"]
        for b in badges
        if b["kind"] == "ASSUMPTION" and not _assumption_key_ok(b["detail"], keys)
    }
    assert not bad_assumption
    assert all(
        re.search(r"fetched \d{4}-\d{2}-\d{2}", b["detail"]) for b in badges if b["kind"] == "FEED"
    )
    # Numbers computed under overrides say so.
    by_url = dict(responses)
    city_badge = by_url["session /api/city"]["city_risk"]["badge"]["detail"]
    assert city_badge.endswith("session overrides: kev_floor, mfa_factor")
    w = by_url["session POST /api/whatif"]
    assert "request overrides: monitored_factor" in w["delta"]["badge"]["detail"]
    assert w["assumptions_overridden"] == ["kev_floor", "mfa_factor", "monitored_factor"]
    p_v = {v["cve_id"]: v for v in by_url["session /api/assets/WTR-004"]["vulns"]}
    assert p_v["CVE-2023-6448"]["p_v"]["badge"]["detail"] == "kev_floor (session override)"


def test_every_api_route_is_exercised(client: TestClient) -> None:
    """A new route cannot skip the badge walker: every /api route appears in this suite."""
    covered = {("get", u.split("?")[0]) for u, _ in GET_ROUTES} | {
        ("get", "/api/actions"),
        ("post", "/api/whatif"),
        ("put", "/api/assumptions"),
        ("delete", "/api/assumptions"),
        ("post", "/api/plan"),
        ("post", "/api/twin"),
        ("get", "/api/lab"),
        # exercised with points by tests/test_api_replay.py (stub replay, badge walker included)
        ("post", "/api/replay/start"),
        ("get", "/api/replay/stream"),
        ("post", "/api/replay/stop"),
    }
    templates = {
        "/api/assets/{asset_id}": "/api/assets/PWR-001",
        "/api/paths/{asset_id}": "/api/paths/WTR-009",
        "/api/cascade/{asset_id}": "/api/cascade/PWR-003",
        "/api/scenario/{name}": "/api/scenario/vendor_compromise",
        "/api/explain/{asset_id}": "/api/explain/WTR-004",
        "/api/compliance/{asset_id}": "/api/compliance/WTR-004",
        "/api/report/incident-draft/{asset_id}": "/api/report/incident-draft/WTR-004",
    }
    # From the OpenAPI document: FastAPI 0.162 hides included routes from app.routes (D-409).
    paths = client.get("/api/openapi.json").json()["paths"]
    documented = {(m, p) for p, ops in paths.items() for m in ops}
    # P4 13, P6 /actions, P5 /uncertainty /plan /timeline /replay*4, P7 /explain /compliance
    # /report/incident-draft, P9 /twin /lab
    assert len(documented) == 26
    missing = {(m, p) for m, p in documented if (m, templates.get(p, p)) not in covered}
    assert not missing


# ---- every route returns 200 with a valid body ---------------------------------------------------


@pytest.mark.parametrize(("url", "model"), GET_ROUTES, ids=[u for u, _ in GET_ROUTES])
def test_route_ok(client: TestClient, url: str, model: type[BaseModel] | None) -> None:
    r = client.get(url)
    assert r.status_code == 200, r.text
    assert r.headers["x-data-provenance"] == "synthetic"
    if model is not None:
        model.model_validate(r.json())
    else:
        rows = [schemas.AssetOut.model_validate(x) for x in r.json()]
        assert rows and [x.rank for x in rows] == list(range(1, len(rows) + 1))


def test_docs_and_openapi_render(client: TestClient) -> None:
    docs = client.get("/api/docs")
    assert docs.status_code == 200 and "swagger-ui" in docs.text.lower()
    assert client.get("/api/openapi.json").json()["info"]["title"] == "CityRisk API"


@pytest.mark.parametrize(
    "url",
    [
        "/api/assets/NOPE-001",
        "/api/paths/NOPE-001",
        "/api/cascade/NOPE-001",
        "/api/scenario/nope",
        "/api/city?scenario=nope",
        "/api/scenario/cache",
    ],
)
def test_unknown_names_are_404(client: TestClient, url: str) -> None:
    r = client.get(url)
    assert r.status_code == 404
    assert r.headers["x-data-provenance"] == "synthetic"


@pytest.mark.parametrize(
    "url",
    [
        "/api/assets?sector=nope",
        "/api/assets?sort=nope",
        "/api/assets?limit=0",
        "/api/graph?kind=nope",
        "/api/paths/WTR-009?k=0",
        "/api/paths/WTR-009?k=11",
    ],
)
def test_bad_parameters_are_422(client: TestClient, url: str) -> None:
    assert client.get(url).status_code == 422


# ---- /health, /city, /assets -------------------------------------------------------------------


def test_health(client: TestClient) -> None:
    h = client.get("/api/health").json()
    assert (h["status"], h["profile"], h["scenario"], h["seed"]) == ("ok", "demo", "baseline", 42)
    assert h["manifest_sha256"] == hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
    assert {f["name"] for f in h["feeds"]} == {"kev", "epss", "nvd", "attack_ics"}
    # Which models are loaded depends on whether a verified ML drop is in the tree
    # (P3-INT swaps one in). Either state is valid, so assert the invariant: a
    # loaded model is exactly one that metrics.json records as passing its gate.
    gated: set[str] = set()
    if METRICS.exists():
        gated = {
            name
            for name, entry in json.loads(METRICS.read_text(encoding="utf-8")).items()
            if entry.get("gate_passed")
        }
    assert set(h["models_loaded"]) == gated, (
        "models_loaded must be exactly the gate-passing models in models/metrics.json"
    )
    assert set(h["scenarios"]) == {"baseline", "vendor_compromise", "iot_botnet", "insider_sldc"}
    assert 0 < h["startup_ms"] < STARTUP_BUDGET_MS  # P5 acceptance, D-304


def test_city_matches_the_engine(client: TestClient) -> None:
    c = client.get("/api/city").json()
    st = CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())
    from engine.risk import evaluate, gateway_values

    ev = evaluate(st)
    g = gateway_values(st, ev.trials, ev.seed)
    assert c["city_risk"]["value"] == ev.city_risk
    assert c["count"] == 90 and sum(s["count"] for s in c["sectors"]) == 90
    assert c["threat_level"] == "baseline" and c["unit"] == "PHE"  # band: P5 tests below
    top = [st.ids[i] for i in np.argsort(-g.G, kind="stable")[:5]]
    assert [t["asset_id"] for t in c["top_gateways"]] == top
    assert c["top_gateways"][0]["asset_id"] == "PWR-001"  # the VPN gateway (D-101)


@pytest.mark.parametrize(
    ("sort", "field"), [("gateway_value", "G"), ("p", "P"), ("impact", "impact")]
)
def test_assets_sorted_descending(client: TestClient, sort: str, field: str) -> None:
    rows = client.get(f"/api/assets?sort={sort}").json()
    values = [r[field]["value"] for r in rows]
    assert len(rows) == 90 and values == sorted(values, reverse=True)


def test_assets_filter_and_limit(client: TestClient) -> None:
    rows = client.get("/api/assets?sector=water&limit=3").json()
    assert len(rows) == 3 and {r["sector"] for r in rows} == {"water"}


def test_asset_detail(client: TestClient) -> None:
    d = client.get("/api/assets/WTR-004").json()
    assert d["asset"]["asset_id"] == "WTR-004" and d["confidence"] == "Medium"  # KEV, OT (D-403)
    v = {x["cve_id"]: x for x in d["vulns"]}["CVE-2023-6448"]
    assert v["cvss_base"]["badge"]["kind"] == "FEED" and v["in_kev"]
    assert v["p_v"]["badge"] == {"kind": "ASSUMPTION", "detail": "kev_floor"}
    assert d["top_driver"] == {"kind": "cve", "id": "CVE-2023-6448", "source": "KEV_FLOOR"}
    patch = {c["action_id"]: c for c in d["controls"]}["patch_cve"]
    assert patch["targets"][0]["refused"].startswith("OT rule")  # D-405
    known = {r.ref for refs in load_controls().actions.values() for r in refs}
    assert {r["ref"] for c in d["controls"] for r in c["refs"]} <= known


def test_asset_record_numbers_carry_record_provenance(client: TestClient) -> None:
    rec = client.get("/api/assets/WTR-004").json()["asset"]
    assert rec["patch_window_days"]["badge"]["kind"] == "SYNTHETIC"
    assert rec["provenance"]["cpe_list"] == "FEED" and rec["cpe_list"]


def _share(row: dict[str, Any], city_risk: float) -> float:
    return 100 * row["G"]["value"] / city_risk


def test_g_share_is_g_over_city_risk(client: TestClient) -> None:
    c = client.get("/api/city").json()
    risk = c["city_risk"]["value"]
    top = c["top_gateways"][0]
    assert top["asset_id"] == "PWR-001"
    assert top["G_share"]["value"] == pytest.approx(_share(top, risk))
    assert 47.0 <= top["G_share"]["value"] <= 48.8  # the VPN gateway carries about 48 % of it
    badge = top["G_share"]["badge"]
    assert badge["kind"] == "GRAPH" and badge["detail"].startswith("100 x G / city risk; ")
    for row in client.get("/api/assets").json():
        assert row["G_share"]["value"] == pytest.approx(_share(row, risk))
        assert row["G_share"]["badge"]["kind"] == "GRAPH"
    d = client.get("/api/assets/PWR-001").json()
    assert d["G_share"]["value"] == pytest.approx(top["G_share"]["value"])


def test_g_share_follows_session_overrides(client: TestClient, fresh: TestClient) -> None:
    fresh.put("/api/assumptions", json={"mfa_factor": 0.2})
    c = fresh.get("/api/city").json()
    top = c["top_gateways"][0]
    assert top["G_share"]["value"] == pytest.approx(_share(top, c["city_risk"]["value"]))
    assert top["G_share"]["badge"]["detail"].endswith("session overrides: mfa_factor")


def test_cvss_max_is_the_highest_cve_and_the_decoy_is_inert(client: TestClient) -> None:
    rows = client.get("/api/assets").json()
    risk = client.get("/api/city").json()["city_risk"]["value"]
    with_cves = 0
    best: tuple[float, dict[str, Any]] = (-1.0, {})
    for row in rows:
        d = client.get(f"/api/assets/{row['asset_id']}").json()
        cvss = [v["cvss_base"] for v in d["vulns"]]
        if not cvss:
            assert row["cvss_max"] is None and d["cvss_max"] is None
            continue
        with_cves += 1
        top = max(cvss, key=lambda n: n["value"])
        assert row["cvss_max"]["value"] == top["value"] == d["cvss_max"]["value"]
        assert row["cvss_max"]["badge"] == top["badge"]
        assert row["cvss_max"]["badge"]["kind"] == "FEED"
        if top["value"] > best[0]:
            best = (top["value"], row)
    assert with_cves > 0
    decoy = best[1]  # highest CVSS on baseline: the decoy that CVSS-only tools rank first
    assert best[0] >= 9.0
    assert _share(decoy, risk) < 5.0


def test_actions_catalogue(client: TestClient) -> None:
    r = client.get("/api/actions")
    assert r.status_code == 200 and r.headers["x-data-provenance"] == "synthetic"
    rows = [schemas.ActionSpecOut.model_validate(x) for x in r.json()]
    specs = load_actions()
    assert len(rows) == 9 and [x.id for x in rows] == [a.id for a in specs]
    for out, spec in zip(rows, specs, strict=True):
        assert (out.target, out.ot_rule_applies, out.description) == (
            spec.target,
            spec.ot_rule_applies,
            spec.description,
        )
        assert out.effort_hours.value == spec.effort_hours
        assert out.effort_hours.badge.kind == "ASSUMPTION"
        assert out.effort_hours.badge.detail == f"config/actions.json: {spec.id}.effort_hours"
    assert not bare_numbers(r.json())


# ---- /graph, /paths, /cascade ------------------------------------------------------------------


@pytest.mark.parametrize(("kind", "n_edges"), [("network", 161), ("dependency", 168)])
def test_graph_is_cytoscape_json(client: TestClient, kind: str, n_edges: int) -> None:
    g = client.get(f"/api/graph?kind={kind}").json()
    nodes = {n["data"]["id"] for n in g["elements"]["nodes"]}
    edges = g["elements"]["edges"]
    assert len(nodes) == 90 and len(edges) == n_edges
    assert len({e["data"]["id"] for e in edges}) == n_edges
    assert all(e["data"]["source"] in nodes and e["data"]["target"] in nodes for e in edges)
    deciles = [n["data"]["G_decile"]["value"] for n in g["elements"]["nodes"]]
    assert set(deciles) <= set(range(11)) and 10 in deciles
    if kind == "network":
        assert all(0.0 <= e["data"]["f"]["value"] <= 1.0 for e in edges)


def test_paths(client: TestClient) -> None:
    p = client.get("/api/paths/WTR-009?k=2").json()
    assert p["count"] == len(p["paths"]) <= 2
    probs = [x["prob"]["value"] for x in p["paths"]]
    assert probs == sorted(probs, reverse=True)
    catalogue = json.loads((ROOT / "data" / "feeds" / "attack_ics.json").read_text())
    ids = {t["technique_id"] for t in catalogue["techniques"]}
    for path in p["paths"]:
        assert path["hops"][-1]["asset_id"] == "WTR-009"
        for hop in path["hops"]:
            assert set(hop["attack_ids"]) <= ids
            assert [t["technique_id"] for t in hop["techniques"]] == hop["attack_ids"]


def test_cascade(client: TestClient) -> None:
    c = client.get("/api/cascade/PWR-003").json()
    steps = c["steps"]
    step = c["step_hours"]["value"]
    assert len(steps) == round(c["horizon_hours"]["value"] / step) == 96
    assert [s["t"]["value"] for s in steps] == [k * step for k in range(96)]
    assert "PWR-003" in steps[0]["down"]
    counts: dict[str, int] = {}
    for s in steps:
        for a in s["down"]:
            counts[a] = counts.get(a, 0) + 1
    assert {h["asset_id"]: h["hours"]["value"] for h in c["hours_lost"]} == {
        a: n * step for a, n in counts.items()
    }
    detail = client.get("/api/assets/PWR-003").json()
    assert c["impact"]["value"] == detail["impact"]["value"]


# ---- /whatif -----------------------------------------------------------------------------------


def test_whatif_segment_lowers_risk(client: TestClient) -> None:
    w = client.post("/api/whatif", json={"actions": [SEGMENT]}).json()
    assert w["delta"]["value"] < 0 and w["delta_pct"]["value"] < 0
    assert w["after"]["value"] < w["before"]["value"] and w["refusals"] == []
    assert w["changed_assets"]


def test_whatif_equals_the_engine(client: TestClient) -> None:
    st = CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())
    r = run_whatif(st, [ActionInstance(**SEGMENT)])
    w = client.post("/api/whatif", json={"actions": [SEGMENT]}).json()
    assert (w["before"]["value"], w["after"]["value"], w["delta"]["value"]) == (
        r.before,
        r.after,
        r.delta,
    )


def test_whatif_patch_on_unpatchable_plc_is_refused(client: TestClient) -> None:
    w = client.post("/api/whatif", json={"actions": [PLC_PATCH]}).json()
    (ref,) = w["refusals"]
    assert ref["action"] == PLC_PATCH and ref["reason"].startswith("OT rule")
    assert ref["alternatives"] and all(a["id"] != "patch_cve" for a in ref["alternatives"])
    assert w["delta"]["value"] == 0.0


@pytest.mark.parametrize(
    "action",
    [
        {"id": "nope", "target": "PWR-001"},
        {"id": "segment", "target": "PWR-001"},
        {"id": "patch_cve", "target": "PWR-001:CVE-1999-0001"},
        {"id": "disable_service", "target": "NOPE-001"},
        {"id": "backup_upgrade", "target": "no-such-group"},
    ],
)
def test_whatif_bad_actions_are_422(client: TestClient, action: dict[str, str]) -> None:
    assert client.post("/api/whatif", json={"actions": [action]}).status_code == 422


def test_whatif_without_actions_changes_nothing(client: TestClient) -> None:
    w = client.post("/api/whatif", json={"actions": []}).json()
    assert w["delta"]["value"] == 0.0 and w["changed_assets"] == []


def test_whatif_on_a_scenario(client: TestClient) -> None:
    base = client.post("/api/whatif", json={"actions": [SEGMENT]}).json()
    vc = client.post(
        "/api/whatif", json={"actions": [SEGMENT], "scenario": "vendor_compromise"}
    ).json()
    assert vc["scenario"] == "vendor_compromise"
    assert vc["before"]["value"] != base["before"]["value"]


def test_whatif_request_overrides_do_not_touch_the_session(client: TestClient) -> None:
    default = client.post("/api/whatif", json={"actions": [SEGMENT]}).json()
    over = client.post(
        "/api/whatif", json={"actions": [SEGMENT], "assumption_overrides": {"mfa_factor": 0.1}}
    ).json()
    assert over["before"]["value"] != default["before"]["value"]
    assert client.get("/api/assumptions").json()["overridden"] == []
    assert (
        client.post(
            "/api/whatif", json={"actions": [SEGMENT], "assumption_overrides": {"seed": 1}}
        ).status_code
        == 422
    )


@pytest.mark.skipif(os.environ.get("CITYRISK_SKIP_PERF") == "1", reason="CITYRISK_SKIP_PERF=1")
def test_whatif_p95_under_one_second(client: TestClient) -> None:
    """research.md §10.10: /whatif p95 < 1.0 s, over 20 calls across action types."""
    edges = ["PWR-002->WTR-002", "PWR-001->PWR-002", "WTR-002->WTR-004"]
    calls = [{"id": a, "target": e} for e in edges for a in ("segment", "enable_mfa", "monitor")]
    calls += [
        {"id": "remove_exposure", "target": "PWR-001"},
        {"id": "remove_default_creds", "target": "WTR-004"},
        {"id": "disable_service", "target": "PWR-001"},
        PLC_PATCH,
    ]
    calls += [{"id": "unidirectional_gateway", "target": e} for e in edges]
    calls += [
        {"id": "backup_upgrade", "target": t["target"]}
        for c in client.get("/api/assets/HLT-008").json()["controls"]
        if c["action_id"] == "backup_upgrade"
        for t in c["targets"]
    ]
    calls = (calls * 2)[:20]
    times = []
    for act in calls:
        t = time.perf_counter()
        r = client.post("/api/whatif", json={"actions": [act]})
        times.append(time.perf_counter() - t)
        assert r.status_code == 200, (act, r.text)
    assert float(np.percentile(times, 95)) < 1.0, sorted(times)[-3:]


# ---- /scenario ---------------------------------------------------------------------------------


def test_scenario_changes_city_risk(client: TestClient) -> None:
    base = client.get("/api/city").json()["city_risk"]["value"]
    for name in ("vendor_compromise", "iot_botnet", "insider_sldc"):
        s = client.get(f"/api/scenario/{name}").json()
        assert s["scenario"] == name and s["city_risk"]["value"] != base
    assert client.get("/api/city").json()["city_risk"]["value"] == base  # baseline untouched


# ---- /assumptions (session) --------------------------------------------------------------------


def test_put_assumptions_is_session_scoped(client: TestClient, fresh: TestClient) -> None:
    yaml_before = (ROOT / "config" / "assumptions.yaml").read_bytes()
    session = TestClient(client.app)
    default = session.get("/api/city").json()["city_risk"]["value"]
    r = session.put("/api/assumptions", json={"mfa_factor": 0.1})
    assert r.status_code == 200 and r.json()["overridden"] == ["mfa_factor"]
    assert "httponly" in r.headers["set-cookie"].lower()
    changed = session.get("/api/city").json()
    assert changed["city_risk"]["value"] != default
    assert changed["assumptions_overridden"] == ["mfa_factor"]
    assert fresh.get("/api/city").json()["city_risk"]["value"] == default  # a new session
    row = {x["key"]: x for x in session.get("/api/assumptions").json()["rows"]}["mfa_factor"]
    assert row["value"]["value"] == 0.1 and row["default"]["value"] == 0.3 and row["overridden"]
    assert session.delete("/api/assumptions").json()["overridden"] == []
    assert session.get("/api/city").json()["city_risk"]["value"] == default
    assert (ROOT / "config" / "assumptions.yaml").read_bytes() == yaml_before


def test_session_overrides_reach_whatif(client: TestClient) -> None:
    session = TestClient(client.app)
    patch = {"id": "patch_cve", "target": "PWR-004:CVE-2019-6572"}  # patch window 60 d > 30 d
    assert session.post("/api/whatif", json={"actions": [patch]}).json()["refusals"]
    session.put("/api/assumptions", json={"planner.ot_patch_window_max_days": 60})
    assert session.post("/api/whatif", json={"actions": [patch]}).json()["refusals"] == []


def test_override_equal_to_default_is_dropped(client: TestClient) -> None:
    session = TestClient(client.app)
    session.put("/api/assumptions", json={"mfa_factor": 0.1})
    assert session.put("/api/assumptions", json={"mfa_factor": 0.3}).json()["overridden"] == []


@pytest.mark.parametrize("key", sorted(LOCKED))
def test_locked_assumption_keys_are_refused(client: TestClient, key: str) -> None:
    session = TestClient(client.app)
    r = session.put("/api/assumptions", json={key: 1})
    assert r.status_code == 422 and "read-only" in r.text
    row = {x["key"]: x for x in session.get("/api/assumptions").json()["rows"]}.get(key)
    assert row is None or row["editable"] is False  # profile is not numeric, so not listed


@pytest.mark.parametrize(
    "body",
    [
        {"mfa_factor": 1.5},
        {"entry_weight.ot": -0.1},
        {"kev_ransomware_floor": 0.5},
        {"lr_clip.0": 0},
        {"planner.ot_patch_window_max_days": 2.5},
        {"no_such_key": 1},
        {"mfa_factor": True},
        {"mfa_factor": "0.1"},
        {"icu_weight": 1e306},  # overflowed impact to inf before D-411
        {"icu_weight": 30.5},  # over the API bound, 10 x the configured 3.0
        {"life_safety_multiplier": 1e300},
        {"planner.budget_hours": -1},
    ],
)
def test_assumption_bounds_are_enforced(client: TestClient, body: dict[str, Any]) -> None:
    session = TestClient(client.app)
    assert session.put("/api/assumptions", json=body).status_code == 422
    assert session.get("/api/assumptions").json()["overridden"] == []


def test_assumption_table(client: TestClient) -> None:
    rows = {x["key"]: x for x in client.get("/api/assumptions").json()["rows"]}
    m = rows["mfa_factor"]
    assert (m["minimum"]["value"], m["maximum"]["value"], m["editable"]) == (0, 1, True)
    assert m["note"] and "MFA" in m["note"]
    assert rows["lr_clip.0"]["min_exclusive"] is True and rows["entry_weight.ot"]["note"]
    assert rows["seed"]["editable"] is False


# ---- /model-card -------------------------------------------------------------------------------


def test_model_card_reflects_the_drop_state(client: TestClient) -> None:
    """`/model-card` serves the card either way; only status and metrics differ.

    With no drop: status "stub" and no metrics. With a verified drop in the tree:
    status "loaded" and every gate-passing model listed. The required line travels
    with the card in both states, and a failed gate is never served.
    """
    m = client.get("/api/model-card").json()
    assert "Not for operational use" in m["markdown"]
    if METRICS.exists():
        gated = {
            name
            for name, entry in json.loads(METRICS.read_text(encoding="utf-8")).items()
            if entry.get("gate_passed")
        }
        assert m["status"] == "loaded"
        assert {entry["model"] for entry in m["metrics"]} == gated
        assert all(entry["gate_passed"] for entry in m["metrics"])
    else:
        assert m["status"] == "stub" and m["metrics"] == []


@pytest.mark.skipif(not METRICS.exists(), reason="no ML drop in the tree")
def test_model_card_badges_match_metrics(client: TestClient) -> None:
    """P3 drop (2026-10-31): every metric from models/metrics.json, MODEL-badged with its gate."""
    m = client.get("/api/model-card").json()
    metrics = json.loads((ROOT / "models" / "metrics.json").read_text())
    assert m["status"] == "loaded" and "Not for operational use" in m["markdown"]
    assert {row["model"] for row in m["metrics"]} == set(metrics)
    for row in m["metrics"]:
        ref = metrics[row["model"]]
        assert row["value"]["value"] == ref["value"] and row["gate_passed"] == ref["gate_passed"]
        assert row["value"]["badge"]["kind"] == "MODEL"
        assert row["value"]["badge"]["detail"].startswith(f"{row['model']}: {ref['metric']}")


def test_model_card_with_metrics(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from api.routers import model_card

    metrics = tmp_path / "metrics.json"
    metrics.write_text(
        json.dumps(
            {
                "hai_if": {
                    "metric": "PR-AUC",
                    "value": 0.41,
                    "split": "test4-5",
                    "positive_rate": 0.03,
                    "gate_passed": False,
                }
            }
        )
    )
    monkeypatch.setattr(model_card, "METRICS", metrics)
    m = client.get("/api/model-card").json()
    (row,) = m["metrics"]
    assert row["value"]["badge"]["kind"] == "MODEL"
    assert "gate not passed" in row["value"]["badge"]["detail"]
    assert row["context"][0]["name"] == "positive_rate" and not bare_numbers(m)


# ---- OpenAPI export (P4-5) ---------------------------------------------------------------------


def test_openapi_in_sync() -> None:
    assert OUT.exists(), "run `python -m api.openapi_export`"
    assert OUT.read_text(encoding="utf-8") == render(), (
        "web/src/api/openapi.json is stale: run `python -m api.openapi_export`"
    )


# ---- startup -----------------------------------------------------------------------------------


def test_startup_offline_within_budget() -> None:
    """Runs inside the network guard, so any network call during startup fails the test."""
    t = time.perf_counter()
    with TestClient(create_app(rate_limit="off")) as c:
        elapsed = time.perf_counter() - t
        assert c.get("/api/health").json()["startup_ms"] < STARTUP_BUDGET_MS
    assert elapsed < STARTUP_BUDGET_MS / 1000


RAW_BAD = [
    b'{"icu_weight": Infinity}',
    b'{"icu_weight": NaN}',
    b'{"icu_weight": -Infinity}',
    b'{"icu_weight": 1' + b"0" * 400 + b"}",  # 10**400: OverflowError before D-411
    b'{"planner.ot_patch_window_max_days": NaN}',
    b'{"planner.ot_patch_window_max_days": 1' + b"0" * 400 + b"}",
]


@pytest.mark.parametrize("raw", RAW_BAD, ids=range(len(RAW_BAD)))
def test_non_finite_overrides_are_422(client: TestClient, raw: bytes) -> None:
    session = TestClient(client.app)
    headers = {"content-type": "application/json"}
    assert session.put("/api/assumptions", content=raw, headers=headers).status_code == 422
    body = b'{"actions": [], "assumption_overrides": ' + raw + b"}"
    assert session.post("/api/whatif", content=body, headers=headers).status_code == 422


def test_bad_override_never_poisons_a_session(client: TestClient) -> None:
    """D-411: a rejected PUT stores nothing; the session keeps working with its old overrides."""
    session = TestClient(client.app)
    assert session.put("/api/assumptions", json={"mfa_factor": 0.2}).status_code == 200
    for raw in RAW_BAD:
        r = session.put(
            "/api/assumptions", content=raw, headers={"content-type": "application/json"}
        )
        assert r.status_code == 422
    assert session.get("/api/assumptions").json()["overridden"] == ["mfa_factor"]
    for url in ("/api/city", "/api/assets", "/api/graph", "/api/cascade/PWR-003"):
        assert session.get(url).status_code == 200, url
    assert session.put("/api/assumptions", json={"icu_weight": 30}).status_code == 200  # at bound
    assert session.get("/api/city").status_code == 200


def test_empty_override_set_creates_no_session(client: TestClient) -> None:
    session = TestClient(client.app)
    r = session.put("/api/assumptions", json={})
    assert r.status_code == 200 and "set-cookie" not in r.headers
    r = session.put("/api/assumptions", json={"mfa_factor": 0.3})  # equal to the default
    assert "set-cookie" not in r.headers


def test_identical_cache_misses_compute_once(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-412: concurrent first requests for the same override set run the engine once."""
    from api import deps

    calls: list[str] = []
    real = deps.compute_results

    def counting(*args: Any, **kwargs: Any) -> Any:
        calls.append(args[0])
        return real(*args, **kwargs)

    monkeypatch.setattr(deps, "compute_results", counting)
    sessions = [TestClient(client.app) for _ in range(6)]
    for s in sessions:
        s.put("/api/assumptions", json={"econ_weight": 0.0234})
    with ThreadPoolExecutor(max_workers=6) as pool:
        codes = list(pool.map(lambda s: s.get("/api/city").status_code, sessions))
    assert codes == [200] * 6 and len(calls) == 1


def test_health_does_not_wait_for_the_engine() -> None:
    """D-412: with every worker thread blocked on the engine lock, /api/health still answers.

    One entered TestClient, so every request shares one event loop and its 40-thread pool. The
    lock is released before the pool shuts down, so a regression fails instead of hanging.
    """
    from api.deps import ENGINE_LOCK

    with TestClient(create_app(rate_limit="off")) as c:
        c.put("/api/assumptions", json={"econ_weight": 0.0345})  # /city becomes a cache miss
        pool = ThreadPoolExecutor(max_workers=46)
        ENGINE_LOCK.acquire()
        held = True
        try:
            blocked = [pool.submit(c.get, "/api/city") for _ in range(45)]
            threading.Event().wait(1.0)  # let them occupy the thread pool
            try:
                health = pool.submit(c.get, "/api/health").result(timeout=10)
            finally:
                still_waiting = not any(f.done() for f in blocked)
                ENGINE_LOCK.release()
                held = False
            assert health.status_code == 200 and still_waiting
            assert all(f.result(timeout=60).status_code == 200 for f in blocked)
        finally:
            if held:
                ENGINE_LOCK.release()
            pool.shutdown(wait=True)


def test_engine_caches_are_only_touched_under_the_lock(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """D-404/D-416: every access to the engine's two memo caches happens with ENGINE_LOCK held,
    from startup through every engine-calling route (the concurrency test alone could not tell)."""
    from collections import OrderedDict

    import engine.attack_mc
    import engine.risk
    from api.deps import ENGINE_LOCK

    log: list[str] = []

    class Guarded(OrderedDict):  # type: ignore[type-arg]
        def _check(self, op: str) -> None:
            log.append(op if ENGINE_LOCK._is_owned() else f"UNLOCKED {op}")  # type: ignore[attr-defined]

        def get(self, *a: Any) -> Any:
            self._check("get")
            return super().get(*a)

        def __getitem__(self, k: Any) -> Any:
            self._check("getitem")
            return super().__getitem__(k)

        def __setitem__(self, k: Any, v: Any) -> None:
            self._check("setitem")
            super().__setitem__(k, v)

        def __contains__(self, k: object) -> bool:
            self._check("contains")
            return super().__contains__(k)

        def move_to_end(self, *a: Any, **kw: Any) -> None:
            self._check("move_to_end")
            super().move_to_end(*a, **kw)

        def popitem(self, *a: Any, **kw: Any) -> Any:
            self._check("popitem")
            return super().popitem(*a, **kw)

        def setdefault(self, *a: Any) -> Any:
            self._check("setdefault")
            return super().setdefault(*a)

    monkeypatch.setattr(engine.attack_mc, "_RUN_CACHE", Guarded())
    monkeypatch.setattr(engine.risk, "_IMPACT_CACHE", Guarded())
    monkeypatch.setenv("CITYRISK_CACHE_DIR", str(tmp_path))
    with TestClient(create_app(rate_limit="off")) as c:
        c.put("/api/assumptions", json={"life_safety_multiplier": 2.5})
        for url in (
            "/api/city",
            "/api/assets",
            "/api/assets/WTR-004",
            "/api/graph",
            "/api/paths/WTR-009?k=5",
            "/api/cascade/PWR-003",
            "/api/scenario/vendor_compromise",
            "/api/uncertainty",
        ):
            assert c.get(url).status_code == 200, url
        assert c.post("/api/plan", json={"budget_hours": 6}).status_code == 200
        for act in (SEGMENT, PLC_PATCH, {"id": "remove_exposure", "target": "PWR-001"}):
            assert c.post("/api/whatif", json={"actions": [act]}).status_code == 200
        groups = [
            t["target"]
            for ctl in c.get("/api/assets/HLT-008").json()["controls"]
            if ctl["action_id"] == "backup_upgrade"
            for t in ctl["targets"]
        ]
        assert (
            c.post(
                "/api/whatif", json={"actions": [{"id": "backup_upgrade", "target": groups[0]}]}
            ).status_code
            == 200
        )
    assert len(log) > 50  # the guard really saw the engine work
    assert not [op for op in log if op.startswith("UNLOCKED")]


# ---- P5: /uncertainty, /plan, /city band -------------------------------------------------------


def test_uncertainty_then_city_band(client: TestClient, cache_dir: Path) -> None:
    u = client.get("/api/uncertainty").json()
    band = {k: u["city_risk"][k]["value"] for k in ("p10", "p50", "p90")}
    assert band["p10"] <= band["p50"] <= band["p90"] and len(u["assets"]) == 90
    for a in u["assets"]:
        p = [a["P"][k]["value"] for k in ("p10", "p50", "p90")]
        assert p == sorted(p)
    assert client.get("/api/uncertainty").json()["cached"] is True
    city = client.get("/api/city").json()["band"]
    assert {k: city[k]["value"] for k in band} == band
    assert (cache_dir / "baseline" / "uncertainty.json").exists()
    assert client.get("/api/city?scenario=iot_botnet").json()["band"] is None  # never computed


def test_uncertainty_under_overrides_is_separate(client: TestClient, cache_dir: Path) -> None:
    client.get("/api/uncertainty")
    session = TestClient(client.app)
    session.put("/api/assumptions", json={"life_safety_multiplier": 3.0})
    assert session.get("/api/city").json()["band"] is None
    mine = session.get("/api/uncertainty").json()
    assert mine["assumptions_overridden"] == ["life_safety_multiplier"]
    assert (
        mine["city_risk"]["p50"]["value"]
        != client.get("/api/uncertainty").json()["city_risk"]["p50"]["value"]
    )
    assert (
        "session overrides: life_safety_multiplier" in mine["city_risk"]["p50"]["badge"]["detail"]
    )
    assert sorted(p.name for p in cache_dir.iterdir()) == ["baseline"]  # overrides: memory only


def test_uncertainty_cache_survives_a_restart(cache_dir: Path) -> None:
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("CITYRISK_CACHE_DIR", str(cache_dir))
        (cache_dir / "baseline").mkdir(parents=True, exist_ok=True)
        with TestClient(create_app(rate_limit="off")) as c:
            if not (cache_dir / "baseline" / "uncertainty.json").exists():
                c.get("/api/uncertainty")
        with TestClient(create_app(rate_limit="off")) as c:
            assert c.get("/api/city").json()["band"] is not None  # loaded at startup
            assert c.get("/api/uncertainty").json()["cached"] is True


def test_plan_route_matches_the_engine(client: TestClient) -> None:
    from engine.planner import plan as engine_plan

    j = client.post("/api/plan", json={}).json()
    st = CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())
    ref = engine_plan(st)
    assert [(s["action"]["id"], s["action"]["target"]) for s in j["ours"]] == [
        (s.action.id, s.action.target) for s in ref.ours
    ]
    assert [s["city_risk_after"]["value"] for s in j["ours"]] == [
        s.city_risk_after for s in ref.ours
    ]
    assert j["budget_hours"]["value"] == 40 and j["before"]["value"] == ref.before
    assert [s["cumulative_removed"]["value"] for s in j["ours"]] == [
        s.cumulative_removed for s in ref.ours
    ]  # D-515
    assert [s["asset_id"] for s in j["ours"]] == [s.asset_id for s in ref.ours]
    assert j["ours_curve"][0]["hours"]["value"] == 0.0
    assert j["ours_curve"][-1]["city_risk"]["value"] < j["baseline_curve"][-1]["city_risk"]["value"]
    unpatchable = {a.asset_id for a in st.assets if not a.patchable or a.patch_window_days > 30}
    for s in j["ours"] + j["baseline"]:
        if s["action"]["id"] == "patch_cve":
            assert s["action"]["target"].split(":")[0] not in unpatchable
    for r in j["ot_refusals"]:
        cve = r["action"]["target"].split(":")[1]
        assert r["alternatives"] and all(a["compensating_for"] == cve for a in r["alternatives"])


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"budget_hours": 0}, 422),
        ({"budget_hours": -5}, 422),
        ({"budget_hours": 401}, 422),
        ({"budget_hours": "40"}, 422),
        ({"scenario": "nope"}, 404),
        ({"budget": 40}, 422),
    ],
)
def test_plan_rejects_bad_requests(client: TestClient, body: dict[str, Any], status: int) -> None:
    assert client.post("/api/plan", json=body).status_code == status  # exact (D-511)


def test_plan_budget_and_scenario(client: TestClient) -> None:
    small = client.post("/api/plan", json={"budget_hours": 8}).json()
    assert small["ours"][-1]["cumulative_hours"]["value"] <= 8
    vc = client.post("/api/plan", json={"scenario": "vendor_compromise"}).json()
    assert vc["scenario"] == "vendor_compromise"
    assert vc["before"]["value"] != small["before"]["value"]
    raw = client.post(
        "/api/plan", content=b'{"budget_hours": NaN}', headers={"content-type": "application/json"}
    )
    assert raw.status_code == 422


@pytest.mark.parametrize(
    "raw", [b'{"budget_hours": NaN}', b'{"budget_hours": Infinity}', b'{"budget_hours": -Infinity}']
)
def test_validation_errors_never_500(client: TestClient, raw: bytes) -> None:
    """D-507: a rejected non-finite number gives 422 with an encodable body, on every route."""
    r = client.post("/api/plan", content=raw, headers={"content-type": "application/json"})
    assert r.status_code == 422 and r.json()["detail"][0]["loc"] == ["body", "budget_hours"]
    w = client.post(
        "/api/whatif", content=b'{"actions": NaN}', headers={"content-type": "application/json"}
    )
    assert w.status_code == 422


# ---- gate-review additions (D-508, D-509, D-513) -----------------------------------------------


def _fresh_app(mp: pytest.MonkeyPatch, cache_dir: Path, **env: str) -> TestClient:
    mp.setenv("CITYRISK_CACHE_DIR", str(cache_dir))
    for k, v in env.items():
        mp.setenv(k, v)
    return TestClient(create_app(rate_limit="off"))


def test_startup_entries_are_never_evicted(tmp_path: Path) -> None:
    """D-508: with a cache of one, session bands and plans never push out the defaults."""
    with (
        pytest.MonkeyPatch.context() as mp,
        _fresh_app(mp, tmp_path, CITYRISK_RESULT_CACHE="1") as c,
    ):
        base = c.get("/api/uncertainty").json()["city_risk"]
        default_plan = c.post("/api/plan", json={}).json()
        for v in (0.2, 0.25):
            s = TestClient(c.app)
            s.put("/api/assumptions", json={"mfa_factor": v})
            assert s.get("/api/uncertainty").json()["cached"] is False
            assert s.post("/api/plan", json={"budget_hours": 6}).status_code == 200
        assert c.get("/api/city").json()["band"] == base  # the default band is still there
        assert c.get("/api/uncertainty").json()["cached"] is True
        t = time.perf_counter()
        assert c.post("/api/plan", json={}).json() == default_plan
        assert time.perf_counter() - t < 1.0  # pinned, not recomputed


def test_unwritable_cache_still_serves_bands(tmp_path: Path) -> None:
    """D-508: a cache directory that cannot be written is logged, not a 500."""
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("x")  # CITYRISK_CACHE_DIR is a file: every write fails
    with pytest.MonkeyPatch.context() as mp, _fresh_app(mp, blocker) as c:
        first = c.get("/api/uncertainty")
        assert first.status_code == 200 and first.json()["cached"] is False
        assert c.get("/api/uncertainty").json()["cached"] is True
        assert c.get("/api/city").json()["band"] is not None


def test_band_shared_when_overrides_do_not_touch_it(client: TestClient) -> None:
    """D-508: bands are keyed by their inputs; a planner override does not need a new band."""
    client.get("/api/uncertainty")
    s = TestClient(client.app)
    s.put("/api/assumptions", json={"planner.budget_hours": 20})
    assert s.get("/api/city").json()["band"] is not None
    assert s.get("/api/uncertainty").json()["cached"] is True


def test_fractional_budgets_share_a_plan(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-509: efforts are whole hours, so 12.5 h and 12.9 h buy exactly what 12 h buys."""
    from api import dynamics

    calls: list[Any] = []
    real = dynamics.plan

    def counting(*args: Any, **kwargs: Any) -> Any:
        calls.append(kwargs.get("budget_hours"))
        return real(*args, **kwargs)

    monkeypatch.setattr(dynamics, "plan", counting)
    a = client.post("/api/plan", json={"budget_hours": 12.5}).json()
    b = client.post("/api/plan", json={"budget_hours": 12.9}).json()
    c = client.post("/api/plan", json={"budget_hours": 12}).json()
    assert a["ours"] == b["ours"] == c["ours"] and a["budget_hours"]["value"] == 12
    assert "rounded down to whole hours" in a["budget_hours"]["badge"]["detail"]
    assert "rounded" not in c["budget_hours"]["badge"]["detail"]
    assert len(calls) <= 1  # at most one computation for all three
    explicit = client.post("/api/plan", json={"budget_hours": 40}).json()
    assert explicit["budget_hours"]["badge"]["detail"] == "planner.budget_hours"


def test_whatif_refuses_a_patch_without_a_fix(client: TestClient) -> None:
    """D-513 through the API: the refusal carries alternatives, and nothing changes."""
    w = client.post(
        "/api/whatif", json={"actions": [{"id": "patch_cve", "target": "PWR-005:CVE-2025-12768"}]}
    ).json()
    (ref,) = w["refusals"]
    assert ref["reason"].startswith("No fix available") and w["delta"]["value"] == 0.0
    ctl = {c["action_id"]: c for c in client.get("/api/assets/PWR-005").json()["controls"]}
    refused = [t for t in ctl["patch_cve"]["targets"] if t["target"].endswith("CVE-2025-12768")]
    assert refused and refused[0]["refused"].startswith("No fix available")


def test_why_chain_on_asset_detail(client: TestClient) -> None:
    """D-517 (P6's D-610): P = p_local x reach, and impact by sector sums to the impact."""
    for aid in ("PWR-003", "PWR-001", "WTR-004"):
        d = client.get(f"/api/assets/{aid}").json()
        p, pl, r = d["P"]["value"], d["trace"]["p_local"]["value"], d["reach"]["value"]
        assert p == pytest.approx(pl * r, rel=1e-9, abs=1e-12)
        parts = [x["impact"]["value"] for x in d["impact_by_sector"]]
        assert sum(parts) == pytest.approx(d["impact"]["value"], rel=1e-9, abs=1e-9)
        assert d["entry_weight"]["badge"]["kind"] == "ASSUMPTION"
        assert d["entry_weight"]["badge"]["detail"].startswith("entry_weight.")
