"""CityRisk API: app factory, startup precompute and middleware (P4-1, P4-2; research.md §13).

``uvicorn api.main:app`` serves the profile and scenario named by the environment
(``api.settings``). At startup the lifespan builds one ``CityState`` per scenario directory and runs
the P2 engine on it (Monte Carlo, 24 h cascade, exact gateway values, attack paths), so requests
only read results. No network access happens at runtime (research.md §0.2).
"""

from __future__ import annotations

import json
import logging
import math
import sys
import threading
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.telemetry import TelemetryConfig
from limits import parse as parse_limit
from starlette.middleware.gzip import GZipMiddleware

from api.deps import ENGINE_LOCK, ResultStore, SessionStore
from api.dynamics import DynamicsStore
from api.middleware import (
    BodyLimitMiddleware,
    ErrorJSONMiddleware,
    ProvenanceMiddleware,
    RateLimitMiddleware,
)
from api.replay import ReplayManager, load_lr_table
from api.routers import (
    actions,
    assets,
    assumptions,
    cascade,
    city,
    explain,
    graph,
    health,
    lab,
    model_card,
    paths,
    plan,
    replay,
    scenario,
    timeline,
    twin,
    uncertainty,
    whatif,
)
from api.settings import Settings
from cityrisk.config import Assumptions, load_assumptions, load_profile
from engine.timeline import ThreatTimeline

log = logging.getLogger("cityrisk.api")

ROUTERS = (
    health,
    city,
    assets,
    actions,
    graph,
    paths,
    cascade,
    whatif,
    scenario,
    assumptions,
    model_card,
    uncertainty,
    plan,
    timeline,
    replay,
    explain,
    twin,
    lab,
)
RATE_EXEMPT = frozenset({"/api/health"})  # uptime checks are never throttled
GZIP_MIN_BYTES = 1024  # graph and cascade payloads repeat badge text and compress about 10x
EXPOSED_HEADERS = [
    "X-Data-Provenance",
    "X-CityRisk-Profile",
    "X-CityRisk-Seed",
    "X-Request-ID",
    "Retry-After",
]
# FastAPI's built-in OpenTelemetry can add OTLP exporters from environment variables; the API makes
# no network calls at runtime (research.md §0.2), so every part of it is off (defects.md D-408).
TELEMETRY_OFF: TelemetryConfig = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "operation_spans": False,
    "auto_configure": False,
}
DESCRIPTION = (
    "AI-assisted cyber-risk prediction for a **synthetic** city (D3COY 1.0, PS 03). Every number "
    "is a `Number {value, badge}`; the badge says where it came from (FEED, MODEL, GRAPH, "
    "ASSUMPTION, SYNTHETIC). All assets and IPs are synthetic. Not for operational use."
)


def _configure_logging() -> None:
    if not log.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        log.addHandler(handler)
    log.setLevel(logging.INFO)


def _finite(obj: Any) -> Any:
    """Replace NaN/inf with their text so a 422 body can always be encoded (D-507)."""
    if isinstance(obj, float) and not math.isfinite(obj):
        return str(obj)
    if isinstance(obj, dict):
        return {k: _finite(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_finite(v) for v in obj]
    return obj


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    return JSONResponse({"detail": _finite(jsonable_encoder(exc.errors()))}, status_code=422)


def replay_targets(city_dir: Path) -> dict[str, str]:
    """Asset each replay source maps to (``narrative.json`` ``replay_targets``, P1)."""
    path = city_dir / "narrative.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {str(k): str(v) for k, v in data.get("replay_targets", {}).items()}


def _assumptions_for(profile: str) -> Assumptions:
    try:
        load_profile(profile)
    except KeyError as exc:
        raise RuntimeError(str(exc)) from None
    base = load_assumptions()
    if profile == base.profile:
        return base
    return Assumptions.model_validate({**base.model_dump(), "profile": profile})


def create_app(
    profile: str | None = None,
    scenario: str | None = None,
    *,
    rate_limit: str | None = None,
    cors_origins: str | None = None,
) -> FastAPI:
    """Build the app. Arguments override the environment (``api.settings``); tests pass
    ``rate_limit="off"`` (defects.md D-027). Results are computed when the lifespan starts."""
    settings = Settings.from_env(
        profile, scenario, rate_limit=rate_limit, cors_origins=cors_origins
    )
    base = _assumptions_for(settings.profile)
    _configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        t0 = time.perf_counter()
        store = ResultStore(settings.data_dir, base, settings.scenario, settings.result_cache)
        stage_ms = store.load_all()
        dynamics = DynamicsStore(store, settings.cache_dir, settings.result_cache)
        stage_ms[settings.scenario].update(dynamics.warm())  # P5: default plan, cached bands
        t = time.perf_counter()
        lr_table = load_lr_table()  # None with models/UNAVAILABLE: synthetic replay only
        served = store.base[settings.scenario].state
        with ENGINE_LOCK:
            timeline = ThreatTimeline(served, lr_table, settings.timeline_capacity)
        app.state.replays = ReplayManager(
            timeline,
            settings.replay_dir,
            replay_targets(settings.data_dir / settings.scenario),
            lr_table,
            served.seed,
            settings.max_replays,
            settings.timeline_capacity,
        )
        stage_ms[settings.scenario]["timeline_ms"] = 1000 * (time.perf_counter() - t)
        app.state.store = store
        app.state.dynamics = dynamics
        app.state.sessions = SessionStore(settings.session_cap)
        app.state.stage_ms = stage_ms
        app.state.startup_ms = 1000 * (time.perf_counter() - t0)
        app.state.warm_thread = None
        if settings.warm_all:  # deploy: other scenarios' plans ready before a visitor asks
            app.state.warm_thread = threading.Thread(
                target=dynamics.warm_other_plans, name="warm-plans", daemon=True
            )
            app.state.warm_thread.start()
        for name, stages in stage_ms.items():
            log.info(
                "precomputed scenario=%s %s",
                name,
                " ".join(f"{k}={v:.0f}" for k, v in stages.items()),
            )
        log.info(
            "startup profile=%s scenario=%s scenarios=%d startup_ms=%.0f (budget < 40000, D-304)",
            settings.profile,
            settings.scenario,
            len(stage_ms),
            app.state.startup_ms,
        )
        yield
        await app.state.replays.shutdown()

    app = FastAPI(
        title="CityRisk API",
        version=health.app_version(),
        description=DESCRIPTION,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
        telemetry=TELEMETRY_OFF,
    )
    app.state.settings = settings
    app.add_exception_handler(RequestValidationError, _validation_error)
    for module in ROUTERS:
        app.include_router(module.router, prefix="/api")
    if settings.web_dir is not None:  # one-container deploy: the dashboard on the same origin
        app.mount("/", StaticFiles(directory=settings.web_dir, html=True), name="web")

    # Added innermost first. Outermost to innermost: provenance headers, CORS, gzip, rate limit,
    # body limit, JSON 500s (inside CORS so the UI can read them, D-414).
    app.add_middleware(ErrorJSONMiddleware)
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_body_bytes)
    if settings.rate_limit is not None:
        parse_limit(settings.rate_limit)  # middleware is built lazily: fail at startup instead
        app.add_middleware(RateLimitMiddleware, rate=settings.rate_limit, exempt=RATE_EXEMPT)
    app.add_middleware(GZipMiddleware, minimum_size=GZIP_MIN_BYTES)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "X-Request-ID"],
        expose_headers=EXPOSED_HEADERS,
    )
    app.add_middleware(ProvenanceMiddleware, profile=settings.profile, seed=base.seed)
    return app


app = create_app()
