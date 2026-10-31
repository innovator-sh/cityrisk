# Constraints: licences, model size, fair play, compute budget

Constraints are part of the problem statement. Encode them as rules the agent cannot break, and check them
at packaging time.

## Licence and size
- Approved licences: typically MIT, Apache-2.0, BSD. Check *each checkpoint's* licence page, not the
  family's reputation (some families mix licences by version; some "open" models have use restrictions).
- Parameter cap (e.g. ≤ 8B): count the checkpoint's parameters; quantisation does not change the count.
- Keep an **approved list** in `CLAUDE.md`; anything else requires a human decision and is logged.
- Record in the README: model id, use, licence, parameter count.

## Fair play
- No external data: no web lookups, APIs, geocoders, registries, downloaded datasets, or models pretrained
  on the forbidden data. Hand-written tables from general knowledge are fine; state this in the write-up.
- Offline inference after `pip install` and model download.
- Transductive use of *test text* (TF-IDF vocabulary, IDF) is usually allowed; test *labels* never exist.
- No hand-labelling of test data; no tuning on the public leaderboard.
- No country- / segment-specific branching when the rules say segments are an open set.

## Output contract
Exact header, separator, one row per unit, id format, no duplicates, empty convention, subset relations
between files (matches ⊆ candidates), "the candidate file is exactly what the model scored". Write the
validator into the pipeline; run the organiser's validator before every upload.

## Compute budget
- GPU hours available (free tiers reset weekly; verify the account can use GPU + internet).
- Laptop memory and disk; time per stage; a deadline-aware plan with the expensive steps early.
- Submission limits per day; one hypothesis per submission.
- Always keep a CPU-only path that produces a valid output (`--skip-gpu`).

## Packaging checks (automate them)
- [ ] both validators PASS on the exact files in the zip;
- [ ] no artifacts, weights > 50 MB, datasets, caches or `.git` in the package;
- [ ] `requirements.txt` pinned; no forbidden dependencies (geocoders, HTTP clients used for lookups);
- [ ] README reproduces both outputs from raw data; runtime / memory / seed stated;
- [ ] write-up numbers match `reports/ablation.md`; negative results included;
- [ ] licences and parameter counts listed;
- [ ] team names and date correct; the zip opens and its file list is what the spec asks for.
