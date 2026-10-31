"""Same seed -> identical results across processes with different hash seeds (research.md §0.2;
D-018). A same-process check cannot catch salted ``hash()`` seeding, so this runs subprocesses."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = """
import hashlib
from pathlib import Path
from cityrisk.config import load_assumptions
from engine.attack_mc import run
from engine.risk import evaluate
from engine.state import CityState
st = CityState.from_dir(Path("data/city/baseline"), load_assumptions())
mc = run(st, trials=500)
r = evaluate(st, trials=500)
print(hashlib.sha256(mc.compromised.tobytes()).hexdigest(), repr(r.city_risk))
"""


def _digest(hash_seed: str) -> str:
    env = {**os.environ, "PYTHONHASHSEED": hash_seed}
    out = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    return out.stdout.strip()


def test_results_identical_across_hash_seeds() -> None:
    assert _digest("1") == _digest("2") == _digest("12345")
