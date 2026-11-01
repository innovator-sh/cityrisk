"""GET /api/health: liveness plus what this process is serving (P4-4)."""

from __future__ import annotations

import hashlib
import json
import tomllib
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as pkg_version
from pathlib import Path

from fastapi import APIRouter, Request

from api.schemas import FeedOut, HealthOut
from cityrisk.models import SCHEMA_VERSION
from engine.provenance import MANIFEST, METRICS

router = APIRouter(tags=["health"])


PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"


def app_version() -> str:
    """The installed package version, else pyproject.toml's (a source checkout run without
    `pip install`, as on the Gradio Space, D-802), else a marker."""
    try:
        return pkg_version("cityrisk")
    except PackageNotFoundError:
        try:
            return str(tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["version"])
        except (OSError, KeyError, tomllib.TOMLDecodeError):
            return "0.0.0+unknown"


def models_loaded() -> list[str]:
    """Models in models/metrics.json whose gate passed (none before the ML drop)."""
    from api.replay import UNAVAILABLE

    if not METRICS.exists() or UNAVAILABLE.exists():
        return []
    data = json.loads(METRICS.read_text(encoding="utf-8"))
    return sorted(k for k, v in data.items() if isinstance(v, dict) and v.get("gate_passed"))


@router.get("/health", response_model=HealthOut)
async def health(request: Request) -> HealthOut:
    """async: answered on the event loop, never queued behind engine work (D-412)."""
    store = request.app.state.store
    settings = request.app.state.settings
    raw = MANIFEST.read_bytes()
    feeds = json.loads(raw).get("feeds", {})
    base = store.base[store.default]
    return HealthOut(
        status="ok",
        version=app_version(),
        schema_version=SCHEMA_VERSION,
        profile=settings.profile,
        scenario=store.default,
        scenarios=list(store.base),
        seed=base.risk.seed,
        trials=base.risk.trials,
        manifest_sha256=hashlib.sha256(raw).hexdigest(),
        feeds=[
            FeedOut(name=n, fetched_at=f["fetched_at"], sha256=f["sha256"], count=f["record_count"])
            for n, f in sorted(feeds.items())
        ],
        models_loaded=models_loaded(),
        startup_ms=request.app.state.startup_ms,
        stage_ms=request.app.state.stage_ms,
    )
