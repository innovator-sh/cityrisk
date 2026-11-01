"""POST /api/twin (P9-A3): the failover-twin what-if over the API."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from cityrisk.config import load_actions, load_assumptions, load_twin
from engine.state import CityState
from engine.twin import run_twin_whatif

ROOT = Path(__file__).resolve().parents[1]
PLC = "WTR-004"  # the unpatchable Unitronics PLC on demo path 1


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("CITYRISK_CACHE_DIR", str(tmp_path_factory.mktemp("cache")))
        with TestClient(create_app(rate_limit="off")) as c:
            yield c


def test_twin_lowers_risk_and_matches_the_engine(client: TestClient) -> None:
    w = client.post("/api/twin", json={"asset_id": PLC}).json()
    st = CityState.from_dir(ROOT / "data" / "city" / "baseline", load_assumptions())
    r = run_twin_whatif(st, PLC)
    assert (w["before"]["value"], w["after"]["value"], w["delta"]["value"]) == (
        r.before,
        r.after,
        r.delta,
    )
    assert w["delta"]["value"] <= 0 and w["applies"] is True
    assert w["restore_hours_after"]["value"] == load_twin().failover_restore_hours
    assert w["restore_hours_before"]["value"] > w["restore_hours_after"]["value"]


def test_every_number_is_badged(client: TestClient) -> None:
    w = client.post("/api/twin", json={"asset_id": PLC}).json()
    assert w["restore_hours_after"]["badge"] == {
        "kind": "ASSUMPTION",
        "detail": "config/twin.json: failover_restore_hours",
    }
    assert w["effort_hours"]["badge"]["kind"] == "ASSUMPTION"
    assert w["restore_hours_before"]["badge"]["kind"] == "SYNTHETIC"
    assert w["delta"]["badge"]["kind"] == "GRAPH"


def test_unknown_asset_is_404_and_twin_is_not_a_planner_action(client: TestClient) -> None:
    assert client.post("/api/twin", json={"asset_id": "NOPE-999"}).status_code == 404
    assert "failover_twin" not in {a.id for a in load_actions()}
    ids = {a["id"] for a in client.get("/api/actions").json()}
    assert "failover_twin" not in ids


def test_recorded_mock_fixture_covers_every_asset_with_badged_numbers() -> None:
    """web/mock/fixtures/twins.json is what dashboard mock mode serves for POST /api/twin."""
    import json

    table = json.loads((ROOT / "web" / "mock" / "fixtures" / "twins.json").read_text("utf-8"))
    ids = {
        a["asset_id"]
        for a in json.loads((ROOT / "data/city/baseline/assets.json").read_text("utf-8"))
    }
    assert set(table) == ids
    kinds = {"FEED", "MODEL", "GRAPH", "ASSUMPTION", "SYNTHETIC"}
    for row in table.values():
        for key in ("before", "after", "delta", "delta_pct", "restore_hours_after", "effort_hours"):
            assert row[key]["badge"]["kind"] in kinds


def test_lab_route_replays_the_recording_with_badges(client: TestClient) -> None:
    """GET /api/lab (P9-B): the recorded attack raises WTR-004's p, then the window forgets it."""
    w = client.get("/api/lab").json()
    assert w["asset_id"] == "WTR-004"
    assert "scripted attacker" in w["source"] and len(w["sha256"]) == 64
    pts = w["points"]
    p = [x["p"]["value"] for x in pts]
    p_entry = [x["p_entry"]["value"] for x in pts]
    assert p[0] < max(p) and p[-1] == p[0]
    assert all(a <= b + 1e-12 for a, b in zip(p, p_entry, strict=True))  # Reach <= 1
    # the lab chart agrees with the asset sheet at tick 0 (the number the judges see elsewhere)
    sheet = client.get("/api/assets/WTR-004").json()["P"]["value"]
    assert abs(p[0] - sheet) < 1e-9
    assert max(x["city_risk"]["value"] for x in pts) > pts[0]["city_risk"]["value"]
    assert all(x["lr"]["badge"]["kind"] == "ASSUMPTION" for x in pts)
    assert all(x["t_s"]["badge"]["kind"] == "SYNTHETIC" for x in pts)
    assert all(x["p"]["badge"]["kind"] == "GRAPH" for x in pts)
    assert all(x["p_entry"]["badge"]["kind"] == "GRAPH" for x in pts)
    assert w["tick_seconds"]["badge"]["kind"] == "ASSUMPTION"
