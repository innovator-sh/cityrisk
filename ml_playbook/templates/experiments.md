# Experiments log (one line per experiment; log rejects and failures too)

| date | change (vs which baseline) | primary metric ± paired std (folds positive) | secondary metric | verdict / notes |
|---|---|---|---|---|
| YYYY-MM-DD | baseline: <description> | 0.xxxxx ± 0.xxxxx | recall ceiling 0.xxxx | submission 1 |
| YYYY-MM-DD | + <change> | 0.xxxxx ± 0.xxxxx (5/5) | | kept: gain > paired std |
| YYYY-MM-DD | + <change> | 0.xxxxx (+0.0001) | | rejected: within noise |
| YYYY-MM-DD | <retrain / GPU run> | 0.xxxxx (−0.0015) | pair AP up | rejected: end-to-end metric down |
