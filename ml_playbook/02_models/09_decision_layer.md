# The decision layer: from probabilities to the metric-optimal output

A model outputs scores. The metric scores *decisions*. The layer between them is where large, cheap gains
live, and where most teams use a single global threshold and leave points on the table.

## Step 0: honest probabilities
Calibrate (isotonic / Platt on OOF, cross-fitted). Everything below assumes `p` is honest.

## Step 1: derive the optimal rule from the metric
| Metric | Optimal decision from calibrated p |
|---|---|
| accuracy | predict 1 if p ≥ 0.5 |
| cost-weighted errors (c_fp, c_fn) | predict 1 if p ≥ c_fp / (c_fp + c_fn) |
| F-beta per unit over a set of candidates | sort by p; for each prefix size k compute exact E[F-beta] (Poisson-binomial over the prefix and the rest); pick the best k, including k = 0 |
| precision@k / MAP@k | top-k by p; fill fewer than k when the tail p is below the metric's break-even |
| log-loss / Brier | output p as is (no decision) |
| expected business value | argmax over actions of Σ p(outcome) × value(outcome, action) |

The exact expected-F-beta prefix rule is vectorisable over millions of units (batch Poisson-binomial with
a bounded prefix length); a plug-in approximation (ratio of expectations) matched it to 4 decimals in the
case study, so use the plug-in as a cross-check.

## Step 2: add structural constraints the data proved
- **Many-to-one / one-to-one:** each candidate goes to its best query if it leads the runner-up by a margin;
  else to none. The constraint is only on the side where the fact holds (vendor-side only; an entity may
  legitimately have many matches, so Hungarian matching would be wrong).
- **Transitivity / clustering:** connected components on a thresholded graph, then cut; measure, because one
  wrong edge can merge two clusters.
- **Caps** (max matches per unit) from the label distribution (max 11, p99 8) when the metric or the audit
  rewards small sets.
- **Segment conservatism checks** for unseen segments: compare kept-set sizes and kept probabilities per
  segment; apply a segment floor only if the unseen segment is clearly more aggressive.

## Step 3: knobs and how to tune them
Typical knobs: probability shrink `p^gamma` (global optimism / pessimism), assignment margin, absolute
floor `p_min`, band and threshold of a veto, cap. Tune by coordinate descent on the validation metric,
two sweeps, with the paired per-fold rule; prefer the simpler value within noise; store the chosen value
and the measurement in the config.

## Step 4: ablate the layer itself
Report the metric for: naive threshold → + calibration → + shrink → + constraint → + expected-metric
selection → + veto → + floor → + cap. Each row justifies its existence or is removed. In the case study the
layer added +0.003 over the naive threshold and the veto another +0.0012 (+0.007 public).

## Step 5: audit the decisions
Per-unit reasons (`kept`, `assign_drop`, `below_expected_f`, `veto`) written to an artifact so error
analysis can slice by reason; distribution of kept-set sizes per segment; share of empty outputs vs the
known base rate.

## Traps
- Tuning the threshold on pair-level F1 when the metric is macro over units.
- Ignoring the "empty prediction" special case.
- Applying a margin rule to uncontested candidates (a real bug found by a regression test).
- Letting a veto *raise* probabilities (asymmetric metrics want asymmetric vetoes).
- Choosing the corner of a tuning grid instead of the middle of the plateau.
