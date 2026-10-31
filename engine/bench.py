"""Runtime benchmark (``make bench``; research.md §10.10, P2-10).

Targets for the demo profile on a laptop: what-if p95 < 1.0 s; startup compute (load, Monte Carlo,
cascade, G, top paths) < 20 s. Everything starts cold (the impact cache is cleared). What-ifs are
timed per action type over distinct targets: actions that change cascade inputs
(``backup_upgrade``) re-run the cascade for every unique compromised set and are the slow case;
the others reuse cached set impacts, as the API process does (D-211).

``--top-n N`` computes exact G only for the top N assets by R (plus the narrative assets) and
uses G_approx = R elsewhere: the fallback for larger profiles (D-212).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

from cityrisk.config import load_actions, load_assumptions
from engine import risk
from engine.attack_mc import run, top_paths
from engine.state import CityState
from engine.whatif import ActionInstance, _actions, _apply_one, run_whatif

ROOT = Path(__file__).resolve().parents[1]
WHATIF_P95_TARGET_S = 1.0
STARTUP_TARGET_S = 20.0


def effective_targets(state: CityState, action_id: str, limit: int) -> list[ActionInstance]:
    """Up to ``limit`` distinct targets on which the action changes something."""
    spec = _actions()[action_id]
    if spec.target == "vuln":
        candidates = [f"{a}:{v.cve_id}" for a, vs in state.vulns.items() for v in vs]
    elif spec.target == "edge":
        candidates = [f"{e.src}->{e.dst}" for e in state.edges]
    elif spec.target == "asset":
        candidates = list(state.ids)
    else:
        candidates = sorted({d.redundancy_group for d in state.deps})
    found: list[ActionInstance] = []
    max_window = state.assumptions.planner.ot_patch_window_max_days
    for c in candidates:
        act = ActionInstance(action_id, c)
        if spec.target == "vuln":
            asset = state.assets[state.index[c.split(":")[0]]]
            if not asset.patchable or asset.patch_window_days > max_window:
                continue
        if _apply_one(state.copy(), spec, act):
            found.append(act)
        if len(found) == limit:
            break
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", default=str(ROOT / "data" / "city" / "baseline"))
    parser.add_argument("--targets", type=int, default=5, help="distinct targets per action type")
    parser.add_argument("--top-n", type=int, default=0, help="exact G only for the top N by R")
    parser.add_argument(
        "--startup-target-s",
        type=float,
        default=STARTUP_TARGET_S,
        help="startup budget to check; 0 = report only (larger profiles precompute, D-212)",
    )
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
    if args.top_n:
        gv = risk.ranked_gateway_values(state, result, args.top_n, list(roles.values()))
    else:
        gv = risk.gateway_values(state)
    t_g = time.perf_counter() - t0
    t0 = time.perf_counter()
    n_paths = sum(len(top_paths(state, aid)) for aid in state.ids)
    t_paths = time.perf_counter() - t0
    startup = t_load + t_eval + t_g + t_paths

    unique_sets = len(np.unique(mc.compromised, axis=0))
    print(
        f"profile: {state.V} assets, {state.E} edges, {len(state.deps)} dependencies, "
        f"{mc.trials} trials, {unique_sets} unique compromised sets"
    )
    print(f"  load            {t_load:7.2f} s")
    print(f"  Monte Carlo     {t_mc:7.2f} s")
    print(f"  evaluate        {t_eval:7.2f} s   (cold cascade; city risk {result.city_risk:,.0f})")
    g_note = "exact for all" if gv.exact else f"exact for {int(gv.exact_mask.sum())}, G_approx = R"
    print(f"  G               {t_g:7.2f} s   ({g_note})")
    print(f"  top paths       {t_paths:7.2f} s   ({n_paths} paths)")
    target = args.startup_target_s
    budget = (
        f"target < {target:.0f} s" if target else "reported (precompute step, not a live start)"
    )
    print(f"  startup total   {startup:7.2f} s   {budget}")

    worst = 0.0
    print(f"  what-if per action type ({args.targets} distinct targets each):")
    for action in load_actions():
        acts = effective_targets(state, action.id, args.targets)
        if not acts:
            print(f"    {action.id:24} no effective target in this city")
            continue
        times = []
        for act in acts:
            t0 = time.perf_counter()
            run_whatif(state, [act])
            times.append(time.perf_counter() - t0)
        p95 = float(np.percentile(times, 95))
        worst = max(worst, p95)
        print(f"    {action.id:24} p50 {np.median(times):6.3f} s   p95 {p95:6.3f} s")
    print(f"  what-if worst p95 {worst:.3f} s   target < {WHATIF_P95_TARGET_S:.1f} s")
    ok = (not target or startup < target) and worst < WHATIF_P95_TARGET_S
    verdict = "PASS" if ok else "FAIL: runtime budget missed (record in defects.md, §2 row 3)"
    print(verdict)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
