"""Runtime benchmark (``make bench``; research.md §10.10, P2-10).

Targets on a laptop for the demo profile: what-if p95 < 1.0 s; full startup compute (load, Monte
Carlo, cascade, G for every asset, top paths) < 20 s. Timings are cold: the impact cache is cleared
first, so the first what-if pays its own cascades; later what-ifs reuse cached set impacts, which is
how the API process behaves.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

from cityrisk.config import load_assumptions
from engine import risk
from engine.attack_mc import run, top_paths
from engine.state import CityState
from engine.whatif import ActionInstance, run_whatif

ROOT = Path(__file__).resolve().parents[1]
WHATIF_P95_TARGET_S = 1.0
STARTUP_TARGET_S = 20.0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", default=str(ROOT / "data" / "city" / "baseline"))
    parser.add_argument("--runs", type=int, default=20)
    args = parser.parse_args(argv)
    city = Path(args.city)
    roles = json.loads((city / "narrative.json").read_text())["roles"]
    risk._IMPACT_CACHE.clear()

    t0 = time.perf_counter()
    state = CityState.from_dir(city, load_assumptions())
    t_load = time.perf_counter() - t0
    t0 = time.perf_counter()
    mc = run(state)
    t_mc = time.perf_counter() - t0
    t0 = time.perf_counter()
    result = risk.evaluate(state)
    t_eval = time.perf_counter() - t0
    t0 = time.perf_counter()
    gv = risk.gateway_values(state)
    t_g = time.perf_counter() - t0
    t0 = time.perf_counter()
    n_paths = sum(len(top_paths(state, aid)) for aid in state.ids)
    t_paths = time.perf_counter() - t0
    startup = t_load + t_eval + t_g + t_paths

    action = [ActionInstance("segment", f"{roles['jump_host']}->{roles['water_hmi']}")]
    times = []
    for _ in range(args.runs):
        t0 = time.perf_counter()
        run_whatif(state, action)
        times.append(time.perf_counter() - t0)
    p95 = float(np.percentile(times, 95))

    unique_sets = len(np.unique(mc.compromised, axis=0))
    print(
        f"profile: {state.V} assets, {state.E} edges, {len(state.deps)} dependencies, "
        f"{mc.trials} trials, {unique_sets} unique compromised sets"
    )
    print(f"  load            {t_load:7.2f} s")
    print(f"  Monte Carlo     {t_mc:7.2f} s")
    print(
        f"  evaluate        {t_eval:7.2f} s   "
        f"(MC + cascade + impact; city risk {result.city_risk:,.0f})"
    )
    print(f"  G (all assets)  {t_g:7.2f} s   ({int((gv.G > 0).sum())} assets with G > 0)")
    print(f"  top paths       {t_paths:7.2f} s   ({n_paths} paths)")
    print(f"  startup total   {startup:7.2f} s   target < {STARTUP_TARGET_S:.0f} s")
    print(
        f"  what-if first {times[0]:.3f} s, p95 over {args.runs} = {p95:.3f} s   "
        f"target < {WHATIF_P95_TARGET_S:.1f} s"
    )
    ok = startup < STARTUP_TARGET_S and p95 < WHATIF_P95_TARGET_S
    print(
        "PASS" if ok else "FAIL: runtime budget missed (record in defects.md, research.md §2 row 3)"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
