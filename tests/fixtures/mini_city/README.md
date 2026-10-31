# mini_city — the research.md §16.1 oracle

Hand-checkable fixture for the engine (phase 2, test-first). **Do not edit the expected values in
`tests/test_fixture.py` to make a test pass** (repo rules).

| Node | ID | Role | Entry e | p_local (from EPSS) | Loss if down 24 h |
|---|---|---|---|---|---|
| A | `VHMI-001` | vendor HMI, `exposure_class=vendor` | 1.0 | 0.9 | 20 PHE |
| B | `PLC-001` | PLC, `ot` | 0 | 0.6 | 40 PHE |
| C | `PUMP-001` | pump station, `ot` | 0 | 0 (no vulns) | 60 PHE |
| H | `HOSP-001` | hospital, `corp_it` | 0 | 0 (no vulns) | 100 PHE |
| M | `MAIL-001` | mail server, `internet`, CVSS 10, no OT path | 1.0 | 0.3 | 10 PHE |

- **Entry weights:** `assumptions.yaml` here equals `config/assumptions.yaml` except
  `entry_weight: {internet: 1.0, vendor: 1.0, corp_it: 0.0, ot: 0.0}` (D-015). With research.md's `ot`
  weight 0.15, B would also be an entry point and P(B) would be 0.457, not 0.432. (Since D-101 the
  repo default for `ot` is also 0.0.)
- **p_local:** set through one CVE each, with EPSS overridden to 0.9 / 0.6 / 0.3; no KEV, no weaknesses,
  `edr=false`. The CVE IDs are real, non-KEV IDs from the feed cache (CVE-2020-28221, CVE-2020-7540,
  CVE-2015-9280). Only the EPSS values are fixture overrides.
- **Edge:** A→B `flat`, no MFA, unmonitored → f = seg_base[flat] = 0.8.
- **Dependencies:** B→C (control) and C→H (water), tolerance 0, every restore time 48 h (≥ horizon).
  With `lost_duration >= tolerance` (D-016), C and H go down in the same step as B: Impact({B}) = 40+60+100 = 200.
- **Losses:** `population_served = loss / 24` with `life_safety=0`, `icu_beds=0`, `txn_per_hr=0`, so
  loss = hours_lost × population over the 24 h horizon (pop_A = 20/24, etc.). Needs the `number` type (D-002).

Expected values (research.md §16.1):

| Quantity | Computation | Value |
|---|---|---|
| P(A), P(B), P(M) | 1.0×0.9; 0.9×0.8×0.6; 1.0×0.3 | 0.9, 0.432, 0.3 |
| Impact({B}) | 40+60+100 | 200 |
| CityRisk | 18 + 86.4 + 3 | 107.4 |
| Chain only (M uncompromisable) | 18 + 86.4 | 104.4 |
| Segment A→B (f = 0.1) | P(B) = 0.054; 18+10.8+3 | 31.8 (Δ −75.6, −70.4 %) |
| Patch M | 18+86.4+0 | 104.4 (Δ −3.0, −2.8 %) |
| Unidirectional A→B (f = 0) | 18+0+3 | 21.0 (Δ −86.4, −80.4 %) |
| G(A), G(B), G(M) | 107.4−3; 107.4−21; 107.4−104.4 | 104.4, 86.4, 3.0 |

Expected city risk here is Σ P(a)·Impact({a}) because the downstream sets {A}, {B,C,H}, {M} are disjoint;
that identity is specific to this fixture. The two-parent check and the E1 regression are array-level
tests in `tests/test_propagation.py` (D-017).
