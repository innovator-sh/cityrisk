"""Runtime settings for the API, read once per app from the environment (P4-2).

These are deployment knobs, not model parameters: model values live in ``config/`` and are never
read from the environment.

| env var | default | meaning |
|---|---|---|
| ``CITYRISK_PROFILE`` | ``demo`` | size profile (``config/profiles.yaml``); must match the data |
| ``CITYRISK_SCENARIO`` | ``baseline`` | scenario served when a request names none |
| ``CITYRISK_DATA_DIR`` | ``data/city`` | parent of the per-scenario city directories |
| ``CITYRISK_CORS_ORIGINS`` | ``http://localhost:5173`` | comma-separated allow-list; no ``*`` |
| ``CITYRISK_RATE_LIMIT`` | ``60/minute`` | per client IP across all routes; ``off`` disables it |
| ``CITYRISK_SESSION_CAP`` | ``256`` | sessions with assumption overrides kept in memory (LRU) |
| ``CITYRISK_RESULT_CACHE`` | ``16`` | (scenario, overrides) results kept in memory (LRU) |
| ``CITYRISK_MAX_PATHS_K`` | ``10`` | largest ``k`` accepted by ``/paths/{id}`` |
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DEFAULTS = {
    "CITYRISK_PROFILE": "demo",
    "CITYRISK_SCENARIO": "baseline",
    "CITYRISK_DATA_DIR": str(ROOT / "data" / "city"),
    "CITYRISK_CORS_ORIGINS": "http://localhost:5173",
    "CITYRISK_RATE_LIMIT": "60/minute",
    "CITYRISK_SESSION_CAP": "256",
    "CITYRISK_RESULT_CACHE": "16",
    "CITYRISK_MAX_PATHS_K": "10",
}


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
        return cls(
            profile=profile or _env("CITYRISK_PROFILE"),
            scenario=scenario or _env("CITYRISK_SCENARIO"),
            data_dir=Path(data_dir) if data_dir is not None else Path(_env("CITYRISK_DATA_DIR")),
            cors_origins=origins,
            rate_limit=None if rate.strip().lower() == "off" else rate.strip(),
            session_cap=_positive_int("CITYRISK_SESSION_CAP"),
            result_cache=_positive_int("CITYRISK_RESULT_CACHE"),
            max_paths_k=_positive_int("CITYRISK_MAX_PATHS_K"),
        )
