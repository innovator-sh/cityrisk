# Performance: what CityRisk can and cannot claim

Measured 2026-10-31 on an Apple M3 (8 cores), 24 GB RAM, Python 3.11.0, numpy 2.4.6, one process,
cold caches. Reproduce with `make bench` (demo; checks both §10.10 targets) and `make bench-city`
(600 assets; checks the what-if target and reports the full compute). Timings vary by machine:
re-run the bench before quoting numbers for other hardware. Closes defects.md D-212.

## Measured

| Profile | Size | MC trials | Cold full compute (MC, 24 h cascade, exact G for every asset, attack paths) | What-if, worst p95 over all 9 action types | Peak memory |
|---|---|---|---|---|---|
| **demo** | 90 assets, 161 edges, 168 dependencies | 5,000 | **0.7 s** | **0.06 s** | 0.11 GB |
| **city** | 600 assets, 1,594 edges, 1,119 dependencies | 5,000 | **60 s** (exact G alone: 56 s) | **0.53 s** | 1.1 GB |
| **state** | 5,000 assets, 13,127 edges, 9,387 dependencies | 2,000 | not run: one cold evaluation alone takes 36 s, and exact G would need about 460,000 more cascades (estimated hours) | one what-if: 2.2 s | 2.0 GB |

## The contract

- **demo (the profile the API serves and the demo uses).** research.md §10.10 sets startup < 20 s
  and what-if p95 < 1 s. Both are met with wide margins: 0.7 s and 0.06 s.
- **city.** What-ifs meet the same p95 < 1 s target (0.53 s). The full exact recompute (60 s) is a
  precompute step: P8's `make precompute` caches it and the API starts from the cache. It is not a
  live start. A faster live start is possible with exact G for the top N assets and a flagged
  `G_approx = R` for the rest (`engine.risk.ranked_gateway_values`). It saves less than expected
  (top 55 exact: 34 s), because the highest-risk assets are compromised in the most trials and are
  the costliest to recompute.
- **state.** No runtime claim. The generator builds a 5,000-asset city in 1.8 s; running the engine
  interactively at that size is research.md §4.2's documented scale path (sparse/numba Monte Carlo
  above ~2,000 nodes, distributed MC workers), which is not implemented.

## How to say it

Say:
- "At demo scale the whole city (5,000 Monte Carlo attack trials, a 24-hour cascade, and the exact
  gateway value of every asset) is scored in under a second, and any what-if answers in well under
  a tenth of a second."
- "At 600 assets, what-ifs still answer in about half a second; the full exact ranking takes about a
  minute on a laptop and is precomputed."
- "The generator builds a 5,000-asset state; running the engine at that size is our documented
  scale path."

Do not say:
- "real-time at state or national scale", "scales to 5,000 assets", "sub-second at any scale";
- any number here without the hardware line, or for another machine without re-running the bench.

## Why the speed-ups did not change any result

Every optimisation is exact. The Monte Carlo trial counts and the model are unchanged, and each
optimisation is verified by a test:

| Optimisation | Why it is exact | Proof |
|---|---|---|
| Cascade by index gathers and event skipping (city evaluation 18 s → 2.1 s) | The down state can only change when a compromised node's restore ends or a lost group's tolerance runs out; between those steps the fixed point is identical | `tests/test_cascade_equivalence.py`: bit-identical to the original stepper on 100 random graphs (cycles, fractional tolerances), the demo's 2,490 real sets and chunked runs |
| G re-runs only the trials where the asset was compromised (city exact G ≈ 1,170 s → 56 s) | Under common random numbers, making an asset uncompromisable cannot change any other trial | `test_gateway_value_from_row_subsets_equals_full_rerun` |
| `backup_upgrade` re-cascades only sets that can reach the changed group | A group none of whose providers are ever all down cannot be lost, whatever its tolerance | `test_tolerance_fast_path_equals_full_recompute` |
| Monte Carlo memoised on its exact inputs | Same inputs, same uniforms, same output | `tests/test_determinism.py`, oracle tests |
