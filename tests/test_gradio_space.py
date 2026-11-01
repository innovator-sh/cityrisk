"""D-802: the Gradio Space host (deploy/gradio-space/app.py) and what it relies on.

The build test needs gradio, which is not a project dependency; it is skipped unless gradio is
installed (the Space's own image, or a scratch venv with `pip install gradio==6.31.0`).
"""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "deploy" / "gradio-space" / "app.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("gradio_space_app", APP)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_version_falls_back_to_pyproject(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run from a clone without `pip install`, /health still reports the real version."""
    from importlib.metadata import PackageNotFoundError

    from api.routers import health

    def missing(name: str) -> str:
        raise PackageNotFoundError(name)

    monkeypatch.setattr(health, "pkg_version", missing)
    assert health.app_version() == "0.1.0"


def test_clone_error_never_shows_the_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = _load()
    token = "github_pat_SECRET123"

    def failing(cmd: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        url = next(c for c in cmd if c.startswith("https://"))
        return subprocess.CompletedProcess(cmd, 128, "", f"fatal: could not read {url}\n")

    monkeypatch.setattr(app.subprocess, "run", failing)
    with pytest.raises(SystemExit) as exc:
        app.fetch_source(token, "github.com/o/r", "main", tmp_path / "src")
    assert token not in str(exc.value) and "***" in str(exc.value)


def test_missing_secret_is_a_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _load()
    monkeypatch.delenv("CITYRISK_LOCAL_SRC", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    with pytest.raises(SystemExit, match="GITHUB_TOKEN"):
        app.source()


def _pins(name: str) -> dict[str, str]:
    lines = (ROOT / "deploy" / "gradio-space" / name).read_text().splitlines()
    reqs = [ln for ln in lines if ln and not ln.startswith("#")]
    assert all("==" in ln for ln in reqs), name
    return dict(ln.lower().split("==") for ln in reqs)


def test_runtime_requirements_pin_every_project_dependency() -> None:
    """The Python 3.11 environment gets every runtime dependency, pinned, plus gradio and spaces."""
    import re
    import tomllib

    deps = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"]
    names = {re.split(r"[<>=!~ \[]", d, maxsplit=1)[0].lower() for d in deps}
    assert set(_pins("runtime-requirements.txt")) == names | {"gradio", "spaces"}


def test_space_build_installs_only_uv() -> None:
    """The Space image is Python 3.10 (ZeroGPU): its build must not see the 3.11-only pins."""
    assert set(_pins("requirements.txt")) == {"uv"}


def test_dashboard_bundle_is_committed_and_same_origin() -> None:
    bundle = ROOT / "deploy" / "dashboard-build"
    assert (bundle / "index.html").is_file()
    js = "".join(p.read_text(encoding="utf-8") for p in (bundle / "assets").glob("*.js"))
    assert "localhost:8000" not in js  # built with --mode deploy: relative /api


def test_app_serves_dashboard_gradio_and_api(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("gradio")
    from fastapi.testclient import TestClient

    monkeypatch.setenv("CITYRISK_RATE_LIMIT", "off")
    monkeypatch.setenv("CITYRISK_WARM_ALL", "0")
    monkeypatch.chdir(ROOT)
    app = _load().build_app(ROOT)
    with TestClient(app) as c:
        assert c.get("/api/health").json()["status"] == "ok"
        assert '<div id="root">' in c.get("/").text
        assert c.get("/gradio/").status_code == 200
        assert c.get("/api/city").json()["city_risk"]["badge"]["kind"] == "GRAPH"


def test_zerogpu_report_is_skipped_off_zerogpu(monkeypatch: pytest.MonkeyPatch) -> None:
    """Off ZeroGPU (no spaces package, or SPACES_ZERO_GPU unset) nothing is reported."""
    monkeypatch.delenv("SPACES_ZERO_GPU", raising=False)
    assert _load().zerogpu_startup() is False
