# PROGRESS.md — living status (update after every phase and every experiment)

Legend: `[ ]` not started · `[~]` in progress · `[x]` done · `[!]` blocked / needs human decision

Last updated: <date time TZ> · Updated by: <who>

## Phase status
| # | Phase | Spec | Status | Where it runs | Key result |
|---|---|---|---|---|---|
| 00 | EDA + facts | specs/00 | [ ] | CPU | |
| 01 | Cleaning / normalisation | specs/01 | [ ] | CPU | |
| 02 | Retrieval / candidate generation | specs/02 | [ ] | CPU | recall ceiling = ?, candidates per unit = ? |
| 03 | Features + main model | specs/03 | [ ] | CPU | OOF metric = ? |
| 04 | Decision layer | specs/04 | [ ] | CPU | OOF metric = ? |
| 05 | Expensive model on the band | specs/05 | [ ] | GPU | band size = ?, delta = ? |
| 06 | Improvement loop | – | [ ] | both | |
| 07 | Packaging + write-up | specs/07 | [ ] | CPU | validators PASS? zip built? |

## Current best (validation)
| Config | Ceiling metric (retrieval) | Primary metric ± paired std | Secondary | Notes |
|---|---|---|---|---|

## Leaderboard submissions (log every one)
| # | Date/time | Archive + git hash | Local metric | Public | Notes |
|---|---|---|---|---|---|

## Dataset facts (from phase 00; later phases cite these)
- rows / units / ratios:
- target structure (balance, set sizes, constraints with exception counts):
- field usefulness (completeness, collisions):
- noise rulebook highlights:
- train/test shift measurements:

## Findings that changed the plan
- <date> — <fact with number> → <adaptation>

## Open issues / decisions needed from the human
- 

## Artifacts (path + schema in one line)
- 

## Runtime / peak memory per script
| Script | Split | Wall time | Peak RSS | Notes |
|---|---|---|---|---|

## GPU budget
| Account | Hours used | Hours left | Reserved for |
|---|---|---|---|
