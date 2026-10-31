# Spec <NN>: <phase name>

> Read `ml_playbook/<matching file>` and the previous phase's **Outputs** before starting.

## Goal (one sentence)

## Inputs (exact artifacts and schema from the previous phase)
- `artifacts/<...>.parquet`: columns <...>

## Steps
1. 
2. 
3. 

## Outputs (artifacts, schema, reports)
- `artifacts/<...>/part-*.parquet`: columns <...>
- `reports/<...>.md`: <what it contains>

## Acceptance checks (numbers and tests that must pass)
- [ ] <metric / rate> ≥ <value> on <which data>
- [ ] `python -m pytest tests/test_<phase>.py` passes
- [ ] validator / contract check PASS
- [ ] runtime ≤ <...>, peak RSS ≤ <...>, logged in PROGRESS.md
- [ ] PROGRESS.md and experiments.md updated

## Do not
- <the traps for this phase, e.g. "do not fit anything on validation folds", "do not filter by segment">

## If an assumption turns out false
Stop, record the fact under "Findings that changed the plan", propose the adaptation, ask the human.
