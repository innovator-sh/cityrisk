# ML Playbook: how to think through any machine-learning problem

A reusable knowledge base distilled from the Amazon ML Challenge 2026 (business entity resolution,
24M records, macro-F0.5 0.978 on the public leaderboard). It captures the *thinking* behind each stage,
not the code, so it applies to any domain: tabular, text, time series, images, audio, video, graphs.

**Who it is for:** you, and any coding agent (Claude Code or similar) you hand a new problem to.
Every file is written as a decision procedure: what to compute, what the numbers mean, what to do next.

## How to use it with a coding agent

1. Copy `ml_playbook/` into the new project (or point the agent at it).
2. Paste this into the agent's first message (or into `CLAUDE.md`):

   > Read `ml_playbook/README.md`, then `ml_playbook/00_principles/*` fully before touching data.
   > Then, for each stage you enter, read the matching file in `01_data/`, `02_models/` or `03_improve/`
   > and the modality file in `01_data/13_by_modality/`. Follow the checklists; record every measured
   > fact in `PROGRESS.md` (template in `templates/`) and every experiment in `reports/experiments.md`.
   > Stop and ask me whenever a fact contradicts an assumption of the plan.

3. Fill in `templates/problem_brief.md` for the new problem (metric, data, constraints, deadline). The agent
   should read it before proposing a plan.
4. Work in **phases with acceptance checks** (see `00_principles/05_working_with_a_coding_agent.md`).

## The core loop (memorise this)

```
1. Understand the METRIC and the RULES          -> what does "good" mean, what is forbidden
2. MEASURE the data before building anything    -> facts that change the plan
3. Build a LEAK-FREE validation that looks like the test
4. Build the SIMPLEST full pipeline end to end  -> a valid submission on day 1
5. Improve in a LOOP: error analysis -> hypothesis -> experiment -> paired comparison -> keep or reject
6. Package honestly: reproduce, document, log what did NOT work
```

Everything else in this playbook is detail on one of those six steps.

## Map of the playbook

| Folder | What it covers |
|---|---|
| `00_principles/` | the method: measure first, metric and objective, validation, scale and compute, working with an agent |
| `01_data/` | handling and IO, EDA, cleaning, missing values, duplicates, outliers, normalisation and standardisation, encoding, feature engineering, correlation and statistics, dimensionality reduction, visualisation, per-modality guides, linking preprocessing to the domain and the model |
| `02_models/` | how to choose a model family; tabular, NLP, vision / audio / video, deep learning in general, RL, classical and unsupervised, ensembles and cascades, the decision layer, constraints (licence, size, compute) |
| `03_improve/` | the improvement loop, error analysis, hyper-parameter tuning, fine-tuning deep models, calibration, stacking / vetoes / ensembles, train-test shift, when to stop, experiment logging |
| `04_case_study/` | the entity-resolution challenge, stage by stage, mapped onto the principles |
| `templates/` | `problem_brief.md`, `PROGRESS.md`, `experiments.md`, `spec_phase.md`, `eda_checklist.md`, `error_analysis.md` |

## Ten rules that carried the whole project

1. **Optimise the real metric, computed exactly as the organiser computes it.** Accuracy is meaningless on imbalanced data.
2. **Measure before building.** Every design choice must have a number behind it.
3. **Validation must be leak-free and test-like.** Group splits by the entity that is scored; reproduce the test's distribution.
4. **Compare experiments paired on the same folds.** Keep a change only when its gain beats the noise of the paired differences.
5. **Always have a valid submission.** A CPU-only end-to-end path that runs from raw data to output, with fallbacks when optional artifacts are missing.
6. **Scale-aware from the first line of code.** Chunk, stream, save intermediates as Parquet, log memory and time.
7. **Cheap models filter, expensive models judge.** A cascade (blocking → GBDT → neural re-ranker → decision maths) beats one big model at scale.
8. **The population is a feature.** How a record relates to *all* other records (reverse view, one-to-one constraints) is often the strongest signal.
9. **Turn probabilities into decisions with the metric's own maths**, not a global threshold.
10. **Write down what did not work.** Negative results save the next person days.
