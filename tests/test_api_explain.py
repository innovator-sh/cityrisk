"""P7-7: /explain, /compliance and /report/incident-draft over the running app (phase 7 tests;
research.md §13, §15). The badge walker and route coverage live in tests/test_api_smoke.py."""

from __future__ import annotations

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from api import schemas
from api.main import create_app
from cityrisk.config import load_controls
from engine.explain import Facts, build_facts, mask_ids, tokens
from engine.timeline import TimelinePoint
from llm import provider
from llm.render import render_template
from llm.validator import validate

pytestmark = pytest.mark.smoke

ROOT = Path(__file__).resolve().parents[1]
NARRATIVE, DECOY = "WTR-004", "ITS-001"


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("CITYRISK_CACHE_DIR", str(tmp_path_factory.mktemp("cityrisk_cache")))
        mp.delenv("CITYRISK_LLM", raising=False)
        with TestClient(create_app(rate_limit="off")) as c:
            yield c


def _facts(client: TestClient, aid: str) -> Facts:
    """The same facts the route builds, from the app's own results (no band cached)."""
    store = client.app.state.store  # type: ignore[attr-defined]
    res = store.results(store.default, {})
    return build_facts(
        res.state, res.risk, res.gateway, res.urgency, res.confidence, aid, res.paths(aid)
    )


def _texts(body: dict[str, Any]) -> list[str]:
    return [body["summary"], *body["why"], body["fix"]]


@pytest.mark.parametrize("aid", [NARRATIVE, DECOY])
def test_explain_numbers_grounded(client: TestClient, aid: str) -> None:
    """Every number and identifier in /explain is one the facts print (§15; D-705)."""
    body = client.get(f"/api/explain/{aid}").json()
    schemas.ExplainOut.model_validate(body)
    f = _facts(client, aid)
    for text in _texts(body):
        assert tokens(text) <= f.numbers, (text, tokens(text) - f.numbers)
        assert set(mask_ids(text)[1]) <= f.ids, text
    assert body["sources"]["g"]["kind"] == "GRAPH" and body["sources"]["p"]["kind"] == "GRAPH"


def test_explain_template_when_llm_off(client: TestClient) -> None:
    body = client.get(f"/api/explain/{NARRATIVE}").json()
    assert body["grounding"] == {"stripped": 0, "template_used": True}
    expected = render_template(_facts(client, NARRATIVE))
    assert {k: body[k] for k in ("summary", "why", "fix")} == {
        k: expected[k] for k in ("summary", "why", "fix")
    }


def test_explain_serves_a_validated_llm_brief(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With an LLM on (faked), a grounded reply is served and marked as not the template."""
    aid = "PWR-002"
    f = _facts(client, aid)
    t = f.text
    reply = {
        "summary": f"{aid} ranks {t['rank']} of {t['count']}; act {t['urgency']}.",
        "why": [f"It sits in {t['zone']}.", f"Confidence {t['confidence']}.", "It is a jump host."],
        "fix": f"Best next step: {t['fix']['action']} ({t['fix']['hours']} h of work).",
    }
    calls: list[Any] = []
    monkeypatch.setattr(provider, "generate", lambda ctx: calls.append(ctx) or reply)
    body = client.get(f"/api/explain/{aid}").json()
    assert body["grounding"] == {"stripped": 0, "template_used": False}
    assert body["summary"] == reply["summary"]
    assert client.get(f"/api/explain/{aid}").json() == body and len(calls) == 1  # kept


def test_explain_shows_a_cached_band(client: TestClient) -> None:
    """Once /uncertainty has computed the band, the brief quotes P10 and P90 (P7-1)."""
    assert client.get("/api/uncertainty").status_code == 200
    body = client.get("/api/explain/PWR-001").json()
    assert "(uncertainty run: P10 " in body["summary"] and "P90" in body["summary"]
    assert "p_band" in body["sources"]
    store = client.app.state.store  # type: ignore[attr-defined]
    res = store.results(store.default, {})
    facts = next(v for k, v in res._explain.items() if k.startswith("facts|PWR-001|2"))
    text = {k: body[k] for k in ("summary", "why", "fix")}
    assert validate(text, facts.numbers, facts.ids) == (text, 0)  # D-710


def test_concurrent_first_requests_build_the_facts_once(client: TestClient) -> None:
    """The memo is checked again under the lock and the brief is keyed by a string (review)."""
    aid = "TEL-002"
    urls = [f"/api/explain/{aid}", f"/api/report/incident-draft/{aid}"] * 4
    with ThreadPoolExecutor(max_workers=8) as pool:
        bodies = list(pool.map(lambda u: client.get(u).json(), urls))
    assert all(b == bodies[0] for b in bodies[0::2]) and all(b == bodies[1] for b in bodies[1::2])
    store = client.app.state.store  # type: ignore[attr-defined]
    memo = store.results(store.default, {})._explain
    assert len([k for k in memo if k.startswith(f"facts|{aid}|")]) == 1
    assert all(k.startswith(("facts|", "brief|facts|")) for k in memo)


def test_compliance_route_only_from_config(client: TestClient) -> None:
    raw = json.loads((ROOT / "config" / "controls.json").read_text(encoding="utf-8"))
    known = {(r["ref"], r["url"]) for rs in raw["actions"].values() for r in rs}
    t = raw["topics"]
    known |= {(r["ref"], r["url"]) for r in t["asset_inventory"] + t["vendor"]}
    known |= {(r["ref"], r["url"]) for r in t["incident_draft"]["refs"]}
    for aid in (NARRATIVE, DECOY, "PWR-003"):
        body = client.get(f"/api/compliance/{aid}").json()
        schemas.ComplianceOut.model_validate(body)
        refs = [r for g in body["groups"] for r in g["refs"]]
        assert refs and {(r["ref"], r["url"]) for r in refs} <= known
        assert all(r["tag"] is None for r in refs)  # every ref is verified today
    power = client.get("/api/compliance/PWR-003").json()
    assert "incident_draft" in {g["key"] for g in power["groups"]}


def test_incident_draft_fields_from_config(client: TestClient) -> None:
    cfg = load_controls().topics.incident_draft
    body = client.get(f"/api/report/incident-draft/{NARRATIVE}").json()
    schemas.IncidentDraftOut.model_validate(body)
    assert list(body["fields"]) == cfg.fields
    clock = body["clock"]
    assert clock["reporting_window_hours"]["value"] == cfg.reporting_window_hours
    assert clock["reporting_window_hours"]["badge"] == {
        "kind": "ASSUMPTION",
        "detail": "config/controls.json: topics.incident_draft.reporting_window_hours",
    }
    assert clock["sabotage_window_hours"] is None and clock["elapsed"] is None
    assert body["footer"] == "Not legal advice."
    assert body["fields"]["first_observed"] is None  # no replay has run
    power = client.get("/api/report/incident-draft/PWR-003").json()
    assert power["clock"]["sabotage_window_hours"]["value"] == cfg.sabotage_window_hours


def test_first_observed_comes_from_the_timeline(client: TestClient) -> None:
    """D-706: the first attack-labelled point for the asset in the timeline buffer."""
    tl = client.app.state.replays.timeline  # type: ignore[attr-defined]
    points = [
        TimelinePoint(
            "2021-07-07T10:00:00", "PWR-004", 0.1, 1.0, 0.1, 0.1, 1.0, "baseline", 0, "s"
        ),
        TimelinePoint(
            "2021-07-07T10:00:01", "PWR-004", 0.9, 9.0, 0.1, 0.5, 1.0, "baseline", 1, "s"
        ),
        TimelinePoint(
            "2021-07-07T10:00:02", "PWR-004", 0.9, 9.0, 0.1, 0.5, 1.0, "baseline", 1, "s"
        ),
    ]
    tl.points.extend(points)
    try:
        body = client.get("/api/report/incident-draft/PWR-004").json()
        assert body["fields"]["first_observed"] == "2021-07-07T10:00:01"
    finally:
        for _ in points:
            tl.points.pop()


@pytest.mark.parametrize(
    "url", ["/api/explain/NOPE-001", "/api/compliance/NOPE-001", "/api/report/incident-draft/NOPE"]
)
def test_unknown_asset_is_404(client: TestClient, url: str) -> None:
    assert client.get(url).status_code == 404
