# Experiment logging

If it is not logged, it did not happen, and it will be repeated.

## `reports/experiments.md` (one line per experiment)
```
| date | change | primary metric ± paired std | secondary metric | verdict / notes |
```
Rules: log rejects and failures; state the baseline compared against; include per-fold positivity when the
gain is small; link the artifact or config hash for anything shipped.

## `reports/ablation.md` (the story in rows)
Rows in build order: baseline → each component added → final; columns: primary metric, secondary metrics
(recall ceiling, precision, recall, singleton accuracy), public score when uploaded. Extra rows for rejected
alternatives and "not run: reason". This table is copied into the write-up.

## `PROGRESS.md`
Phase table, dataset facts, findings that changed the plan, submission log, artifact paths, runtime and
memory per script, GPU budget, open issues. Update after every phase and every experiment.

## `configs/default.yaml`
Every knob with a comment: the value, how it was chosen, the measurement. The config is the *executable*
form of the experiment log.

## `submissions/<timestamp>_<tag>/`
The exact output files, the config, `meta.json` (git hash, local metric, validators PASS), and later the
public score. Byte-identical reproduction of a previous submission is the test that nothing else changed.

## Backups
`artifacts/<phase>_backup/` before retrains; a one-line command to restore.

## Sanity habits
- A refactor that should not change outputs is verified byte-for-byte.
- A disabled feature reproduces the previous result exactly.
- A corrected mistake in the log is corrected in place with a note, never silently.
