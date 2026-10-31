"""P4-2: CORS, rate limit, provenance headers, request IDs, logging; startup guards (smoke)."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from api.main import create_app

pytestmark = pytest.mark.smoke

HEADERS = {"x-data-provenance": "synthetic", "x-cityrisk-profile": "demo", "x-cityrisk-seed": "42"}
UI = "http://localhost:5173"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(create_app(rate_limit="off")) as c:
        yield c


def _has_provenance(r: object) -> bool:
    h = r.headers  # type: ignore[attr-defined]
    return all(h.get(k) == v for k, v in HEADERS.items()) and bool(h.get("x-request-id"))


@pytest.mark.parametrize(
    ("method", "url", "status"),
    [
        ("GET", "/api/city", 200),
        ("GET", "/api/assets/NOPE-001", 404),
        ("GET", "/api/assets?limit=0", 422),
        ("POST", "/api/whatif", 422),
        ("DELETE", "/api/city", 405),
        ("GET", "/nope", 404),
    ],
)
def test_provenance_headers_on_every_response(
    client: TestClient, method: str, url: str, status: int
) -> None:
    r = client.request(method, url)
    assert r.status_code == status and _has_provenance(r)


def test_request_id_is_echoed_or_generated(client: TestClient) -> None:
    assert (
        client.get("/api/health", headers={"X-Request-ID": "abc-123"}).headers["x-request-id"]
        == "abc-123"
    )
    generated = client.get("/api/health", headers={"X-Request-ID": "bad id\x7f<script>"})
    assert generated.headers["x-request-id"] != "bad id\x7f<script>"
    assert len(generated.headers["x-request-id"]) == 32


def test_cors_allow_list(client: TestClient) -> None:
    ok = client.get("/api/city", headers={"Origin": UI})
    assert ok.headers["access-control-allow-origin"] == UI
    assert ok.headers["access-control-allow-credentials"] == "true"
    assert "x-data-provenance" in ok.headers["access-control-expose-headers"].lower()
    evil = client.get("/api/city", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in evil.headers
    pre = client.options(
        "/api/whatif", headers={"Origin": UI, "Access-Control-Request-Method": "POST"}
    )
    assert pre.status_code == 200 and _has_provenance(pre)
    bad = client.options(
        "/api/whatif",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert bad.status_code == 400


def test_cors_origins_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CITYRISK_CORS_ORIGINS", "https://a.example, https://b.example/")
    app = create_app(rate_limit="off")
    assert app.state.settings.cors_origins == ("https://a.example", "https://b.example")
    monkeypatch.setenv("CITYRISK_CORS_ORIGINS", "*")
    with pytest.raises(ValueError, match="explicitly"):
        create_app(rate_limit="off")


def test_rate_limit() -> None:
    """The default (300/minute, D-516) is env-driven; a low limit proves 429s happen (D-027)."""
    with TestClient(create_app(rate_limit="3/minute")) as c:
        codes = [c.get("/api/city").status_code for _ in range(4)]
        assert codes == [200, 200, 200, 429]
        limited = c.get("/api/assets")  # one budget per client across all routes
        assert limited.status_code == 429 and _has_provenance(limited)
        assert int(limited.headers["retry-after"]) >= 1
        ui = c.get("/api/city", headers={"Origin": UI})  # the UI can read Retry-After (D-414)
        assert "retry-after" in ui.headers["access-control-expose-headers"].lower()
        assert all(c.get("/api/health").status_code == 200 for _ in range(5))  # exempt


def test_rate_limit_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    from api.middleware import RateLimitMiddleware

    def limiters(app: object) -> list[object]:
        return [m for m in app.user_middleware if m.cls is RateLimitMiddleware]  # type: ignore[attr-defined]

    monkeypatch.setenv("CITYRISK_RATE_LIMIT", "off")
    app = create_app()
    assert app.state.settings.rate_limit is None and not limiters(app)
    monkeypatch.delenv("CITYRISK_RATE_LIMIT")
    app = create_app()
    assert app.state.settings.rate_limit == "300/minute" and len(limiters(app)) == 1
    with pytest.raises(ValueError):
        create_app(rate_limit="banana")


def test_no_request_body_or_query_is_logged(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    marker = "MARKER-7f3a"
    with caplog.at_level(logging.INFO, logger="cityrisk.api"):
        client.post(
            "/api/whatif",
            json={"actions": [{"id": "segment", "target": marker}]},
            headers={"X-Request-ID": "req-log-1"},
        )
        client.get(f"/api/assets?sector=water&marker={marker}")
        client.put("/api/assumptions", json={"mfa_factor": 0.15}, headers={"X-Request-ID": "q"})
    text = caplog.text
    assert "request_id=req-log-1" in text and "path=/api/whatif" in text
    assert marker not in text and "0.15" not in text and "sector=water" not in text


def test_fastapi_telemetry_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """D-408: env vars must not be able to switch FastAPI's OpenTelemetry export on."""
    monkeypatch.setenv("FASTAPI_OTEL_AUTO_CONFIGURE", "true")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://collector.example:4318")
    app = create_app(rate_limit="off")
    cfg = app._telemetry  # type: ignore[attr-defined]
    assert not any(
        cfg[k] for k in ("tracing", "metrics", "logs", "operation_spans", "auto_configure")
    )
    assert not app._native_telemetry.enabled()  # type: ignore[attr-defined]


def test_concurrent_whatifs_match_serial(client: TestClient) -> None:
    """D-404: engine calls are serialised, so concurrent requests give the serial answers."""
    bodies = [
        {"actions": [{"id": a, "target": "PWR-002->WTR-002"}]}
        for a in ("segment", "enable_mfa", "monitor", "unidirectional_gateway")
    ]
    bodies += [
        {"actions": [{"id": "backup_upgrade", "target": t["target"]}]}
        for c in client.get("/api/assets/HLT-008").json()["controls"]
        if c["action_id"] == "backup_upgrade"
        for t in c["targets"]
    ]
    serial = [client.post("/api/whatif", json=b).json() for b in bodies]
    with ThreadPoolExecutor(max_workers=8) as pool:
        for _ in range(3):
            parallel = list(pool.map(lambda b: client.post("/api/whatif", json=b).json(), bodies))
            assert parallel == serial


# ---- startup guards ----------------------------------------------------------------------------


def test_profile_must_match_the_data() -> None:
    with (
        pytest.raises(RuntimeError, match="expects 600"),
        TestClient(create_app(profile="city", rate_limit="off")),
    ):
        pass


def test_unknown_profile_fails_clearly() -> None:
    with pytest.raises(RuntimeError, match="unknown profile"):
        create_app(profile="nope", rate_limit="off")


def test_missing_scenario_directory_fails_clearly() -> None:
    with (
        pytest.raises(RuntimeError, match="make seed SCENARIO=nope"),
        TestClient(create_app(scenario="nope", rate_limit="off")),
    ):
        pass


def test_log_lines_cannot_be_forged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    """D-413: an encoded newline in the path stays encoded in the access line."""
    from api.middleware import _REQUEST_ID

    forged = "/api/cascade/PWR-003%0a2026-10-31 INFO cityrisk.api request_id=FORGED status=200"
    with caplog.at_level(logging.INFO, logger="cityrisk.api"):
        assert client.get(forged).status_code == 404
    lines = [r.getMessage() for r in caplog.records if "PWR-003" in r.getMessage()]
    assert lines and all("\n" not in m for m in lines) and "%0a" in lines[0]
    assert _REQUEST_ID.fullmatch("abc\n") is None


def test_500_is_readable_by_the_ui() -> None:
    """D-414: an unhandled error answers JSON with the request ID, inside the CORS layer."""
    app = create_app(rate_limit="off")

    def boom() -> None:
        raise RuntimeError("boom")

    app.add_api_route("/api/_boom", boom)
    c = TestClient(app, raise_server_exceptions=False)  # no lifespan needed for this route
    r = c.get("/api/_boom", headers={"Origin": UI, "X-Request-ID": "err-1"})
    assert r.status_code == 500 and r.json() == {"detail": "internal error", "request_id": "err-1"}
    assert r.headers["access-control-allow-origin"] == UI and _has_provenance(r)
    assert "boom" not in r.text


def test_body_limit(client: TestClient) -> None:
    big = {"actions": [{"id": "segment", "target": "x" * 20}] * 1000}  # about 55 KB: under 64 KiB
    huge = {"actions": [{"id": "segment", "target": "x" * 20}] * 2000}  # about 110 KB: over
    assert client.post("/api/whatif", json=big).status_code == 422  # parsed, then rejected
    r = client.post("/api/whatif", json=huge)
    assert r.status_code == 413 and _has_provenance(r)
    assert client.post(
        "/api/whatif", json={"actions": [{"id": "segment", "target": "PWR-002->WTR-002"}]}
    ).is_success


def test_cookie_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CITYRISK_COOKIE_SECURE", "1")
    monkeypatch.setenv("CITYRISK_COOKIE_SAMESITE", "none")
    s = create_app(rate_limit="off").state.settings
    assert (s.cookie_secure, s.cookie_samesite) == (True, "none")
    monkeypatch.setenv("CITYRISK_COOKIE_SECURE", "0")
    with pytest.raises(ValueError, match="needs CITYRISK_COOKIE_SECURE=1"):
        create_app(rate_limit="off")
    monkeypatch.setenv("CITYRISK_COOKIE_SAMESITE", "sometimes")
    with pytest.raises(ValueError):
        create_app(rate_limit="off")
