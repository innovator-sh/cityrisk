"""Runtime settings for the API, read once per app from the environment (P4-2).

These are deployment knobs, not model parameters: model values live in ``config/`` and are never
read from the environment.

| env var | default | meaning |
|---|---|---|
| ``CITYRISK_PROFILE`` | ``demo`` | size profile (``config/profiles.yaml``); must match the data |
| ``CITYRISK_SCENARIO`` | ``baseline`` | scenario served when a request names none |
| ``CITYRISK_DATA_DIR`` | ``data/city`` | parent of the per-scenario city directories |
| ``CITYRISK_CORS_ORIGINS`` | ``http://localhost:5173`` | comma-separated allow-list; no ``*`` |
| ``CITYRISK_RATE_LIMIT`` | ``300/minute`` | per client IP across all routes; ``off`` disables it |
| ``CITYRISK_SESSION_CAP`` | ``256`` | sessions with assumption overrides kept in memory (LRU) |
| ``CITYRISK_RESULT_CACHE`` | ``16`` | (scenario, overrides) results kept in memory (LRU) |
| ``CITYRISK_MAX_PATHS_K`` | ``10`` | largest ``k`` accepted by ``/paths/{id}`` |
| ``CITYRISK_MAX_BODY_BYTES`` | ``65536`` | largest request body accepted (413 above it) |
| ``CITYRISK_COOKIE_SECURE`` | ``0`` | ``1`` sets ``Secure`` on the session cookie (HTTPS deploys) |
| ``CITYRISK_COOKIE_SAMESITE`` | ``lax`` | ``lax``, ``strict`` or ``none`` (``none`` needs Secure) |
| ``CITYRISK_CACHE_DIR`` | ``<data dir>/cache`` | uncertainty cache files (P5; D-012) |
| ``CITYRISK_REPLAY_DIR`` | ``<data dir>/replay`` | replay parquet (``make replay-data``) |
| ``CITYRISK_TIMELINE_CAPACITY`` | ``2000`` | timeline points kept for ``GET /timeline`` |
| ``CITYRISK_MAX_REPLAYS`` | ``4`` | replays running at once |
| ``CITYRISK_WARM_ALL`` | ``0`` | ``1`` warms every scenario's default plan in the background |
| ``CITYRISK_WEB_DIR`` | unset | dashboard build served at ``/`` (one-container deploy, D-801) |

Sessions, cached results and the rate limiter live in one process: run a single worker.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

ROOT = Path(__file__).resolve().parents[1]

DEFAULTS = {
    "CITYRISK_PROFILE": "demo",
    "CITYRISK_SCENARIO": "baseline",
    "CITYRISK_DATA_DIR": str(ROOT / "data" / "city"),
    "CITYRISK_CORS_ORIGINS": "http://localhost:5173",
    "CITYRISK_RATE_LIMIT": "300/minute",  # D-516: 60/min throttled one dashboard
    "CITYRISK_SESSION_CAP": "256",
    "CITYRISK_RESULT_CACHE": "16",
    "CITYRISK_MAX_PATHS_K": "10",
    "CITYRISK_MAX_BODY_BYTES": "65536",
    "CITYRISK_COOKIE_SECURE": "0",
    "CITYRISK_COOKIE_SAMESITE": "lax",
    "CITYRISK_TIMELINE_CAPACITY": "2000",
    "CITYRISK_MAX_REPLAYS": "4",
    "CITYRISK_WARM_ALL": "0",
}
SameSite = Literal["lax", "strict", "none"]


def _env(name: str) -> str:
    return os.environ.get(name) or DEFAULTS[name]


def _positive_int(name: str) -> int:
    raw = _env(name)
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be a positive integer, got {raw!r}") from None
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer, got {raw!r}")
    return value


@dataclass(frozen=True)
class Settings:
    profile: str
    scenario: str
    data_dir: Path
    cors_origins: tuple[str, ...]
    rate_limit: str | None  # None = off
    session_cap: int
    result_cache: int
    max_paths_k: int
    max_body_bytes: int
    cookie_secure: bool
    cookie_samesite: SameSite
    cache_dir: Path
    replay_dir: Path
    timeline_capacity: int
    max_replays: int
    web_dir: Path | None = None
    warm_all: bool = False

    @classmethod
    def from_env(
        cls,
        profile: str | None = None,
        scenario: str | None = None,
        *,
        rate_limit: str | None = None,
        cors_origins: str | None = None,
        data_dir: Path | None = None,
    ) -> Settings:
        """Explicit arguments win over the environment, which wins over ``DEFAULTS``."""
        rate = rate_limit if rate_limit is not None else _env("CITYRISK_RATE_LIMIT")
        origins_raw = cors_origins if cors_origins is not None else _env("CITYRISK_CORS_ORIGINS")
        origins = tuple(o.strip().rstrip("/") for o in origins_raw.split(",") if o.strip())
        if "*" in origins:
            raise ValueError(
                "CITYRISK_CORS_ORIGINS must list origins explicitly: sessions use cookies, "
                "and a credentialed wildcard would let any site read them"
            )
        secure_raw = _env("CITYRISK_COOKIE_SECURE").strip()
        if secure_raw not in ("0", "1"):
            raise ValueError(f"CITYRISK_COOKIE_SECURE must be 0 or 1, got {secure_raw!r}")
        samesite = _env("CITYRISK_COOKIE_SAMESITE").strip().lower()
        if samesite not in ("lax", "strict", "none"):
            raise ValueError(f"CITYRISK_COOKIE_SAMESITE must be lax, strict or none: {samesite!r}")
        if samesite == "none" and secure_raw != "1":
            raise ValueError("CITYRISK_COOKIE_SAMESITE=none needs CITYRISK_COOKIE_SECURE=1")
        data = Path(data_dir) if data_dir is not None else Path(_env("CITYRISK_DATA_DIR"))
        cache_env = os.environ.get("CITYRISK_CACHE_DIR")
        replay_env = os.environ.get("CITYRISK_REPLAY_DIR")
        warm_raw = _env("CITYRISK_WARM_ALL").strip()
        if warm_raw not in ("0", "1"):
            raise ValueError(f"CITYRISK_WARM_ALL must be 0 or 1, got {warm_raw!r}")
        web_env = os.environ.get("CITYRISK_WEB_DIR", "").strip()
        web_dir = Path(web_env) if web_env else None
        if web_dir is not None and not (web_dir / "index.html").is_file():
            raise ValueError(f"CITYRISK_WEB_DIR has no index.html: {web_dir}")
        return cls(
            profile=profile or _env("CITYRISK_PROFILE"),
            scenario=scenario or _env("CITYRISK_SCENARIO"),
            data_dir=data,
            cors_origins=origins,
            rate_limit=None if rate.strip().lower() == "off" else rate.strip(),
            session_cap=_positive_int("CITYRISK_SESSION_CAP"),
            result_cache=_positive_int("CITYRISK_RESULT_CACHE"),
            max_paths_k=_positive_int("CITYRISK_MAX_PATHS_K"),
            max_body_bytes=_positive_int("CITYRISK_MAX_BODY_BYTES"),
            cookie_secure=secure_raw == "1",
            cookie_samesite=cast(SameSite, samesite),
            cache_dir=Path(cache_env) if cache_env else data / "cache",
            replay_dir=Path(replay_env) if replay_env else data / "replay",
            timeline_capacity=_positive_int("CITYRISK_TIMELINE_CAPACITY"),
            max_replays=_positive_int("CITYRISK_MAX_REPLAYS"),
            web_dir=web_dir,
            warm_all=warm_raw == "1",
        )
