"""P0-2: make targets for later phases fail clearly (message + exit 2), not with a traceback."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Every P0 stub has left: `make run` in P4 (api/main.py), `make ml-verify` in P3-INT
# (scripts/verify_ml_artifacts.py, covered by tests/test_lr_table.py, tests/test_ml_splits.py and
# the positive test below) and `make precompute` in P8-1 (engine/precompute.py, covered by
# tests/test_precompute.py).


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
