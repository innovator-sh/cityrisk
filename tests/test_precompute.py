"""P8-1: `make precompute` writes the cache the API reads, and reuses it when inputs match."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engine.precompute import precompute

ROOT = Path(__file__).resolve().parents[1]


def test_precompute_writes_the_cache_the_api_loads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = tmp_path / "cache"
    first = precompute("demo", ["baseline"], ROOT / "data" / "city", cache)
    assert first["baseline"]["reused"] is False
    path = cache / "baseline" / "uncertainty.json"
    assert json.loads(path.read_text())["key"] == first["baseline"]["key"]
    meta = json.loads((cache / "cache_meta.json").read_text())
    assert meta["seed"] == 42 and meta["scenarios"]["baseline"] == first["baseline"]["key"]

    again = precompute("demo", ["baseline"], ROOT / "data" / "city", cache)
    assert again["baseline"]["reused"] is True  # same inputs: nothing recomputed

    monkeypatch.setenv("CITYRISK_CACHE_DIR", str(cache))
    with TestClient(create_app(rate_limit="off")) as c:
        u = c.get("/api/uncertainty").json()
        assert u["cached"] is True  # served from the precomputed file, not recomputed


def test_missing_scenario_is_a_clear_error(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "data" / "city" / "baseline", tmp_path / "baseline")
    with pytest.raises(FileNotFoundError, match="make seed"):
        precompute("demo", ["nowhere"], tmp_path, tmp_path / "cache")
