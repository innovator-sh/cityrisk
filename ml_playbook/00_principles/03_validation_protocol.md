# Principle 3: A validation you can trust

A model is only as good as the test that says so. Most "we improved by 0.3" claims die here.

## 1. Choose the split unit
Split by the **unit the metric averages over and the unit that could leak**:
- entity-level prediction → group by entity (all its pairs / rows / images stay together);
- time series → split by time (train on past, validate on future), never randomly;
- users / patients / devices → group by that id;
- images of the same object or the same session → group by object or session;
- text from the same document or author → group by document or author.

Then **stratify** within groups by the things that matter to the metric: class, segment (country, source),
size bucket (number of true matches). Stratified group K-fold gives every fold the same mix.

## 2. Make the validation look like the test
Compare train and test on everything you can measure without labels:
- row counts and ratios (records per entity, items per user, images per class);
- field completeness, string lengths, vocabulary overlap, value ranges;
- unseen categories in test (a country, a device model, a product line);
- model-score distributions: the share of uncertain predictions in train-OOF vs test.

If they differ, **reshape the validation** so it matches. In the case study, test had 24% more vendor
records per entity (more distractors); hiding 20% of training entities from the population views made the
validation reproduce that density, and knobs re-tuned under it transferred better.

## 3. Prevent leakage at every fitted object
Anything *fitted* must be fitted on training folds only:
- encoders, scalers, imputers, target encoders, calibrators, feature selectors;
- vocabularies fitted on labels (TF-IDF on **text** of train+test is fine, target-based statistics are not);
- neural models: the entities they are trained on must be disjoint from the entities they later score for
  training the next stage (train on the *other* entities, score out-of-sample).
- Cross-fit anything that is stacked: out-of-fold predictions from model A become features of model B.

Signs of leakage: validation score far above the leaderboard; a single feature with implausible gain;
a feature that is a function of the label or of the row's future.

## 4. Compare experiments paired, not by raw std
Two configurations evaluated on the *same* folds are paired samples. The noise that matters is the standard
deviation of the **per-fold differences**, not the standard deviation of the fold scores (which mostly
measures how folds differ from each other and hides systematic gains).

Rule used in the case study: keep the more complex setting only if `mean(diff) > std(diff)` across folds
(and prefer the simpler setting otherwise). Also report "positive in k / K folds": a change that is positive
in 5/5 folds is real even when small; one that is +0.003 in one fold and −0.001 in four is noise.

## 5. Keep the validation stable
- Fix the folds once (`artifacts/folds.parquet`) and reuse them for every experiment.
- Fix seeds everywhere (numpy, random, torch, the GBDT's deterministic mode).
- Evaluate every ground-truth item, including ones an earlier stage dropped (blocking misses count as
  misses), so the score is the *end-to-end* score.

## 6. Cross-check with the leaderboard, in one direction only
Log every upload with its local score. Use the pairs (local, public) to check *direction* and *slope*:
- same direction, larger public gain → test is harder in the way your change addresses;
- opposite direction → your validation does not look like the test, fix the validation;
- never pick knobs by the public score.

## Template for the validation section of PROGRESS.md
```
Validation: K=5 stratified group folds by <unit>; strata = <class> x <segment>; N=<...> units.
Test-likeness adjustments: <what and why>.
Fitted objects and where they are fitted: <list>.
Comparison rule: paired per-fold differences, keep if mean > std and positive in >= 4/5 folds.
Leaderboard log: submissions/<timestamp>/{outputs, config, meta.json with git hash + local score}.
```
