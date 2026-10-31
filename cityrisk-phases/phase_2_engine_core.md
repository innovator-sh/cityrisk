# Phase 2 — Engine core (test-first against the §16 oracle)

**Goal:** a pure-Python engine that turns the P1 files into per-asset compromise probability `P`, cascade impact, city risk, gateway value `G`, and a what-if that recomputes under one second. The `mini_city` fixture values in `research.md` §16 are hand-checkable and must pass exactly before any real data is touched.

**Owner:** B. **Budget:** 4–6 hours. **Spec:** §0.3, §10.1–10.3, §10.5–10.7, §10.10, §16, errata E1, E2, E11, E19.

## Prerequisites
- P0 and P1 DONE. `data/city/baseline/` exists for `demo`. `config/assumptions.yaml` and `actions.json` load. P2 does **not** wait for the ML drop (D-020).

## Scope
**In:** `engine/state.py, likelihood.py, attack_mc.py, cascade.py, impact.py, risk.py, whatif.py, provenance.py, bench.py`; fixture + tests; the tree-check and two-parent check.
**Out:** LR/anomaly update, uncertainty bands, planner, timeline (all P5). Explainer (P7). API (P4).

## Order of work — do not reorder
1. Write the fixture and its tests. Run them; they must **fail** with `ImportError`/`NotImplementedError`.
2. Implement `state.py` → `likelihood.py` → `attack_mc.py` until the P-values of §16.1 pass.
3. Implement `cascade.py` → `impact.py` → `risk.py` until the CityRisk, segment and decoy rows of §16.1 pass.
4. Implement `whatif.py` and the E1 regression.
5. Run on `demo` data; write the ranking tests; run `make bench`.

## Step P2-1 Fixture and tests first (`tests/fixtures/mini_city/`, `tests/test_fixture.py`)

Encode §16.1 exactly as data files in the P0 schema format:

- Assets: `A` vendor HMI (`exposure_class=vendor`), `p_local=0.9`; `B` PLC `p_local=0.6`; `C` pump station; `H` hospital; `M` mail server (`exposure_class=internet`), `e=1.0, p_local=0.3`, CVSS 10, no OT path. `B`, `C`, `H` are `exposure_class=ot`.
- Entry weights (D-015): a fixture-only `tests/fixtures/mini_city/assumptions.yaml` overrides **all four** classes, `entry_weight: {internet: 1.0, vendor: 1.0, corp_it: 0.0, ot: 0.0}`; every other key keeps its §11 value. The §16.1 values assume B is reachable only through A. With the default `ot` weight of 0.15, B would also be an entry point: P(B) = 0.6 × [1 − 0.85 × (1 − 0.72)] = 0.457, not 0.432, and every downstream row would miss.
- Because `p_local` is derived (§10.2), the fixture sets it through vulnerabilities: give `A` one CVE with `epss=0.9`, `B` one with `epss=0.6`, `M` one with `epss=0.3`, no KEV, no weaknesses, `edr=false`.
- Network: `A→B` flat, mfa false, monitored false → `f = 0.8`.
- Dependencies: `B→C→H`, `tolerance_hours=0`, `restore_time_hours ≥ 24`.
- Losses (PHE): A 20, B 40, C 60, H 100, M 10. Set these through `population_served` with `life_safety=0`, `icu_beds=0`, `txn=0`, so `loss = hours_lost × pop` with 24 h horizon: pop_A = 20/24, etc. (needs the `number` type from D-002). Document this arithmetic in `tests/fixtures/mini_city/README.md`.
- Two-parent check and E1 regression are **array-level** tests in `tests/test_propagation.py`: build a `CityState` directly from arrays (`p_local`, `entry_w`, edge `f`), bypassing the likelihood module and schemas (D-017). Two reasons: E1 needs a parent with P·f = 1, but every schema edge has f ≤ seg_base[flat] = 0.8; and the two-parent node X needs an M→X edge, which would give M an OT path inside `mini_city` and change its §16.1 rows. X and the E1 node have entry weight 0 and 1 respectively, as §16.1 implies.

Assertions (exact unless stated):
| Test | Expected |
|---|---|
| `P(A)` | 0.9 |
| `P(B)` | 0.432 (= 0.9 × 0.8 × 0.6) |
| `P(M)` | 0.3 |
| `impact({B})` | 200 |
| `city_risk` | 107.4 |
| `city_risk` with only the A–B–C–H chain | 104.4 |
| what-if `segment A→B` (f→0.1) | 31.8, Δ 75.6, −70.4 % |
| what-if `patch M` | 104.4, Δ 3.0, −2.8 % |
| what-if `unidirectional A→B` (f→0.0) | 21.0, Δ 86.4, −80.4 % |
| `G(A), G(B), G(M)` | 104.4, 86.4, 3.0 |
| two-parent `X` (parents A P 0.9 f 0.8; M P 0.3 f 0.5; p_local 0.5) | 0.381 ± 0.015 at 20,000 trials |
| E1 regression: `e=1, p_local=0.5, parent P·f = 1` | 0.5, not 0.75 |

Analytic values are asserted via a `tree_check()` function (§10.3) **and** via Monte Carlo within 3 standard errors (`SE = sqrt(p(1−p)/N)`). Add `test_same_seed_identical` (two runs → identical arrays).

## Step P2-2 `engine/state.py`
`CityState` dataclass: `assets: dict[str, Asset]`, `net: scipy.sparse.csr_matrix` of edge factors `f`, `edge_index: dict[(src,dst)→row]`, `deps: list[Dependency]` grouped by consumer and redundancy group, `p_local: np.ndarray`, `entry_w: np.ndarray`, `loss_rate: np.ndarray` (PHE per hour per node), `restore_h: np.ndarray`, `assumptions: Assumptions`, `rng_seed: int`. Builders: `CityState.from_dir(path, assumptions)` and `CityState.copy()` (deep enough for what-if: copies arrays, shares immutable asset records). `engine/` imports only numpy, scipy, networkx, pydantic models.

`engine/rng.py` (D-018): `stream(seed: int, name: str) -> np.random.Generator` returning `np.random.default_rng([seed, zlib.crc32(name.encode())])`. numpy rejects strings inside a seed list (`default_rng([42, "attack_mc"])` raises `ValueError`), and Python's `hash()` is salted per process, so it must never be used for seeding. Every random draw in `engine/` goes through `stream()`.

## Step P2-3 `engine/likelihood.py` (§10.1–10.2)
```
p_v   = epss if epss is not None else model_p (MODEL badge) ; None → 0.0 with WARN badge
if in_kev: p_v = max(p_v, kev_floor); if kev_ransomware == Known: p_v = max(p_v, kev_ransomware_floor)
vuln_p = 1 − Π(1 − p_v)
floor  = max(weakness_floor[w] for w in weaknesses, default 0)
p_local = max(vuln_p, floor); if edr: p_local *= edr_factor; p_local = min(p_local, 1.0)
```
Returns `p_local` array and a per-asset `LikelihoodTrace` listing which rule set the value (`p_source` ∈ EPSS/KEV_FLOOR/MODEL/WEAKNESS_FLOOR) — this is the "why" input for P7. `model_p` is read from `models/cve_model_predictions.json` if present (ML drop), else `None`. The MODEL branch is unit-tested with `tests/fixtures/cve_model_predictions.sample.json` (two fake CVE entries with EPSS null), so P2 never depends on the drop (D-020).

Edge factor: `f = seg_base[segmentation] × (mfa_factor if mfa else 1) × (monitored_factor if monitored else 1)`. Assert `0 ≤ f ≤ 1` (E19).

## Step P2-4 `engine/attack_mc.py` (§10.3) — site/bond percolation
Per trial (vectorised as a `[trials × V]` boolean matrix, no Python loop over trials):
1. `entry_ok = rng.random((T,V)) < entry_w`
2. `exploit_ok = rng.random((T,V)) < p_local` — **drawn once per node per trial** (E1)
3. `edge_ok = rng.random((T,E)) < f`
4. `seeds = entry_ok & exploit_ok`; iterate `frontier = (frontier @ A_edge_ok) & exploit_ok & ~visited` up to `max_hops` (12). Implement the sparse propagation with per-trial edge masks via `scipy.sparse` or a hop-wise `np.einsum` over the edge list; choose the one that passes `make bench`.
5. `P = compromised.mean(axis=0)`.

Common random numbers (D-019): use three separate streams, `rng.stream(seed, "attack_mc.entry")`, `"attack_mc.exploit"` and `"attack_mc.edge"`, each drawing a fixed-shape uniform matrix (`[T,V]`, `[T,V]`, `[T,E]`) in that order. A what-if or a `G` re-run re-uses the same seed **and the same shapes**, so every trial sees identical uniforms and only the thresholds move. Then Δ is not noise, and lowering any probability can only shrink each trial's compromised set (§10.7, §16.2 monotonicity test). It follows that no action may add or delete a node or an edge: "removing" an edge sets its `f` to 0 and keeps its column. Expose `run(state, trials, seed) → MCResult(compromised: bool[T,V], P: float[V])`.

`tree_check(state)` implements `P(v) = p_local(v) × [1 − (1−e(v))·Π(1 − P(u)·f(u→v))]` in topological order for acyclic fixtures only; used by tests, not by the product.

`top_paths(state, target, k=3)`: `networkx.shortest_simple_paths` on weight `−log(f × p_local(dst))`, entry nodes as sources. Attach ATT&CK IDs from `data/feeds/attack_ics.json` using a small `asset_type → candidate technique` map in `config/attack_map.yaml`; a technique ID missing from the cache raises.

## Step P2-5 `engine/cascade.py` (§10.5)
Inputs: a boolean `down0: [T,V]` (compromised sets, de-duplicated into unique rows with multiplicities before simulating — §10.7), `restore_h`, dependency groups with `tolerance_hours`, horizon `H=24`, step `0.25`.
Per unique compromised set, step t from 0 to H:
- a compromised node is down for `t < restore_h`;
- a redundancy group is lost at t when all its providers are down;
- a consumer goes down once any required group has been lost for **at least** its `tolerance_hours` (`lost_duration >= tolerance_hours`, where `lost_duration = t − t_lost` and is 0 at the first lost step); it recovers when all groups are back. §10.5 says "longer than", but §16.1 (the oracle) needs Impact({B}) = 200 with tolerance 0, which only holds if C and H go down in the same step through the fixed point. Strict `>` gives 23.75 h and 23.5 h and misses 200 (D-016). The backup tests are unaffected: an 8 h tolerance against a 6 h outage reaches at most 5.75 h;
- iterate to a fixed point within each step (cycles).
Output: `hours_lost: float[U,V]` for the U unique sets. Must be vectorised across the U sets; a Python loop over 96 time steps is acceptable.

## Step P2-6 `engine/impact.py` (§10.6)
`loss_rate[n] = pop·(1 + life_safety_multiplier·life_safety) + icu·icu_weight + txn·econ_weight` (PHE/hour). `Impact(S) = Σ_n hours_lost[S,n] × loss_rate[n]`. Each node counted once per set (union semantics come free from the cascade matrix).

## Step P2-7 `engine/risk.py` (§10.7)
- `city_risk = Σ_u mult[u]·Impact(u) / T` over unique sets.
- `R[a] = P[a] × Impact({a})` — drawer view only; **never summed**; mark the array `readonly`.
- `G[a] = city_risk − city_risk_with(a uncompromisable)`: set `p_local[a]=0`, re-run MC with the **same** seed (common random numbers), recompute. 90 re-runs × 5,000 trials must fit the budget (§10.10); if not, compute `G` for the top-N by `R` and the narrative assets, and mark the rest `G_approx` — record this deviation.
- Urgency bands from `G` percentiles: top 5 % → `24h`, next 15 % → `7d`, rest → `30d` (§10.9).

## Step P2-8 `engine/whatif.py`
`apply(state, actions: list[ActionInstance]) → CityState` where each action's `effect` dict (from `config/actions.json`) is interpreted: `set_segmentation`, `set_mfa`, `set_monitored`, `remove_vuln`, `remove_weakness`, `set_exposure_class`, `tolerance_hours_delta`. Effects only change values, never array shapes (D-019): a removed vuln drops out of the `vuln_p` product, a removed edge gets `f = 0`. The OT rule (`patch_cve` refused when `patchable=false` or `patch_window_days > ot_patch_window_max_days`) is enforced here and returns a structured refusal with the alternative action IDs (P5 planner relies on it). `run_whatif(state, actions) → {before, after, delta, delta_pct, changed_assets[]}` using common random numbers.

## Step P2-9 `engine/provenance.py`
`Badge(kind, detail)`; helpers `feed_badge(name)` (reads manifest fetched_at), `assumption_badge(key)`, `graph_badge(keys_used: list[str])`, `model_badge(name)` (reads `models/metrics.json`, detail `"<model>: <metric> <value> on <split>"`, the same source P3 defines; it never parses `MODEL_CARD.md`. A model with `gate_passed: false` or no entry gets no `MODEL` badge, D-021). Every engine output struct carries a `badges: dict[field→Badge]`. `tests/test_provenance.py` walks a `demo` result and asserts no numeric field lacks a badge.

## Step P2-10 Real-data tests (`tests/test_ranking_demo.py`) and bench
- `test_kev_vpn_outranks_cvss10_mail`: on `demo`, `G[vendor_vpn] > G[mail_decoy]` by ≥ 10×.
- `test_mfa_beats_unreachable_patch`: what-if `enable_mfa` on the vendor edge removes more city risk than `patch_cve` on the decoy.
- `test_remove_it_ot_edges`: setting `f = 0` on all `crosses_zone` edges into `ot_*` (not deleting them, D-019) drops OT-sector loss to ≤ 1 % of baseline.
- `test_backup_tolerance`: a dual-fed hospital with 24 h diesel has zero loss when one feeder is compromised; an 8 h diesel hospital with a 6 h provider outage has zero loss.
- `test_control_never_raises_risk`: every action in `actions.json`, applied alone, gives `delta ≤ 0` (common random numbers).
- `engine/bench.py` (`make bench`): prints MC time, cascade time, `G` time, what-if p95 over 20 runs. Targets (§10.10): what-if p95 < 1.0 s; full startup compute < 20 s on a laptop. If missed, reduce `mc_trials` in `profiles.yaml` only after noting the SE impact (§2 row 3).

## Acceptance
- `pytest tests/test_fixture.py` passes every §16.1 row exactly (analytic) and within 3 SE (MC).
- `pytest tests/test_ranking_demo.py` green on `demo`.
- `make bench` meets the §10.10 targets or the deviation is recorded.
- `mypy --strict engine` clean; `engine/` has no imports from `api/`, `web/`, `llm/`, `ml/` (`tests/test_architecture.py` uses `importlib` + `ast` to enforce).

## Handoff → P4 / P5
Record: measured timings from `make bench`; whether `G` is exact for all 90 or approximate beyond top-N; the function signatures of `run`, `cascade`, `city_risk`, `gateway_values`, `run_whatif` (P4 wraps exactly these); the fixture's seed and trial count. Update `defects.md` (D-015…D-021 → VERIFIED with the test that proves each).
