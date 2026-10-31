"""P5-5: /timeline and /replay/* (smoke). Replays read the contract stub, never repo data."""

from __future__ import annotations

import json
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from api.main import create_app

pytestmark = pytest.mark.smoke

ROOT = Path(__file__).resolve().parents[1]
STUB_REPLAY = ROOT / "tests" / "fixtures" / "ml_stub" / "data" / "city" / "replay"


@pytest.fixture(scope="module")
def env(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("CITYRISK_REPLAY_DIR", str(STUB_REPLAY))
        mp.setenv("CITYRISK_CACHE_DIR", str(tmp_path_factory.mktemp("cache")))
        yield


@pytest.fixture(scope="module")
def client(env: None) -> Iterator[TestClient]:
    with TestClient(create_app(rate_limit="off")) as c:
        yield c


def _wait_points(c: TestClient, replay_id: str, n: int, timeout: float = 20.0) -> dict[str, Any]:
    t = time.perf_counter()
    while time.perf_counter() - t < timeout:
        tl = c.get("/api/timeline").json()
        run = next((r for r in tl["replays"] if r["replay_id"] == replay_id), None)
        if run and (run["count"] >= n or run["done"]):
            return tl
        time.sleep(0.05)
    raise AssertionError(f"replay {replay_id} produced fewer than {n} points in {timeout} s")


def test_sources_list_the_files_and_targets(client: TestClient) -> None:
    s = client.get("/api/replay/sources").json()
    assert s["hai"] and s["msu"] and s["synthetic"] == ["sine"]
    assert s["targets"] == {"hai": "WTR-009", "msu": "PWR-015"}


def test_replay_feeds_the_timeline(client: TestClient) -> None:
    r = client.post("/api/replay/start", json={"source": "hai", "file": "test4", "speed": 1000})
    assert r.status_code == 200, r.text
    rid = r.json()["replay_id"]
    assert r.json()["asset_id"] == "WTR-009"
    tl = _wait_points(client, rid, 5)
    pts = [p for p in tl["points"] if p["asset_id"] == "WTR-009"]
    assert len(pts) >= 5 and tl["kev_markers"]
    for p in pts:
        assert p["score"]["badge"]["kind"] == "SYNTHETIC"  # the stub is labelled synthetic
        assert p["p_after"]["badge"]["kind"] == "GRAPH" and p["threat_level"] in (
            "baseline",
            "elevated",
            "high",
        )
    since = client.get("/api/timeline", params={"since_ts": pts[2]["ts"]}).json()["points"]
    assert all(p["ts"] != pts[2]["ts"] for p in since)
    stop = client.post("/api/replay/stop", json={"replay_id": rid}).json()
    assert stop == {"replay_id": rid, "stopped": True}


def test_city_threat_level_is_live(client: TestClient) -> None:
    assert client.get("/api/city").json()["threat_level"] in ("baseline", "elevated", "high")
    assert client.get("/api/city?scenario=iot_botnet").json()["threat_level"] == "baseline"


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"source": "nope", "speed": 50}, 422),
        ({"source": "hai", "file": "nope", "speed": 50}, 404),
        ({"source": "hai", "file": "../../etc/passwd", "speed": 50}, 422),
        ({"source": "hai", "speed": 0}, 422),
        ({"source": "hai", "speed": 0.5}, 422),  # speed >= 1 (D-523)
        ({"source": "hai", "speed": 5000}, 422),
    ],
)
def test_replay_start_rejects_bad_requests(
    client: TestClient, body: dict[str, Any], status: int
) -> None:
    assert client.post("/api/replay/start", json=body).status_code == status


def test_unknown_replay_ids_are_404(client: TestClient) -> None:
    assert client.get("/api/replay/stream", params={"replay_id": "nope"}).status_code == 404
    assert client.post("/api/replay/stop", json={"replay_id": "nope"}).status_code == 404


def test_timeline_numbers_are_badged(client: TestClient) -> None:
    from test_api_smoke import bare_numbers

    rid = client.post("/api/replay/start", json={"source": "synthetic", "speed": 1000}).json()[
        "replay_id"
    ]
    tl = _wait_points(client, rid, 3)
    client.post("/api/replay/stop", json={"replay_id": rid})
    assert not bare_numbers(tl)
    assert not bare_numbers(client.get("/api/replay/sources").json())


# ---- real streaming over HTTP (uvicorn), as the browser's EventSource sees it ------------------


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def server(env: None) -> Iterator[str]:
    port = _free_port()
    config = uvicorn.Config(
        create_app(rate_limit="off"),
        host="127.0.0.1",
        port=port,
        log_level="warning",
        lifespan="on",
        timeout_graceful_shutdown=2,  # as make run: open streams cannot block a stop (D-522)
    )
    srv = uvicorn.Server(config)
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    deadline = time.perf_counter() + 60
    while time.perf_counter() < deadline:
        try:
            if httpx.get(f"{base}/api/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.2)
    yield base
    srv.should_exit = True
    thread.join(timeout=10)


def test_sse_stream(server: str) -> None:
    """phase_5 test list: /replay/stream yields >= 3 events within 2 s at speed=50."""
    rid = httpx.post(
        f"{server}/api/replay/start", json={"source": "hai", "file": "test4", "speed": 50}
    ).json()["replay_id"]
    events: list[dict[str, Any]] = []
    t = time.perf_counter()
    with httpx.stream(
        "GET", f"{server}/api/replay/stream", params={"replay_id": rid}, timeout=10
    ) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        assert r.headers["x-data-provenance"] == "synthetic"
        for line in r.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
            if len(events) >= 3:
                break
    elapsed = time.perf_counter() - t
    httpx.post(f"{server}/api/replay/stop", json={"replay_id": rid})
    assert len(events) >= 3 and elapsed < 2.0, elapsed
    assert {"ts", "score", "lr", "p_before", "p_after", "city_risk", "threat_level"} <= set(
        events[0]
    )


def test_late_subscriber_gets_the_whole_run_then_end(server: str) -> None:
    """A subscriber connecting after the replay finished gets every buffered point, then
    `event: end` whose count matches (D-526)."""
    rid = httpx.post(
        f"{server}/api/replay/start", json={"source": "synthetic", "speed": 1000}
    ).json()["replay_id"]
    deadline = time.perf_counter() + 30
    while time.perf_counter() < deadline:
        runs = httpx.get(f"{server}/api/timeline").json()["replays"]
        if next(r for r in runs if r["replay_id"] == rid)["done"]:
            break
        time.sleep(0.1)
    with httpx.stream(
        "GET", f"{server}/api/replay/stream", params={"replay_id": rid}, timeout=10
    ) as r:
        lines = list(r.iter_lines())
    data = [ln for ln in lines if ln.startswith('data: {"ts"')]
    end = json.loads(lines[lines.index("event: end") + 1][6:])
    assert end["count"] == len(data) > 0 and end["error"] is None


def test_models_unavailable_still_streams_synthetic(
    env: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """phase_5 acceptance: with models/UNAVAILABLE the app starts and replays stay SYNTHETIC."""
    from api import replay

    marker = tmp_path / "UNAVAILABLE"
    marker.write_text("drop withdrawn for this test")
    monkeypatch.setattr(replay, "UNAVAILABLE", marker)
    with TestClient(create_app(rate_limit="off")) as c:
        assert c.app.state.replays.lr_table is None  # type: ignore[attr-defined]
        rid = c.post("/api/replay/start", json={"source": "synthetic", "speed": 1000}).json()[
            "replay_id"
        ]
        tl = _wait_points(c, rid, 3)
        assert all(p["score"]["badge"]["kind"] == "SYNTHETIC" for p in tl["points"])
        assert all(p["lr"]["value"] == 1.0 for p in tl["points"])  # no table: neutral evidence
        c.post("/api/replay/stop", json={"replay_id": rid})


def test_models_unavailable_falls_back_and_hides_model_badges(
    env: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """D-524: asking for a real source with the drop withdrawn plays the synthetic stream on
    that source's asset; no MODEL badge appears and /health lists no model."""
    from api import replay

    marker = tmp_path / "UNAVAILABLE"
    marker.write_text("drop withdrawn for this test")
    monkeypatch.setattr(replay, "UNAVAILABLE", marker)
    with TestClient(create_app(rate_limit="off")) as c:
        assert c.get("/api/health").json()["models_loaded"] == []
        r = c.post("/api/replay/start", json={"source": "msu", "speed": 1000}).json()
        assert (r["source"], r["asset_id"]) == ("synthetic", "PWR-015") and r["fallback"]
        tl = _wait_points(c, r["replay_id"], 3)
        kinds = {p[k]["badge"]["kind"] for p in tl["points"] for k in ("score", "lr")}
        assert kinds == {"SYNTHETIC"}
        c.post("/api/replay/stop", json={"replay_id": r["replay_id"]})


# ---- gate-review additions (D-522..D-526) ------------------------------------------------------


def test_missing_files_fall_back_to_synthetic(tmp_path: Path) -> None:
    """D-524 (P5-1): with no replay files, the default replay still runs, honestly synthetic."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("CITYRISK_REPLAY_DIR", str(tmp_path))  # empty: like any clone or the deploy
        mp.setenv("CITYRISK_CACHE_DIR", str(tmp_path / "cache"))
        with TestClient(create_app(rate_limit="off")) as c:
            r = c.post("/api/replay/start", json={"source": "hai", "speed": 1000})
            assert r.status_code == 200
            body = r.json()
            assert (body["source"], body["asset_id"]) == ("synthetic", "WTR-009")
            assert "make replay-data" in body["fallback"]
            explicit = c.post(
                "/api/replay/start", json={"source": "hai", "file": "test4", "speed": 1000}
            )
            assert explicit.status_code in (404, 409)  # a named file must exist
            assert str(tmp_path) not in explicit.text  # no server path in the message (D-523)
            c.post("/api/replay/stop", json={"replay_id": body["replay_id"]})


def test_second_replay_on_a_busy_asset_is_409(client: TestClient) -> None:
    first = client.post("/api/replay/start", json={"source": "hai", "speed": 1}).json()
    second = client.post("/api/replay/start", json={"source": "hai", "speed": 1})
    assert second.status_code == 409 and "WTR-009" in second.text
    client.post("/api/replay/stop", json={"replay_id": first["replay_id"]})


def test_replay_end_clears_evidence(client: TestClient) -> None:
    rid = client.post("/api/replay/start", json={"source": "synthetic", "speed": 1000}).json()[
        "replay_id"
    ]
    _wait_points(client, rid, 10)
    client.post("/api/replay/stop", json={"replay_id": rid})
    deadline = time.perf_counter() + 10
    tl = client.app.state.replays.timeline  # type: ignore[attr-defined]
    while time.perf_counter() < deadline and (tl.priors or tl.recent):
        time.sleep(0.05)
    assert tl.priors == {} and tl.recent == {} and tl.level == "baseline"


def test_finished_replays_are_pruned(client: TestClient) -> None:
    replays = client.app.state.replays  # type: ignore[attr-defined]
    for _ in range(3 * replays.max_active):
        rid = client.post("/api/replay/start", json={"source": "synthetic", "speed": 1000}).json()[
            "replay_id"
        ]
        client.post("/api/replay/stop", json={"replay_id": rid})
        deadline = time.perf_counter() + 10
        while time.perf_counter() < deadline and not replays.runs[rid].done:
            time.sleep(0.02)
    client.post("/api/replay/start", json={"source": "synthetic", "speed": 1000})
    assert len(replays.runs) <= replays.keep_finished + replays.max_active


def test_non_finite_scores_are_rejected(tmp_path: Path) -> None:
    import pandas as pd

    frame = pd.read_parquet(STUB_REPLAY / "hai_test4.parquet")
    frame.loc[3, "score"] = float("inf")
    frame.to_parquet(tmp_path / "hai_bad.parquet")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("CITYRISK_REPLAY_DIR", str(tmp_path))
        mp.setenv("CITYRISK_CACHE_DIR", str(tmp_path / "cache"))
        with TestClient(create_app(rate_limit="off")) as c:
            r = c.post("/api/replay/start", json={"source": "hai", "file": "bad", "speed": 50})
            assert r.status_code == 422 and "non-finite" in r.text


def test_city_threat_level_uses_session_thresholds(client: TestClient) -> None:
    """D-525: a session's threat_level_ratios apply to the live ratio in /city."""
    from api.deps import ENGINE_LOCK

    replays = client.app.state.replays  # type: ignore[attr-defined]
    tl = replays.timeline
    deadline = time.perf_counter() + 15  # earlier tests' replays must finish their cleanup first
    while time.perf_counter() < deadline and replays.active():
        time.sleep(0.05)
    assert not replays.active()
    with ENGINE_LOCK:
        saved = tl.city_risk
        tl.city_risk = tl.baseline * 1.05  # as if evidence had lifted city risk 5 %
    try:
        assert client.get("/api/city").json()["threat_level"] == "baseline"  # 1.05 < 1.1
        session = TestClient(client.app)
        session.put("/api/assumptions", json={"threat_level_ratios.elevated": 1.02})
        assert session.get("/api/city").json()["threat_level"] == "elevated"
    finally:
        with ENGINE_LOCK:
            tl.city_risk = saved


def test_server_stops_while_streaming(tmp_path: Path) -> None:
    """D-522: an open EventSource cannot keep the server from stopping (make run's
    --timeout-graceful-shutdown); before the fix it hung until a second Ctrl-C."""
    import os
    import signal
    import subprocess
    import sys

    port = _free_port()
    env = {
        **os.environ,
        "CITYRISK_REPLAY_DIR": str(STUB_REPLAY),
        "CITYRISK_CACHE_DIR": str(tmp_path),
        "CITYRISK_RATE_LIMIT": "off",
    }
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "api.main:app",
            "--port",
            str(port),
            "--timeout-graceful-shutdown",
            "2",
            "--log-level",
            "warning",
        ],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.perf_counter() + 60
        while time.perf_counter() < deadline:
            try:
                if httpx.get(f"{base}/api/health", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.2)
        rid = httpx.post(f"{base}/api/replay/start", json={"source": "hai", "speed": 1}).json()[
            "replay_id"
        ]

        def listen() -> None:
            try:
                with httpx.stream(
                    "GET", f"{base}/api/replay/stream", params={"replay_id": rid}, timeout=30
                ) as r:
                    for _ in r.iter_lines():
                        pass
            except httpx.HTTPError:
                pass

        threading.Thread(target=listen, daemon=True).start()
        time.sleep(1.0)  # the stream is open and waiting for the next slow tick
        t = time.perf_counter()
        proc.send_signal(signal.SIGINT)
        proc.wait(timeout=15)
        assert time.perf_counter() - t < 10
    finally:
        if proc.poll() is None:
            proc.kill()
