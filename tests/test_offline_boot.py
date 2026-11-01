"""P8-2: the demo image boots and serves with no network at all (D-032, D-801).

Needs Docker and the image (`docker compose build`, tag ``cityrisk:demo``); marked ``docker`` so
`make test` and CI skip it. Run it explicitly (RUNBOOK):

    .venv/bin/python -m pytest tests/test_offline_boot.py -m docker -q
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from api.main import create_app

IMAGE = "cityrisk:demo"
pytestmark = pytest.mark.docker


def _docker(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check)


def _inside(name: str, path: str) -> tuple[int, str]:
    """GET a URL from inside the container (no port is published with --network none)."""
    code = (
        "import urllib.request, sys\n"
        f"r = urllib.request.urlopen('http://127.0.0.1:8000{path}', timeout=10)\n"
        "sys.stdout.write(str(r.status) + '\\n' + r.read().decode())"
    )
    out = _docker("exec", name, "python", "-c", code, check=False)
    if out.returncode != 0:
        return 0, out.stderr
    status, _, body = out.stdout.partition("\n")
    return int(status), body


@pytest.fixture(scope="module")
def container() -> str:
    if shutil.which("docker") is None or _docker("info", check=False).returncode != 0:
        pytest.skip("Docker is not available")
    if _docker("image", "inspect", IMAGE, check=False).returncode != 0:
        pytest.skip(f"image {IMAGE} not built: run docker compose build")
    name = f"cityrisk-offline-{uuid.uuid4().hex[:8]}"
    _docker("run", "-d", "--rm", "--network", "none", "--name", name, IMAGE)
    try:
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            status, _ = _inside(name, "/api/health")
            if status == 200:
                break
            time.sleep(2)
        else:
            logs = _docker("logs", name, check=False).stderr[-2000:]
            pytest.fail(f"no /api/health within 120 s with --network none:\n{logs}")
        yield name
    finally:
        _docker("rm", "-f", name, check=False)


def test_boots_offline_and_serves_the_dashboard(container: str) -> None:
    status, body = _inside(container, "/api/health")
    assert status == 200 and json.loads(body)["status"] == "ok"
    status, page = _inside(container, "/")
    assert status == 200 and '<div id="root">' in page


def test_city_matches_the_engine(container: str) -> None:
    """Same seed, same data: the container's city risk equals the in-process API's, exactly."""
    status, body = _inside(container, "/api/city")
    assert status == 200
    with TestClient(create_app(rate_limit="off")) as c:
        local = c.get("/api/city").json()
    assert json.loads(body)["city_risk"]["value"] == local["city_risk"]["value"]


def test_uncertainty_is_precomputed_in_the_image(container: str) -> None:
    status, body = _inside(container, "/api/uncertainty")
    assert status == 200 and json.loads(body)["cached"] is True
