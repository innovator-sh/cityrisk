# Principle 1: Measure first, build second

## The idea
Every assumption in a plan is a hypothesis. Before writing pipeline code, test the hypotheses that the
plan depends on. A number obtained in ten minutes of EDA can save a day of building the wrong thing.

## The procedure
1. **List the assumptions the plan makes.** Read the problem statement and any starter spec and write down
   every sentence of the form "we will use X because Y". Each Y is a hypothesis.
2. **For each hypothesis, define the one query that tests it.** Prefer a count, a rate or a distribution.
3. **Run the queries on the full data** (or a large stratified sample if the full data does not fit).
4. **Sort the results into three bins:**
   - *confirmed* → proceed;
   - *false* → change the plan, record it under "Findings that changed the plan";
   - *surprising and unrelated to the plan* → record it; it usually becomes a feature or a rule later.
5. **Write a "facts" file** (`reports/eda/facts.json` or the PROGRESS table) with every number, so later
   stages cite facts rather than recomputing or guessing.

## What "facts that change the plan" look like
| Type of fact | Example from the case study | Effect |
|---|---|---|
| A field is empty or useless | postal codes present in < 1% of records | dropped every postal-based key and feature |
| A field is deliberately perturbed | house numbers differ on 20–28% of true matches | mismatch became a soft feature, never a veto |
| An identifier is not unique | 47% of entities share their exact name | name alone proves nothing, address must decide |
| A structural constraint holds | every vendor record belongs to ≤ 1 entity (0 exceptions) | a hard one-to-one constraint in the decision layer |
| A partition is safe | 0 true pairs cross countries | search within country only (30× faster) |
| Scale is bigger than assumed | 24M records vs a spec written for 1M | chunked pipeline, cloud GPU for the neural model |
| Distribution shift | test has 24% more vendor records per entity | test-like validation, precision-oriented tuning |

## The "rulebook" technique (for any noisy data)
When the same real-world thing appears in several noisy forms, put known pairs side by side and catalogue
every kind of difference with its frequency:
- take a stratified sample of *known-equal* pairs (from labels, or from an exact key you trust);
- compute per-field agreement rates (exact, after lowercase, after stripping punctuation, after each
  candidate cleaning rule);
- diff the strings and count the edit types (character substitutions, dropped tokens, moved tokens,
  script changes, added junk);
- write the top patterns with their rates into a *rulebook*. The rulebook is the spec for cleaning **and**
  the recipe for data augmentation (generate synthetic hard examples by applying the vendor's own tricks).

The same idea applies beyond text: for sensors, diff paired readings; for images, compare paired captures
(brightness, crop, compression); for time series, compare the same event in two feeds (lag, scaling).

## Anti-patterns
- Building the full pipeline on a 1% sample and discovering the scale problem at the end.
- Trusting the problem statement's description of the noise instead of measuring it.
- Running EDA but not writing the numbers down, so nobody can cite them later.
- Only measuring what confirms the plan; measure what could *break* it.
