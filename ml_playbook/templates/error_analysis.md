# Error analysis — <date>, artifact <path / git hash>

## Loss decomposition (validation, final decision layer)
| Kind | n units | loss share | note |
|---|---|---|---|
| perfect | | 0 | |
| false negatives only | | | |
| false positives only | | | |
| both | | | |
| all missed (empty prediction) | | | |
| singleton merged | | | |
| **total loss** (1 − metric) | | | |

Stage ceilings: retrieval oracle = <metric if every retrieved true item were kept>; decision oracle over
current candidates = <...>.

## Slices (loss share and n)
| Slice | n | metric | loss share |
|---|---|---|---|
| segment = … | | | |
| decisive score bucket = … | | | |
| decision reason = … | | | |
| field missing = … | | | |

## 20 random false positives
| unit | prediction | truth | decisive score | type (one phrase) |
|---|---|---|---|---|

## 20 random false negatives
| unit | prediction | truth | decisive score | type (one phrase) |
|---|---|---|---|---|

## Type counts and evidence
| type | count | evidence present in data? | candidate fix | ceiling | cost |
|---|---|---|---|---|---|

## Next experiments (ordered by expected gain per hour)
1. 
2. 
