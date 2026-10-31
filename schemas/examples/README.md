# Schema examples

One valid record per entity, used by `tests/test_schema_valid.py` and as a reference for P1 and P6.
They are illustrative only. Product data comes from the generator (P1) and the feed cache.
The vulnerability example uses CVE-2023-6448 with only the facts recorded in research.md §6.6 / §19
(CVSS 9.8, KEV added 2023-12-11, fix by upgrading VisiLogic). Its `kev_ransomware` value and its
null EPSS fields are placeholders until P1 reads the real values from `data/feeds/`.
