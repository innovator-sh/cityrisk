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
    # `make ml-verify` left this list in P3-INT: scripts/verify_ml_artifacts.py
    # is implemented, and tests/test_lr_table.py + tests/test_ml_splits.py cover it.
]


@pytest.mark.parametrize(("args", "message"), STUBS, ids=[m.split(":")[0] for _, m in STUBS])
def test_stub_exits_2_with_message(args: list[str], message: str) -> None:
    proc = subprocess.run(
        [sys.executable, *args], cwd=ROOT, capture_output=True, text=True, timeout=60
    )
    assert proc.returncode == 2
    assert message in proc.stderr
    assert "Traceback" not in proc.stderr


def test_ml_verify_is_implemented() -> None:
    """P3-INT replaced the `make ml-verify` stub: it verifies the stub drop and passes."""
    proc = subprocess.run(
        [sys.executable, "scripts/verify_ml_artifacts.py", "tests/fixtures/ml_stub"],
        cwd=ROOT, capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "not implemented" not in proc.stdout
    assert "FAIL" not in proc.stdout
    assert "Traceback" not in proc.stderr
