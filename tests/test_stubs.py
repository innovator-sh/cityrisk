"""P0-2: make targets for later phases fail clearly (message + exit 2), not with a traceback."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

STUBS = [
    (["-m", "generator.build_city", "--profile", "demo"], "make seed: not implemented until P1"),
    (["-m", "feeds.fetch_all"], "make feeds: not implemented until P1"),
    (["-m", "engine.bench"], "make bench: not implemented until P2"),
    (["-m", "engine.precompute"], "make precompute: not implemented until P8"),
    (["-c", "import api.main"], "make run: not implemented until P4"),
    (["scripts/verify_ml_artifacts.py", "."], "make ml-verify: not implemented until P3-INT"),
]


@pytest.mark.parametrize(("args", "message"), STUBS, ids=[m.split(":")[0] for _, m in STUBS])
def test_stub_exits_2_with_message(args: list[str], message: str) -> None:
    proc = subprocess.run(
        [sys.executable, *args], cwd=ROOT, capture_output=True, text=True, timeout=60
    )
    assert proc.returncode == 2
    assert message in proc.stderr
    assert "Traceback" not in proc.stderr
