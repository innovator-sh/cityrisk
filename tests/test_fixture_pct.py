"""The §16.1 percentage column compared with engine output (review finding; the oracle file
tests/test_fixture.py itself stays untouched)."""

from __future__ import annotations

from pathlib import Path

import pytest

from cityrisk.config import load_assumptions
from engine.state import CityState
from engine.whatif import ActionInstance, run_whatif

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "mini_city"


@pytest.mark.parametrize(
    ("action", "pct"),
    [
        (ActionInstance("segment", "VHMI-001->PLC-001"), -70.4),
        (ActionInstance("patch_cve", "MAIL-001:CVE-2015-9280"), -2.8),
        (ActionInstance("unidirectional_gateway", "VHMI-001->PLC-001"), -80.4),
    ],
    ids=["segment", "patch_M", "unidirectional"],
)
def test_delta_pct_matches_research_16_1(action: ActionInstance, pct: float) -> None:
    st = CityState.from_dir(FIXTURE, load_assumptions(FIXTURE / "assumptions.yaml"))
    r = run_whatif(st, [action])
    tolerance = 3 * 100 * r.delta_se / r.before + 0.05  # 3 paired SE, plus the oracle's rounding
    assert abs(r.delta_pct - pct) <= tolerance
