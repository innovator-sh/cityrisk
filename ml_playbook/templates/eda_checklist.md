# EDA checklist (tick each; write the number, not just the tick)

## Parse and scale
- [ ] row counts per file == expected; id uniqueness; id format
- [ ] bytes on disk; rows × cols; memory estimate; naive pair / window count
- [ ] 20 random rows printed per file, per segment

## Target
- [ ] balance / distribution; per segment
- [ ] set-size distribution (0, 1, 2, …, p99, max) if set-valued
- [ ] structural constraints with exception counts (one-to-one? cross-segment? transitive?)
- [ ] label integrity (referenced ids exist; no duplicates; no self-references)

## Fields
- [ ] completeness per field per segment; placeholder inventory
- [ ] cardinality; collision rate of candidate keys; precision of "same key ⇒ same entity"
- [ ] numeric quantiles, sentinels, unit mix; datetime ranges and timezone
- [ ] text lengths, scripts, case, digits, URLs / emails / handles; IDF table
- [ ] media manifests (resolution / fps / sample rate / duration) and corrupt-file counts

## Noise rulebook (paired data)
- [ ] per-field agreement ladder on known pairs (raw → each cleaning step)
- [ ] edit-type catalogue with rates per source × segment
- [ ] deliberate perturbations identified (keep as features, never as vetoes)

## Shift and leakage
- [ ] train vs test: units per query, completeness, lengths, unseen categories, vocabulary overlap
- [ ] duplicate rows across splits; features that could encode the label or the future

## Output
- [ ] `reports/eda/*.md` with counts and "Implication:" lines; `facts.json`
- [ ] "Findings that changed the plan" copied to PROGRESS.md
