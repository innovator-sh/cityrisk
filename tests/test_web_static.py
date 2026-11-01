"""P8-2: one container serves the dashboard and the API (D-801).

With ``CITYRISK_WEB_DIR`` set, the API serves the built dashboard (``web/dist``) at ``/`` on the
same origin, so the browser needs no CORS and the deploy exposes a single port. Without it the
API serves only ``/api`` (the default for ``make run`` and every other test).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import create_app

INDEX = "<!doctype html><title>CityRisk</title><div id=root></div>"


@pytest.fixture()
def web_dir(tmp_path: Path) -> Path:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(INDEX, encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    return tmp_path


def test_dashboard_served_on_the_same_origin(
    web_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CITYRISK_WEB_DIR", str(web_dir))
    with TestClient(create_app(rate_limit="off")) as c:
        page = c.get("/")
        assert page.status_code == 200 and "CityRisk" in page.text
        assert page.headers["content-type"].startswith("text/html")
        assert c.get("/assets/app.js").status_code == 200
        health = c.get("/api/health")  # the API keeps its routes under the mount
        assert health.status_code == 200 and health.json()["status"] == "ok"
        assert c.get("/api/docs").status_code == 200
        assert c.get("/api/city").json()["city_risk"]["badge"]["kind"]


def test_no_dashboard_without_the_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CITYRISK_WEB_DIR", raising=False)
    with TestClient(create_app(rate_limit="off")) as c:
        assert c.get("/").status_code == 404
        assert c.get("/api/health").status_code == 200


def test_missing_web_dir_fails_at_startup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CITYRISK_WEB_DIR", str(tmp_path / "nope"))
    with pytest.raises(ValueError, match="CITYRISK_WEB_DIR"):
        create_app(rate_limit="off")


def test_warm_all_pins_every_scenario_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    """D-514 follow-up (P8): with CITYRISK_WARM_ALL=1 the default plan of every scenario is
    computed in the background after startup, so the first visitor to another scenario does not
    wait for it (or block the engine for everyone else)."""
    monkeypatch.setenv("CITYRISK_WARM_ALL", "1")
    with TestClient(create_app(rate_limit="off")) as c:
        thread = c.app.state.warm_thread  # type: ignore[attr-defined]
        thread.join(timeout=180)
        assert not thread.is_alive()
        store = c.app.state.dynamics  # type: ignore[attr-defined]
        assert len(store._pinned_plans) == len(c.app.state.store.scenarios)  # type: ignore[attr-defined]
        r = c.post("/api/plan", json={"budget_hours": 40, "scenario": "vendor_compromise"})
        assert r.status_code == 200


def test_no_background_warm_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CITYRISK_WARM_ALL", raising=False)
    with TestClient(create_app(rate_limit="off")) as c:
        assert c.app.state.warm_thread is None  # type: ignore[attr-defined]
