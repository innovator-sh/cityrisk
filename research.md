# research.md — D3COY 1.0 · PS 03 · AI-Based Critical Infrastructure Cyber-Risk Prediction

Build "CityRisk": a seeded, 90-asset synthetic city (power, water, telecom, hospitals, transport, ICCC/IoT). Its risk engine combines KEV/EPSS feed priors, two dataset-trained anomaly models (HAI water process, MSU/ORNL grid), a Monte Carlo attack-reachability simulation and a time-stepped dependency cascade. It ranks fixes by how much *city-wide* risk they remove, not by CVSS.

## TL;DR

- **What to build:** Merge Draft A's rigour (two graphs, no leaky labels, time-split CVE model, held-out ML) with Draft B's scaffolding (FEED/MODEL/GRAPH badges, schemas, API, runbook). Fix five bugs in the drafts:
  - double-counted exploit probability;
  - a static impact formula;
  - a leaky stratified k-fold;
  - a wrong HAI process mapping;
  - a 2022 article cited for 2020 facts.

  The defaults are 90 assets, 5,000 MC trials and seed 42, and every size is a config value.
- **Why it wins with C-DAC judges:** Every number has a source class, and the fixture can be checked by hand:
  - city risk is 107.4;
  - segmenting one link removes 75.6 (70.4%);
  - patching the CVSS-10.0 decoy removes only 3.0 (2.8%).

  The code is offline-capable, Apache-2.0 and has pluggable data sources. It maps to the CERT-In Smart City Guidelines and to the CEA (Cyber Security in Power Sector) Regulations, 2026. Those regulations were notified 31 Jul 2026, take effect 1 Apr 2027 and require reporting within 6 hours. [indianinfrastructure](https://indianinfrastructure.com/2026/08/14/cea-notifies-cea-cyber-security-in-power-sector-regulations-2026/) [insightsonindia](https://www.insightsonindia.com/2026/08/17/central-electricity-authority-cyber-security-in-power-sector-regulations-2026/)
- **Datasets:**
  - HAI 21.03: GitHub icsdataset/hai, also on Kaggle, CC BY-SA 4.0, 78 points, inline per-process labels, no Git LFS. Its P3 water-treatment process drives the "Water Pump Station" replay. [github](https://github.com/icsdataset/hai)
  - MSU/ORNL Power System Attack Datasets: 15 files, about 5,000 rows each, 128 features plus a `marker` label. Used to tell grid attacks from natural faults. [arxiv](https://arxiv.org/pdf/2108.10990) [github](https://github.com/gmdidomenico77-dev/power_grid_project)
  - Split both by file, never randomly. [github](https://github.com/gmdidomenico77-dev/power_grid_project)

---

## 0. Agent brief and rules

### 0.1 Mission
- Build a working PS 03 prototype in 20 hours.
- Scope is PS 03 only.
- Must answer on screen: "why is this asset high risk?" and "how much does fixing X reduce overall risk?"

### 0.2 Hard rules
- Every number in UI/API carries a badge.
- `FEED`: from a cached feed; show name and fetch date.
- `MODEL`: from a trained model; show name and test metric.
- `GRAPH`: computed by the engine; show assumptions used.
- `ASSUMPTION`: a config value; show its key.
- `SYNTHETIC`: generated data.
- An LLM never produces numbers.
- Never train on labels made by our own generator.
- No external API calls at demo time. Feeds are cached to `data/feeds/`.
- Synthetic RFC1918 IPs only. No Shodan/Censys. No scanning.
- One seed from config (`seed: 42`). Same seed → byte-identical outputs.
- All sizes come from config profiles. No magic numbers.
- Write engine tests first. §16 fixture is the oracle.
- Never invent CVE IDs, ATT&CK IDs, section numbers or citations. Load IDs from cache; fail the test if missing.

### 0.3 Meaning of "risk"
- P(asset) = probability of compromise given a capable adversary campaign in the window. It is relative, not actuarial.
- Impact = person-hour-equivalents (PHE) of lost essential service within 24 h.
- City risk = expected PHE lost, computed jointly over Monte Carlo samples.

---

## 1. PS 03 → feature traceability

| PS 03 item | Module | Endpoint | UI panel | Test |
|---|---|---|---|---|
| Obj 1 Asset profiling + dependencies | `generator/` | `/assets`, `/assets/{id}`, `/graph` | Map, table, dependency graph | `test_schema_valid` |
| Obj 2 Vulnerability assessment | `feeds/`, `engine/likelihood.py` | `/assets/{id}` | Vulnerabilities tab | `test_kev_floor`, `test_default_creds_floor` |
| Obj 3 AI risk prediction | `ml/*`, `engine/attack_mc.py` | `/model-card` | Model card, MODEL badges | `test_time_split_no_leak`, `test_msu_group_split` |
| Obj 4 Prioritisation | `engine/risk.py` | `/assets?sort=gateway_value` | Top-10 list | `test_kev_vpn_outranks_cvss10_mail` |
| Obj 5 Dependency/impact | `engine/cascade.py` | `/cascade/{id}`, `/paths/{id}` | Cascade timeline, paths | `test_backup_tolerance` |
| Obj 6 Dashboard, changing threat levels | `engine/timeline.py`, `ml/replay.py` | `/timeline`, `/replay/*` | Threat chart, live replay | `test_hai_attack_raises_p` |
| Obj 7 Recommendations | `engine/planner.py`, `config/*.json` | `/plan`, `/whatif` | Plan, CVSS-first vs ours | `test_ot_no_patch_rule` |
| Explain why high risk | `engine/explain.py` | `/explain/{id}` | "Why" card | `test_explain_numbers_grounded` |
| Fix X reduces overall risk | `engine/whatif.py` | `/whatif` | What-if Δ | `test_fixture_segment_delta` |
| CERT-In context | `config/controls.json` | `/compliance/{id}` | Compliance chips | `test_controls_refs_whitelisted` |

---

## 2. Decision log (Draft A vs Draft B)

| # | Topic | A | B | Decision | Reason |
|---|---|---|---|---|---|
| 1 | Asset count | 60–80 | ~150 | **90** (`demo`); `city` 600; `state` 5,000 | All 6 PS sectors, one map, what-if < 1 s |
| 2 | Sectors | transport optional | rail, banks | Transport **required** (12); banks **off** | PS lists transport, not banks |
| 3 | MC trials | 2,000 | 10,000 | **5,000** (20,000 report mode) | SE at p=0.5: 0.0112 / 0.0071 / 0.0050 |
| 4 | Seed | 42 | 2020 | **42** | One seed |
| 5 | EDR factor | 0.8 | 0.7 | **0.8** | Both unsourced; less credit to controls |
| 6 | LR bins | 10 | 20 | **10** | Few attack windows per split |
| 7 | Segmentation | per edge | per asset | **Per edge** | A conduit property |
| 8 | Edge factor | seg×MFA×0.7 | 0.2/0.1/×1.5 | **seg_base × (mfa?0.3:1) × (monitored?0.7:1)**, all ≤ 1 | ×1.5 can exceed the cap |
| 9 | Exploit prob. | in P0 and edge | same | **Reach × exploit, sampled once per node** | Fixes E1 |
| 10 | Impact | cascade time | restore − backup | **Time-stepped cascade** | B's is a special case of A's |
| 11 | City risk | mean over MC | in MC loop | **Union of failed nodes per sample** | No double counting |
| 12 | Asset rank | P×Impact({a}) | similar | Keep as a view; **rank by gateway value G(a)** | Per-asset risks do not sum to city risk |
| 13 | CVE validation | time split | stratified 5-fold | **Time split, 365-day label horizon** | k-fold leaks the future |
| 14 | EPSS as feature | no | unclear | **No** | Leak |
| 15 | HAI version | unspecified | 21.03 | **21.03** | Per-process labels; no LFS |
| 16 | HAI mapping | boiler → pump | — | **P3 water treatment → Water Pump Stn-2** | P1 is the boiler |
| 17 | MSU split | held-out scenarios | held-out | **Leave-files-out** | Autocorrelated rows |
| 18 | Deep models | no | optional | **Cut** | Time risk |
| 19 | PageRank | no | cross-check | **Optional only** | Not a risk measure |
| 20 | Runtime LLM | — | explainer + RAG | **Optional, off**; template always | Correctness first |
| 21 | Hosting | — | Render + Vercel | **Laptop primary**; Render fallback with cache | Render free: 0.1 CPU, 512 MB, sleeps |
| 22 | Database | none | none | **In-memory** + `DataSource` interface | Fast now, scalable later |
| 23 | Mumbai hook | used | — | **Story only, with caveat** | Not in PS; attribution unproven |

---

## 3. Errata

- **E1 (A, B) Double counting.**
  - A uses P0 = p_local × exposure and t(u→v) = p_local(v) × edge.
  - For an entry node that also has a parent, noisy-OR treats two attempts on one vulnerability as independent.
  - Example: p_local 0.5, exposure 1, parent reach 1. A gives 0.75. Correct is 0.5.
  - Fix: P(v) = p_local(v) × Reach(v).
- **E2 (B) Static impact.** `pop·(t_restore − t_backup)` ignores when the provider fails and ignores the horizon. Replaced by §10.5.
- **E3 (B) Stratified k-fold on CVEs leaks the future.** Use a time split.
- **E4 (A) HAI mapping.** P1 is the boiler (Emerson Ovation). P3 is water treatment (Siemens S7-300). [github](https://github.com/icsdataset/hai)
- **E5 (A) Fixture.**
  - "Chain 104.4" is correct (18 + 86.4).
  - "Fix → 5.8 (−94.4%)" needs P(A) to fall from 0.9 to 0.05, and no such fix is defined.
  - See §16.
- **E6 (A) Mumbai "up to 18 h / 24 h".** The cited links are 2022 articles. PTI quotes the Maharashtra CMO: power restored in most areas within 3 to 3.5 hours. [deccanherald](https://www.deccanherald.com/amp/story/india%2Fmaharashtra-cm-orders-probe-into-power-outage-in-mumbai-900799.html) Remove 18/24 h.
- **E7 (A) KEV base rate "~0.3%".** Outdated. Empirical Security says EPSS v5 "now scores all 318,000-plus published CVEs"; 1,764 KEV entries / 318,000 ≈ 0.55%.
- **E8 (A) "Exposed RDP".** The guideline says "allowing remote connections to unauthorized computers" (west/central/north) and SNMP misconfiguration (south). [cert-in](https://www.cert-in.org.in/PDF/Guidelines_for_Smart_City_Infrastructure.pdf) Use that wording.
- **E9 (A) "CISA CPG 2.A".** CPG 2.0 was released 11 Dec 2025 and restructured the goals. [globalpolicywatch](https://www.globalpolicywatch.com/2025/12/cisa-releases-cybersecurity-performance-goals-2-0-for-critical-infrastructure/) [tandem](https://tandem.app/blog/updated-cisa-cybersecurity-performance-goals-cpgs) Cite "CPG 2.0" without goal IDs.
- **E10 (A) "CERT-In SBOM v2.0, CISG-2024-02".** Unverified. Cite Smart City §17 instead.
- **E11 (A) "CEA 2021 Art. 7 & 13".** Unverified. Cite the CEA Regulations 2026.
- **E12 (A) PwC/KPMG.** Unverified. Use the Gazette and the press listed in §22.
- **E13 (A) "Human error" (2 Mar 2021) and "8 GB".** Unverified. Verified instead: Ministry of Power, 1 Mar 2021, no impact on POSOCO functions; NCIIPC alert on 12 Feb 2021. [thewire](https://m.thewire.in/article/security/india-china-hackers-border-tension-power-grid-malware-recorded-future)
- **E14 (B) HAI "78 points".** Correct for 21.03 only. 22.04 and 23.05 have 86. [github](https://github.com/icsdataset/hai)
- **E15 (B) MSU "19.7 MB".** Unverified. Archives are `.7z`. [mdpi](https://www.mdpi.com/1996-1073/17/8/1965)
- **E16 (B) SWaT "3 working days".** Unverified. SWaT is licensed on request by iTrust (SUTD). [github](https://github.com/aaditya258/detection-aware-risk-ics)
- **E17 (B) "Matthews et al. (2021)".** Real: SciSec 2021, LNCS 13005, arXiv 2103.10212. The cyclic paper is TrustCom 2020, DOI 10.1109/TrustCom50675.2020.00030. [springer +2](https://link.springer.com/chapter/10.1007/978-3-030-89137-4_12)
- **E18 (A) "Replace 2021 Guidelines".** Lexology: the 2021 Guidelines were "expressly issued as an interim measure". [lexology](https://www.lexology.com/library/detail.aspx?g=ce55d26f-c1df-46e6-97c5-1c62ecd84387) Say "succeed".
- **E19 (B) ×1.5 unmonitored.** Can push a probability above its cap. All factors must be ≤ 1.

---

## 4. Architecture

### 4.1 Diagram
```
feeds/ fetch_*.py (dev time) ──▶ data/feeds/* + manifest.json (url, sha256, fetched_at)
generator/ (seed, profile) ──▶ DataSource adapters:
   AssetSource: SyntheticCity | CsvInventory | (future) CMDB/Postgres
   VulnSource: CachedFeeds | (future) scanner export
   TelemetrySource: HAIReplay | MSUReplay | (future) Kafka/MQTT
        ▼
engine/ (pure Python): likelihood → attack_mc → cascade → impact → risk (G, P10/P50/P90)
        → planner · timeline (LR update) · explain · provenance
        ▼
api/ FastAPI (pydantic v2, CORS allow-list, rate limit, X-Data-Provenance)
        ▼
web/ React+Vite+TS · react-leaflet · Cytoscape.js · Recharts · TanStack Query
ml/ (Kaggle) → models/*.joblib, lr_table.json, MODEL_CARD.md (read-only at runtime)
llm/ (optional) → prose only; validator strips ungrounded numbers
```

### 4.2 Extensibility
- `engine/` imports nothing from `api/` or `web/`.
- The engine API is plain functions on a `CityState`.
- New data source = one adapter class.
- `config/profiles.yaml` defines three profiles:
  - `demo`: 90 assets, 5k trials;
  - `city`: 600 assets, 5k trials;
  - `state`: 5,000 assets, 2k trials, sparse operations.
- Scale path (document only): Postgres/Neo4j adapter, RQ/Celery MC workers, Redis Streams/Kafka telemetry, numba/sparse MC above ~2,000 nodes.
- Sovereign/offline: no runtime external calls; checksummed caches; optional local LLM.
- The CEA Regulations 2026 (notified under Section 177 of the Electricity Act, 2003) require that all operational data, cloud hosting and system backups remain within India (Energetica India, 19 Aug 2026). Offline-first fits.

### 4.3 Licence
- **Apache-2.0** for our code: permissive, explicit patent grant, easy government reuse.
- Open decision: confirm with organisers/C-DAC.
- Do not commit HAI (CC BY-SA 4.0) or MSU (licence unverified) data.

---

## 5. Repo layout
```
cityrisk/  README.md LICENSE CLAUDE.md Makefile docker-compose.yml
  config/   assumptions.yaml profiles.yaml actions.json controls.json scenarios.yaml
  schemas/  asset|dependency|network_edge|vulnerability|vendor .schema.json
  data/     city/ feeds/ geo/ external/(gitignored)
  generator/ build_city.py sectors.py narrative.py
  feeds/    fetch_kev.py fetch_epss.py fetch_nvd.py fetch_attack_ics.py manifest.py
  engine/   state likelihood attack_mc cascade impact risk uncertainty planner whatif timeline explain provenance (.py)
  ml/       cve_model/ hai_anomaly/ msu_classifier/ replay.py lr_table.py notebooks/
  models/   (binaries gitignored) MODEL_CARD.md
  api/  llm/  web/  tests/fixtures/mini_city/  docs/
```

---

## 6. Data schemas and generator

### 6.1 Asset (`assets.json`)
- `asset_id` `^[A-Z]{2,4}-\d{3}$`; `name` (fictional).
- `sector` ∈ {power, water, telecom, health, transport, iccc_iot, it_support, finance(off)}.
- `asset_type` (e.g., plc, hmi, scada_server, vpn_gateway, jump_host, pump_station, hospital, signal_controller, cctv_vms, mail_server).
- `zone` ∈ {internet, dmz, corp_it, ot_l3, ot_l2, ot_l1}; `purdue_level` 0..5.
- `lat, lon` (jittered ≥ 300 m from real sites).
- `exposure_class` ∈ {internet, vendor, corp_it, ot}; `exposed_services: list[str]`.
- `os_firmware`, `vendor_id`, `cpe_list`.
- `weaknesses` ⊆ {default_creds, snmp_misconfig, remote_access_unrestricted, legacy_os, shared_vendor_creds, flat_it_ot}.
- `edr: bool`; `patchable: bool`; `patch_window_days ≥ 0`.
- `population_served ≥ 0`; `life_safety` 0..3; `icu_beds ≥ 0`; `txn_per_hr ≥ 0`.
- `restore_time_hours > 0`; `owner`; `provenance: dict[field → badge]`.

### 6.2 Dependency (`dependencies.csv`)
- `src` (provider), `dst` (consumer), `dep_type` ∈ {power, water, telecom, control, data}.
- `redundancy_group`: the group is lost only when all of its providers are down.
- `tolerance_hours`: backup duration for that group.
- Consumer fails when any required group is lost longer than its tolerance.

### 6.3 Network edge (`network_edges.csv`)
- Directed `src → dst`; `segmentation` ∈ {flat, vlan, firewalled, unidirectional}; `mfa`, `monitored`, `crosses_zone`: bool; `protocol`.

### 6.4 Vulnerability (`vulnerabilities.csv`)
- `asset_id`, `cve_id` (real, from cache), `cvss_base`, `cvss_vector`, `cvss_source` ∈ {NVD, CNA, CISA}.
- `epss`, `epss_percentile`, `epss_date`, `epss_model`.
- `in_kev`, `kev_date_added`, `kev_ransomware` ∈ {Known, Unknown}.
- `fix_available`, `fix_type` ∈ {patch, config, upgrade, none}; `p_source` ∈ {EPSS, KEV_FLOOR, MODEL, WEAKNESS_FLOOR}.

### 6.5 Vendor (`vendors.csv`)
- `vendor_id`, `name`, `remote_access`, `shared_creds`, `sbom_format` ∈ {SPDX, CycloneDX, none}.

### 6.6 Generator rules
- Deterministic from `seed` + `profile`.
- `demo` counts: power 20, water 16, telecom 10, health 12, transport 12, iccc_iot 14, it_support 6 = 90.
- Coordinates: synthetic, inside a Mumbai-like box. OSM is optional and must be renamed and jittered.
- Weaknesses follow CERT-In §2.3 findings.
- About 40 real CVEs from the cache. Vendor families: Siemens, Rockwell, Schneider, Unitronics, Fortinet, Palo Alto, Ivanti, Citrix. Assert each ID exists.
- Must include CVE-2023-6448 (Unitronics default admin password): CVSS 9.8, KEV 11 Dec 2023, linked to AA23-335A. [cisa](https://www.cisa.gov/sites/default/files/2023-12/aa23-335a-irgc-affiliated-cyber-actors-exploit-plcs-in-multiple-sectors-1.pdf) [exploit-intel](https://exploit-intel.com/vuln/CVE-2023-6448)
- Decoy: internet mail server with a CVSS 10.0 CVE and no OT path.
- Hospitals:
  - some are dual-fed with 24 h diesel;
  - others are single-fed with 4–12 h diesel.
- Seeded narrative, path 1: vendor VPN (shared creds, KEV CVE) → jump host (flat) → water SCADA HMI → Unitronics PLC (default creds) → pump station → 3 hospitals.
- Seeded narrative, path 2: vendor VPN → power SCADA → substations → telecom + traffic signals.
- Validate against `schemas/`. Abort on any violation.

---

## 7. Data feeds (fetch once, cache)

| Feed | Access | Notes | Status |
|---|---|---|---|
| CISA KEV | `https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json` | 1,764 entries (CISA page, 2026). [cisa](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) Ransomware-use field; validate against CISA's JSON schema | URL verified; field names checked at fetch |
| FIRST EPSS API | `https://api.first.org/data/v1/epss` | `cve` (comma list), `date` (since 2021-04-14), `days`, `epss-gt`, `epss-lt`, `scope=time-series`, `envelope`, `limit`, `offset`. No auth [brinqa](https://docs.brinqa.com/docs/connectors/first-exploit-prediction-scoring-system/) [first](https://api.first.org/epss/) | Verified |
| EPSS model | — | v5 since 15 Jun 2026; v4 from 17 Mar 2025. [secure](https://www.secure.com/blog/cybersecurity/epss-score-explained) Store `epss_model` | Verified |
| EPSS bulk CSV | daily CSV.gz | Exact URL not verified; use API batches of 100 | Unverified |
| NVD CVE API 2.0 | `https://services.nvd.nist.gov/rest/json/cves/2.0` | 5 req/30 s without key; 50/30 s with key (`apiKey` header); 2,000 per page | Verified | [github](https://github.com/wazuh/wazuh/issues/16555) [dev](https://dev.to/ayinedjimi-consultants/how-to-scrape-and-parse-cve-data-from-nvd-api-v2-3p0p)
| ATT&CK for ICS | MITRE `attack-stix-data`, `ics-attack` | Load IDs from STIX | Path not re-verified |
| CISA ICS advisories | `https://www.cisa.gov/news-events/ics-advisories/` | e.g., ICSA-23-348-15 | Verified; CSAF repo path unverified |

- `feeds/manifest.py` writes {name, url, fetched_at, sha256, record_count, model_version}.
- FEED badges read the manifest.
- NVD enrichment backlog 2024–26: not verified. Fall back to CNA CVSS.

---

## 8. Datasets for beginners

### 8.1 HAI (HIL-based Augmented ICS) Security Dataset
- **What:** labelled ICS time series from a testbed run by The Affiliated Institute of ETRI, South Korea. [github](https://github.com/icsdataset/hai)
- **Processes:**
  - P1: boiler (Emerson Ovation DCS);
  - P2: turbine (GE Mark VIe);
  - P3: water treatment (Siemens S7-300);
  - P4: HIL simulation (dSPACE SCALEXIO). [github](https://github.com/icsdataset/hai)
- **Where:** `https://github.com/icsdataset/hai`; Kaggle `https://www.kaggle.com/datasets/icsdataset/hai-security-dataset`.
- **Licence:** README says CC BY-SA 4.0. The metadata table says CC BY 4.0. [github](https://github.com/icsdataset/hai) Follow CC BY-SA. Cite DOI 10.1145/3474718.3474719.

| Version | Points | Normal | Attack | Notes |
|---|---|---|---|---|
| 20.07 | 59 | 177 h, 225 MB | 38 attacks, 123 h, 181 MB | oldest |
| **21.03 (use)** | **78** | train1–3: 352 h, 471 MB | test1–5: **50 attacks**, 112 h, 205 MB | `attack`, `attack_P1..P3`; gzip CSV |
| 22.04 | 86 | 279 h, 534 MB | 58 attacks, 100 h, 196 MB | no per-process labels; Git LFS |
| 23.05 (+HAIEnd) | 86 (225) | 249 h, 495 MB | 52 attacks, 79 h, 157 MB | separate labels; Git LFS |

- **Format:** CSV with 1 row per second. First column is `time`; then tag columns (e.g., `P1_B2004`); label columns last. [github](https://github.com/icsdataset/hai)
- **Download:** `git clone https://github.com/icsdataset/hai` then `gunzip hai-21.03/*.gz`. [github](https://github.com/icsdataset/hai) On Kaggle, add the dataset; files appear under `/kaggle/input/`.
- **Load:** `pd.read_csv(path, parse_dates=['time'])`. Drop label columns from features.
- **Split:**
  - train files (all normal) → fit;
  - test1–3 → LR table;
  - test4–5 → held-out test.
- **Features:** P3 tags plus P4 tags that feed P3. 60 s windows, 10 s stride. Per tag: mean, std, min, max, last − first.
- **Window label:** max of `attack_P3`.
- **Metrics:** PR-AUC, recall at fixed precision. Authors recommend eTaPR. [github](https://github.com/icsdataset/hai) Add it if time allows.

### 8.2 MSU/ORNL Power System Attack Datasets
- **What:** simulated transmission data (Adhikari, Pan, Morris; MSU + ORNL; README 15 Apr 2014). 2 generators, 4 relays/PMUs (R1–R4), breakers. [github +2](https://github.com/disesdi/ics_ensemble)
- **Scenarios:** 37 = 28 attack + 8 natural faults + 1 no-event. [impactcybertrust](https://impactcybertrust.org/dataset_view?idDataset=1290)
- **Attacks:** remote tripping command injection, relay setting change, false data injection. [arxiv](https://arxiv.org/pdf/2503.00358)
- **Where:**
  - `https://sites.google.com/a/uah.edu/tommy-morris-uah/ics-data-sets`;
  - README `http://www.ece.uah.edu/~thm0009/icsdatasets/PowerSystem_Dataset_README.pdf`;
  - archive e.g., `.../icsdatasets/triple.7z`;
  - IMPACT DS-1290 (DOI 10.23721/100/1504332);
  - Kaggle `https://www.kaggle.com/datasets/bachirbarika/power-system`.
- **Formats:** binary and three-class in CSV; multiclass in ARFF. [impactcybertrust](https://impactcybertrust.org/dataset_view?idDataset=1290)
- **Size:** 15 files × about 5,000 rows = 78,377 rows. [github](https://github.com/gmdidomenico77-dev/power_grid_project) MB size unverified.
- **Columns:** 128 features + `marker`.
  - 116 PMU columns (4 × 29), e.g., `R1-PA1:VH`.
  - 12 log columns: `control_panel_log1..4`, `snort_log1..4`, `relay_log1..4`. [mdpi](https://mdpi.com/1996-1073/15/1/212/htm) [nature](https://www.nature.com/articles/s41598-025-88054-9.pdf)
- **Balance (three-class):** Attack 71.02%, Natural 23.36%, No Event 5.62%. [arxiv](https://arxiv.org/pdf/1912.03589) Read the exact `marker` strings from the file.
- **Licence:** unverified. Do not redistribute.
- **Pitfalls:**
  - Rows are autocorrelated, so split by file (12 train / 3 test, or StratifiedGroupKFold).
  - Impedance columns contain `inf`: set to NaN, then cap at the train 99.9th percentile.
  - Labels are system-wide. [github](https://github.com/gmdidomenico77-dev/power_grid_project)
- **Model:** RandomForest (XGBoost if time). Three-class. Macro-F1 on held-out files.
- **Product use:** replay as "Substation-07 relay". P(attack) feeds the LR update.

### 8.3 Alternatives
- HAI 23.05 via Kaggle if GitHub LFS fails.
- BATADAL, Edge-IIoTset and CIC IoT 2023 were not verified in this pass.
- SWaT/WADI need an access request, so they are not feasible in 20 h.
- If no dataset loads, use synthetic telemetry labelled `SYNTHETIC`, disable MODEL badges and claim no ML metrics.

---

## 9. ML components

### 9.1 CVE exploitation classifier
- **Label:** added to KEV within 365 days of publication.
- **Base rate:** about 0.55%.
- **Features:** CVSS vector parts, base score, top-30 CWE, vendor family (top-50 + other), ICS flag, reference count, exploit-ref tag, age capped at 365 days.
- **Never use:** EPSS, KEV dates or any post-publication signal.
- **Split:** train 2019–2022, validate 2023, test 2024.
- **Model:** logistic regression, then XGBoost (`scale_pos_weight`), plus SHAP.
- **Metrics:** PR-AUC vs base rate, recall at precision 0.5, calibration plot.

### 9.2 HAI anomaly detector
- IsolationForest on standardised windows, with optional PCA (95% variance).
- Train on normal data only.
- Gate: held-out PR-AUC must beat the positive rate. Otherwise show "MODEL unavailable".

### 9.3 MSU classifier
- As in §8.2. Smooth P(attack) with a 10-row rolling mean.

### 9.4 Likelihood-ratio table
- Take 10 quantile bin edges from normal validation scores.
- LR_b = ((n_att,b+1)/(N_att+10)) / ((n_norm,b+1)/(N_norm+10)).
- Clip LR to [0.5, 20].
- Save edges, LRs, counts and split to `lr_table.json`.

### 9.5 Model card
- Per model: data and licence, version, split, metrics, failure modes, and "not for operational use".

### 9.6 Not built
- City-breach classifier, GNN, digital twin, deep autoencoders.

---

## 10. Algorithms (corrected)

### 10.1 Vulnerability likelihood
- p_v = EPSS(v), or MODEL(v) if there is no EPSS.
- KEV → p_v = max(p_v, 0.85). KEV ransomware Known → p_v = max(p_v, 0.95).
- EPSS is 30-day in-the-wild exploitation probability. [tech-insider](https://tech-insider.org/epss-score-vs-cvss-vs-cisa-kev-vs-ssvc-2026/) Using it as an exploitability proxy is an assumption.

### 10.2 Local exploit probability
- vuln_p = 1 − Π(1 − p_v).
- Weakness floors: default_creds 0.6, snmp_misconfig 0.6, remote_access_unrestricted 0.5, shared_vendor_creds 0.6.
- p_local = max(vuln_p, floors). If EDR: ×0.8. Cap at 1.

### 10.3 Attack reachability (Monte Carlo)
- Entry weight e(a): internet 1.0, vendor 0.7, corp_it 0.4, ot 0.15.
- Edge factor f = seg_base × (mfa?0.3:1) × (monitored?0.7:1).
- seg_base: flat 0.8, vlan 0.5, firewalled 0.1, unidirectional 0.
- Per trial:
  - entry_ok[a] ~ Bern(e(a));
  - exploit_ok[a] ~ Bern(p_local(a)), drawn once per node;
  - edge_ok ~ Bern(f), drawn once per edge.
- Compromised = exploit_ok nodes reachable from (entry_ok ∧ exploit_ok) seeds via edge_ok edges through exploit_ok nodes.
- P(a) = mean over trials.
- This is site/bond percolation. It handles cycles, in the spirit of stochastic simulation for cyclic BAGs (Matthews et al. 2020/2021). [researchgate](https://www.researchgate.net/publication/350860885_Cyclic_Bayesian_Attack_Graphs_A_Systematic_Computational_Approach) [arxiv](https://arxiv.org/abs/2103.10212)
- Tree check: P(v) = p_local(v) × [1 − (1−e(v))·Π(1 − P(u)·f(u→v))]. Exact only for independent parents.
- Vectorise a [trials × V] boolean matrix over a sparse adjacency, up to `max_hops` 12.
- Top-3 paths: `shortest_simple_paths` on weight −log(f·p_local).
- ATT&CK tags are loaded from STIX. Candidates to look up: T0883, T0812, T0859, T0886, T0866, T0831. They are not re-verified; tests assert they exist.
- Poolsappasit, Dewri and Ray (IEEE TDSC 9(1):61–74, 2012) use attribute-level BAGs with AND/OR tables. [semanticscholar](https://www.semanticscholar.org/paper/Dynamic-Security-Risk-Management-Using-Bayesian-Poolsappasit-Dewri/8b1e3096a623bcdbbb485f3a6e7ec15efa318e24) [researchgate](https://www.researchgate.net/publication/224244206_Dynamic_Security_Risk_Management_Using_Bayesian_Attack_Graphs) Ours is host-level OR-only. AND preconditions are ignored in v1.

### 10.4 Anomaly update ("changing threat levels")
- Each tick: score → bin → LR.
- odds' = odds(p_local) × LR, using the rolling max LR over 5 ticks.
- Recompute city risk with common random numbers.

### 10.5 Cascade (H = 24 h, step 0.25 h)
- A compromised asset is down from 0 to restore_time_hours.
- A group is lost at t if all its providers are down at t.
- A consumer goes down after any required group stays lost longer than tolerance_hours.
- A consumer comes back up when all its groups are back.
- Fixed point within each step. Cycles are handled by stepping.
- hours_lost(n) = down-time within [0, H].

### 10.6 Impact
- loss(n) = hours_lost × [pop·(1 + 2·life_safety) + icu·icu_weight + txn·econ_weight]. Unit: PHE.
- Impact(S) = Σ loss over the union of down nodes. Each node is counted once.

### 10.7 Risk
- CityRisk = mean over trials of Impact(cascade(compromised_k)).
- R(a) = P(a) × Impact(cascade({a})). Drawer view only. Never summed.
- **G(a) = CityRisk − CityRisk(a uncompromisable), with common random numbers. The ranking uses G.**
- Deduplicate compromised sets before running the cascade.

### 10.8 Uncertainty
- 40 outer draws:
  - p_local and f ~ Beta (mean as set, concentration 20);
  - backup × U(0.7, 1.3).
- 1,000 inner trials per draw.
- Report P10/P50/P90. Run on demand and cache.
- Confidence:
  - High = KEV + exposed;
  - Medium = EPSS only;
  - Low = MODEL/SYNTHETIC.

### 10.9 Planner
- OT rule: if `patchable` is false or `patch_window_days` > 30, no patch. Offer segment, mfa, monitor, disable_service or remove_exposure instead.
- Greedy: pick max ΔCityRisk / effort_hours, apply, recompute. Stop at budget (default 40 h).
- Baseline: patch by descending CVSS (OT rule applies), same budget.
- Urgency bands from G percentiles: top 5% → 24 h, next 15% → 7 d, rest → 30 d.

### 10.10 Runtime budget (targets, to be measured)
- 90 nodes, about 260 network edges, about 150 dependency edges.
- MC: 5,000 × 260 × ≤ 12 hops ≈ 15.6 M vectorised boolean operations.
- `/whatif` p95 < 1.0 s on a laptop.
- Planner < 20 s, precomputed at startup.
- Render free tier (0.1 CPU): serve precomputed results.

---

## 11. `config/assumptions.yaml` (all ASSUMPTION unless noted)
```yaml
seed: 42
profile: demo
horizon_hours: 24
cascade_step_hours: 0.25
mc_trials: 5000            # SE <= 0.0071
mc_trials_report: 20000
max_hops: 12
kev_floor: 0.85
kev_ransomware_floor: 0.95
weakness_floor:
  default_creds: 0.6               # cf. CISA AA23-335A
  snmp_misconfig: 0.6              # CERT-In 20-city study (south)
  remote_access_unrestricted: 0.5  # CERT-In 20-city study (west/central/north)
  shared_vendor_creds: 0.6
edr_factor: 0.8
entry_weight: {internet: 1.0, vendor: 0.7, corp_it: 0.4, ot: 0.15}
seg_base: {flat: 0.8, vlan: 0.5, firewalled: 0.1, unidirectional: 0.0}
mfa_factor: 0.3
monitored_factor: 0.7
life_safety_multiplier: 2.0
icu_weight: 3.0       # PHE per ICU bed-hour
econ_weight: 0.01     # PHE per transaction-hour
lr_bins: 10
lr_clip: [0.5, 20]
uncertainty: {outer_draws: 40, inner_trials: 1000, beta_concentration: 20, backup_jitter: [0.7, 1.3]}
planner: {budget_hours: 40, ot_patch_window_max_days: 30}
urgency_bands: {h24: 0.05, d7: 0.20}
```
- Shown read-only in the UI. `PUT /api/assumptions` changes them for the session only.

---

## 12. Actions and controls

### 12.1 `actions.json` (effort hours are ASSUMPTIONS)
- `patch_cve` (vuln, 4 h, OT rule applies).
- `enable_mfa` (edge, 3 h).
- `remove_default_creds` (asset, 1 h).
- `remove_exposure` (asset, 2 h).
- `segment` (edge, 6 h, → firewalled).
- `unidirectional_gateway` (edge, 16 h).
- `disable_service` (asset, 1 h).
- `monitor` (edge, 2 h).
- `backup_upgrade` (dependency, 8 h, tolerance +12 h).

### 12.2 `controls.json` (verified references only)
| Action | References |
|---|---|
| segment, unidirectional_gateway | CERT-In Smart City §4.4 "Network segmentation and isolation strategies" (mentions data diodes/air gaps), §5; CEA Regulations 2026 (OT isolated from IT/internet); ACSC-led "Principles of operational technology cyber security" (Oct 2024) [cisa +2](https://www.cisa.gov/resources-tools/resources/principles-operational-technology-cyber-security) |
| enable_mfa | CERT-In Smart City §6.1 "Implement Multi-Factor Authentication (MFA)" [cert-in](https://www.cert-in.org.in/PDF/Guidelines_for_Smart_City_Infrastructure.pdf) |
| remove_default_creds | CERT-In Smart City §5, §6, §9.4; CISA AA23-335A [cert-in](https://www.cert-in.org.in/PDF/Guidelines_for_Smart_City_Infrastructure.pdf) [cisa](https://www.cisa.gov/sites/default/files/2023-12/aa23-335a-irgc-affiliated-cyber-actors-exploit-plcs-in-multiple-sectors-1.pdf) |
| remove_exposure, disable_service | CISA AA23-335A; CERT-In Smart City §2.3 |
| patch_cve | CERT-In Smart City §9.4 "Vulnerability management", §18 [cert-in](https://www.cert-in.org.in/PDF/Guidelines_for_Smart_City_Infrastructure.pdf) |
| monitor | CERT-In Smart City §8.5 (logs per CERT-In Directions 28 Apr 2022), §16 [cert-in](https://www.cert-in.org.in/PDF/Guidelines_for_Smart_City_Infrastructure.pdf) |
| backup_upgrade | CERT-In Smart City §11 |
| asset inventory | CISA et al. "Foundations for OT Cybersecurity: Asset Inventory Guidance for Owners and Operators" (13 Aug 2025) [nsa](https://www.nsa.gov/Press-Room/Press-Releases-Statements/Press-Release-View/Article/4273440/nsa-joins-cisa-and-others-to-share-ot-asset-inventory-guidance/) |
| incident draft | CERT-In Smart City §15; CEA Regulations 2026: CSIRT-Power + CERT-In within 6 h (cyber sabotage: 24 h) [indianinfrastructure](https://indianinfrastructure.com/2026/08/14/cea-notifies-cea-cyber-security-in-power-sector-regulations-2026/) |
| vendor actions | CERT-In Smart City §17 "Supply Chain Security, Vendor Management and SBOM" [cert-in](https://www.cert-in.org.in/PDF/Guidelines_for_Smart_City_Infrastructure.pdf) |

- Not re-verified (tag `UNVERIFIED` if used): NIST CSF 2.0 PR.AA/ID.AM/ID.RA/DE.CM; IEC 62443-3-3 SR 1.1; CPG 2.0 goal IDs; CERT-In Directions 6 h/180-day details.

---

## 13. API (FastAPI, prefix `/api`)
- `GET /health` → status, version, profile, seed, manifest hash.
- `GET /city` → sector counts, CityRisk (P50 + band), top 5 by G.
- `GET /assets?sector=&sort=gateway_value|p|impact&limit=`.
- `GET /assets/{id}` → record, vulns, weaknesses, P, G, R, paths, controls.
- `GET /graph?kind=dependency|network` → Cytoscape JSON.
- `GET /paths/{id}?k=3` → paths with ATT&CK tags.
- `GET /cascade/{id}` → down-node time series, 0–24 h.
- `POST /whatif` {actions, assumption_overrides} → before, after, Δ, Δ%, changed assets.
- `POST /plan` {budget_hours} → ordered actions and both curves.
- `GET /uncertainty` → P10/P50/P90 (cached).
- `GET /timeline`; `POST /replay/start` {source: hai|msu, file, speed}; `GET /replay/stream` (SSE).
- `GET /scenario/{vendor_compromise|iot_botnet|insider_sldc}`.
- `GET /explain/{id}`; `GET /compliance/{id}`.
- `GET /report/incident-draft/{id}` → fields + 6 h clock. Not legal advice.
- `GET /model-card`; `GET|PUT /assumptions` (session).
- Cross-cutting: pydantic v2, CORS allow-list, 60 req/min, `X-Data-Provenance` header.

---

## 14. Dashboard
- Header: CityRisk P50 (P10–P90), trend, threat level, profile, seed, feed dates.
- Map (react-leaflet): colour by G decile; click opens drawer. Offline/static basemap by default. OSM/CARTO tile terms not re-checked.
- Priority list: top 10 by G with P, urgency, confidence, badges.
- Graph (Cytoscape): dependency/network toggle; highlight the cascade.
- Drawer tabs: Overview, Vulnerabilities, Paths, Cascade, Why, Fixes (Δ city risk).
- What-if panel with a live Δ%.
- Plan chart (Recharts): risk removed vs effort, ours vs CVSS-first.
- Threat timeline with anomaly and KEV markers.
- Model card and assumptions panels.
- `<Badge kind detail/>` on every number.

---

## 15. Optional LLM explainer
- Off by default. The Jinja2 template is always available.
- Input: JSON facts (P, G, top path, KEV, cascade victims, best action and Δ).
- Output: `{summary, why[], fix}`. Temperature 0, ≤ 200 words.
- Validator:
  - every number in the output must match an input value;
  - otherwise drop the sentence;
  - if more than 1 sentence is dropped, use the template.
- Sovereign option: a local open-weight model.
- A Claude Pro/Max plan covers Claude Code, not a runtime API key. Budget a key separately.
- Compliance uses `controls.json`, not RAG.

---

## 16. Tests and verified fixture

### 16.1 `mini_city` oracle
- **Nodes:**
  - A: vendor HMI, e = 1.0, p_local 0.9;
  - B: PLC, p_local 0.6;
  - C: pump station;
  - H: hospital;
  - M: mail server, e = 1.0, p_local 0.3, CVSS 10, no OT path.
- **Edge:** A→B flat, no MFA, unmonitored → f = 0.8.
- **Dependencies:** B→C→H, tolerance 0, restore ≥ horizon.
- **Losses (PHE):** A 20, B 40, C 60, H 100, M 10.

| Quantity | Computation | Value |
|---|---|---|
| P(A) | 1.0×0.9 | 0.9 |
| P(B) | 0.9×0.8×0.6 | 0.432 |
| P(M) | 1.0×0.3 | 0.3 |
| Loss if B falls | 40+60+100 | 200 |
| CityRisk | 18 + 86.4 + 3 | **107.4** |
| Chain only | 18 + 86.4 | 104.4 |
| Segment A→B (f=0.1) | P(B)=0.054; 18+10.8+3 | **31.8** (Δ 75.6, −70.4%) |
| CVSS-first: patch M | 18+86.4+0 | **104.4** (Δ 3.0, −2.8%) |
| Unidirectional A→B | 18+0+3 | 21.0 (Δ 86.4, −80.4%) |
| G(A), G(B), G(M) | 107.4−3; 107.4−21; 107.4−104.4 | 104.4; 86.4; 3.0 |

- **Two-parent check:** X has parents A (P 0.9, f 0.8) and M (P 0.3, f 0.5); p_local 0.5.
  - Reach = 1 − 0.28×0.85 = 0.762, so P(X) = 0.381.
  - MC with N = 20,000 must land within ±0.015.
- **E1 regression:** e = 1, p_local 0.5, parent P·f = 1 → P = 0.5 (not 0.75).

### 16.2 Test list
- Fixture: analytic values exact; MC within 3 SE.
- KEV VPN outranks the CVSS-10 mail server.
- MFA beats an unreachable CVSS patch.
- Removing all IT↔OT edges drops OT loss to ≤ 1% of baseline.
- A dual-fed hospital with 24 h diesel has zero loss when one feeder falls.
- 8 h diesel and a 6 h provider outage → 0 loss.
- Adding a control never raises CityRisk (common random numbers).
- P10 ≤ P50 ≤ P90.
- Same seed → byte-identical outputs.
- No time-split leak; no EPSS/KEV features.
- MSU split: no file appears in both train and test.
- Anomaly PR-AUC > positive rate.
- HAI attack replay raises P.
- A fake number is stripped from the explainer.
- Control references are whitelisted.
- ATT&CK IDs exist in STIX; CVEs exist in the cache.
- Smoke test every endpoint; `/whatif` p95 < 1.0 s.

---

## 17. 20-hour build plan

### 17.1 Roles (default 3)
- **M (ML):** datasets, Kaggle, models, LR tables, model card.
- **B (backend + security):** generator, feeds, engine, API, tests.
- **F (frontend + LLM):** React, badges, charts, map, explainer, runbook.

### 17.2 Phases
| Hours | M | B | F | Checkpoint |
|---|---|---|---|---|
| 0–1 | Attach HAI + MSU on Kaggle | Repo, CLAUDE.md, schemas, config | Vite scaffold, Badge | Builds |
| 1–4 | HAI windows + IsolationForest | Generator + feed cache | Map + table (mock) | — |
| 4–8 | MSU RF (file split); LR tables | likelihood, attack_mc, fixture green | Drawer, graph | **H6: fixture passes; city renders** |
| 8–12 | CVE model + card | cascade, impact, risk, G, /whatif | What-if panel | **H12: end-to-end what-if** |
| 12–15 | replay + SSE | planner, baseline, /plan, /timeline | Plan chart, timeline, replay | — |
| 15–17 | Metrics; MODEL badges | uncertainty, explain, compliance | Explainer; optional LLM | — |
| 17–19 | Demo data | CORS, rate limit, cache, Docker | Polish; backup video | **H19: freeze** |
| 19–20 | Rehearse | Rehearse | Rehearse | Ready |

### 17.3 Cut order if late
1. LLM.
2. Uncertainty bands.
3. CVE model (use EPSS/KEV only).
4. MSU classifier.
5. Map tiles.
6. Render deploy.

### 17.4 Never cut
- Fixture tests.
- Badges.
- G ranking.
- What-if Δ.
- CVSS-first vs ours chart.
- HAI replay changing P.
- Limitations slide.

### 17.5 Claude Code phase prompts
- **P0:** "Read research.md §0, §4–6, §11. Create §5 layout, Apache-2.0 LICENSE, CLAUDE.md from §0.2, pydantic + JSON Schemas for §6, configs from §11–12. Accept: `make test` runs; sample asset validates; no network calls outside `feeds/`."
- **P1:** "Implement `feeds/` (§7) and `generator/` (§6.6). Accept: 90 assets with exact sector counts; all CVEs in cache; CVE-2023-6448 and the CVSS-10 decoy present; two runs byte-identical."
- **P2:** "Write §16.1 tests first, then §10.1–10.3 and §10.5–10.7. Accept: all fixture values; MC within 3 SE; E1 regression; `/whatif` p95 < 1 s."
- **P3:** "Kaggle notebooks for §8–9 (HAI 21.03 P3; MSU three-class, file-grouped). Export models, `lr_table.json`, MODEL_CARD.md. Accept: split tests pass; PR-AUC > base rate; no leakage."
- **P4:** "Implement §13. Accept: all smoke tests pass; every numeric field has provenance."
- **P5:** "Implement §10.4, §10.8–10.9, /plan, /timeline, SSE replay. Accept: greedy beats CVSS-first at 40 h; HAI attack raises Water Pump Stn-2 P; OT rule test passes."
- **P6:** "Build §14. Accept: badge on every number; what-if updates < 1.5 s; both plan curves shown."
- **P7:** "Implement §15 template-first, LLM behind an env flag. Accept: grounding test passes; works with LLM off."
- **P8:** "Precompute caches, Docker compose, runbook (§18), limitations (§20). Accept: first render < 10 s locally; works with Wi-Fi off."

---

## 18. Demo script (4 min, for C-DAC scientists)
- **0:00 Hook (story only):**
  - "On 12 Oct 2020, Mumbai's grid failed around 10 am. Suburban trains were held from 10:05. Power returned in most areas within about 3 to 3.5 hours." [tribuneindia](https://www.tribuneindia.com/news/nation/major-power-cut-across-mumbai-due-to-grid-failure-154650/amp) [deccanherald](https://www.deccanherald.com/amp/story/india%2Fmaharashtra-cm-orders-probe-into-power-outage-in-mumbai-900799.html)
  - "A cyber cause was alleged but never officially established. We use it only to show how one failure cascades."
- **0:30 Problem:** "CVSS ranks bugs. It does not say which bug leaves a hospital without water."
- **0:50 City:** 90 synthetic assets across six PS sectors. Point to the badges.
- **1:20 Why high risk:** vendor VPN with a KEV CVE, shared creds and a flat path to OT. Show the path, the cascade to 3 hospitals and the explainer.
- **2:00 What-if:**
  - patch the CVSS-10 mail server: risk barely moves;
  - segment jump host→HMI: big drop.
- **2:40 Plan:** CVSS-first vs ours at 40 h.
- **3:00 Threat level:** HAI P3 replay raises the pump-station P and city risk live. The MODEL badge shows the held-out metric.
- **3:30 India fit:**
  - CERT-In Smart City §4.4, §6.1, §9.4, §15–18;
  - 6 h incident clock (CEA Regulations 2026, in force 1 Apr 2027); [powerpeakdigest](https://powerpeakdigest.com/cea-notifies-cyber-security-power-sector-rules/)
  - offline, Apache-2.0, adapter-based;
  - proposal: C-DAC's SCADA testbed/OT asset tool could feed it through an adapter. [cdac](https://www.cdac.in/index.aspx?id=cyber_security)
- **3:50 Limits:** synthetic city, relative probabilities, editable assumptions.

**Do NOT say:**
- "China caused the blackout."
- "Calibrated forecasts."
- "Trained on Indian grid data."
- Any 18 h/24 h restoration figure.
- That Operation Sindoor attacks hit OT. ADGP Yadav said many of the 150 successful breaches targeted government and municipal websites (e.g., the Kulgaon Badlapur Municipal Council website was defaced).

---

## 19. Verified facts ledger

| Fact | Status | Source |
|---|---|---|
| ICCCs operational in all 100 Smart Cities | Verified | PIB 15 Mar 2023; PIB Dec 2024 | [pib](https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=1907135) [pib](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2024/dec/doc20241210468201.pdf)
| 17,000+ km water supply on SCADA in 31 smart cities | Verified | PIB Dec 2024 | [pib](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2024/dec/doc20241210468201.pdf)
| CERT-In incidents: 2023 15,92,917; 2024 20,41,360; 2025 29,44,248 [pib](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2244504&lang=1&reg=1) | Verified | PIB PRID 2244504; PIB 23 Jan 2026 | [thehawk](https://www.thehawk.in/news/economy-and-business/cert-in-handled-over-2944-lakh-cyber-incidents-in-2025-gains-global-recognition)
| 2025 vs 2023 +84.8%; vs 2024 +44.2% | Computed | PIB figures |
| CERT-In Smart City Guidelines (with Kaspersky), 20 sections, §4.4/§6.1/§9.4/§15–18 titles [cert-in](https://www.cert-in.org.in/PDF/Guidelines_for_Smart_City_Infrastructure.pdf) | Verified | CERT-In PDF |
| Guidelines release date [apacnewsnetwork](https://apacnewsnetwork.com/2025/03/cert-in-launches-smart-city-cybersecurity-guidelines-with-kaspersky/) | Reported: the CERT-In/Kaspersky 20-smart-city report was released 17 Feb 2025; guidelines launch covered 12 Mar 2025 | Ampcus Cyber (citing Moneycontrol); Digital Terminal |
| CERT-In 20-smart-city 2024 analysis [cert-in](https://www.cert-in.org.in/PDF/Guidelines_for_Smart_City_Infrastructure.pdf) | Verified | Guidelines §2.3 |
| CEA Regulations 2026: notified 31 Jul 2026; in force 1 Apr 2027; 6 h / 24 h reporting; OT isolation [lexology](https://www.lexology.com/library/detail.aspx?g=ce55d26f-c1df-46e6-97c5-1c62ecd84387) [indianinfrastructure](https://indianinfrastructure.com/2026/08/14/cea-notifies-cea-cyber-security-in-power-sector-regulations-2026/) | Verified | Indian Infrastructure; Medianama; Lexology |
| C-DAC SCADA testbed (Live-Virtual-Constructive) used by its OT asset tool and OT SOC | Verified | cdac.in | [cdac](https://www.cdac.in/index.aspx?id=cyber_security)
| Mumbai 2020: trains held 10:05; Tata Power: Kalwa + Kharghar tripping 10:10 [tribuneindia](https://www.tribuneindia.com/news/nation/major-power-cut-across-mumbai-due-to-grid-failure-154650/amp) | Verified | Tribune/PTI |
| Kalwa–Padghe ckt-1 tripped 04:33; ckt-2 10:01; Kalwa–Talegaon down since 10 Oct [freepressjournal](https://www.freepressjournal.in/mumbai/thane-and-navi-mumbai-power-cut-update-at-2-pm-maha-transco-says-electricity-will-be-restored-in-next-15-hours) | Verified | Maha Transco via FPJ |
| Most areas restored in 3–3.5 h; rail restored 12:26 [thequint](https://www.thequint.com/news/india/massive-power-outage-across-mumbai-after-incoming-electric-supply-failure) [deccanherald](https://www.deccanherald.com/amp/story/india%2Fmaharashtra-cm-orders-probe-into-power-outage-in-mumbai-900799.html) | Verified | PTI/Deccan Herald; The Quint |
| "Up to 18 h / 24 h" restoration | **Removed** | — |
| RedEcho (Recorded Future); NYT 28 Feb 2021 | Verified | ThePrint; The Wire; The Record | [theprint +2](https://theprint.in/theprint-essential/redecho-shadowpad-how-chinese-hackers-may-have-accessed-critical-indian-computer-systems/614523/)
| NCIIPC alert 12 Feb 2021; MoP 1 Mar 2021: no impact on POSOCO | Verified | ThePrint; The Wire | [theprint](https://theprint.in/theprint-essential/redecho-shadowpad-how-chinese-hackers-may-have-accessed-critical-indian-computer-systems/614523/) [thewire](https://m.thewire.in/article/security/india-china-hackers-border-tension-power-grid-malware-recorded-future)
| Maharashtra minister: 14 Trojans | Reported | Telegraph via PressReader | [pressreader](https://www.pressreader.com/uk/the-daily-telegraph/20210302/282007560123629)
| "8 GB"; "human error" | **Unverified** | — |
| Cyber cause of Mumbai outage | **Not established** | — |
| Kudankulam 2026: nearly 19,000 files / about 14.3 GB online since 11 Jun 2026 (researcher Rakesh Krishnan), World Leaks, contractor data on Yotta; NPCIL: data pertains only to conventional Balance of Plant common service facilities | Verified | Reuters via Al Jazeera / The Week |
| Kudankulam 2019 DTrack; AIIMS 2022 | **Not re-verified** | — |
| Op Sindoor: over 15 lakh (about 1.5 M) attacks, only 150 successful (Maharashtra Cyber "Road of Sindoor", ADGP Yashasvi Yadav) | Reported | Tribune/PTI, 12 May 2025; ORF |
| CVE-2023-6448: CVSS 9.8; KEV 11 Dec 2023; fix VisiLogic 9.9.00 [cisa](https://www.cisa.gov/news-events/ics-advisories/icsa-23-348-15) [cve](https://cve.radio/cve/CVE-2023-6448/) | Verified | CISA ICSA-23-348-15; AA23-335A; NVD |
| KEV size 1,764 (2026) [cisa](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) | Verified | CISA |
| EPSS v5 since 15 Jun 2026 [empiricalsecurity](https://research.empiricalsecurity.com/research/epss-v5-is-here) ; scores all 318,000-plus published CVEs; 23% ranking improvement over v4 (0.514 → 0.633 on 4 May 2026 data) | Verified (maintainer's own measurement) | Empirical Security, "EPSS V5 Is Here" |
| NVD 5/50 per 30 s | Verified | integrator docs quoting NVD | [github +2](https://github.com/espressif/esp-idf-sbom/issues/23)
| HAI facts; MSU structure (licence/size unverified) [impactcybertrust](https://impactcybertrust.org/dataset_view?idDataset=1290) [github](https://github.com/icsdataset/hai) | Verified | GitHub; IMPACT; MDPI; arXiv |
| Poolsappasit 2012; Matthews 2020/2021 [semanticscholar](https://www.semanticscholar.org/paper/Dynamic-Security-Risk-Management-Using-Bayesian-Poolsappasit-Dewri/8b1e3096a623bcdbbb485f3a6e7ec15efa318e24) | Verified | Semantic Scholar; arXiv; Springer | [springer +2](https://link.springer.com/chapter/10.1007/978-3-030-89137-4_12)
| CISA OT Asset Inventory (13 Aug 2025); ACSC OT Principles (Oct 2024); CPG 2.0 (11 Dec 2025) [nsa +2](https://www.nsa.gov/Press-Room/Press-Releases-Statements/Press-Release-View/Article/4273440/nsa-joins-cisa-and-others-to-share-ot-asset-inventory-guidance/) | Verified | CISA; cyber.gov.au |
| Render free: 512 MB, 0.1 CPU, sleep after 15 min, about 1 min wake [render](https://render.com/docs/faq) [render](https://render.com/docs/compute-plans) | Verified | Render docs |
| Vercel/HF limits; tile terms; library versions | **Not verified** | check at build |

---

## 20. Limitations slide
- The city is synthetic.
- Probabilities are relative and conditional on a campaign.
- EPSS is not success probability against our asset.
- OR-only attack model; no AND preconditions in v1.
- Cascade ignores partial degradation and repair crews.
- Impact weights are value judgements and editable.
- Models are trained on foreign testbeds.
- Some CVSS values come from CNAs where NVD lacks them.

---

## 21. Open decisions (defaults)
| Decision | Default |
|---|---|
| Team | 3 (M, B, F) |
| Mumbai hook | Story only, with caveat |
| Runtime LLM | Optional, off |
| Rubric weights | Ask; assume equal |
| Pitch length | 4 min + Q&A; keep a 2-min cut |
| Venue internet | Assume none |
| Banks | Off |
| Licence | Apache-2.0 (confirm) |
| Data in repo | No; scripts only |
| Map tiles | Offline/static |

- Ask organisers: internet? cloud LLM allowed? pitch length? rubric? open-source licence?

---

## 22. Sources
- HAI: https://github.com/icsdataset/hai ; https://www.kaggle.com/datasets/icsdataset/hai-security-dataset ; DOI 10.1145/3474718.3474719
- MSU/ORNL: https://sites.google.com/a/uah.edu/tommy-morris-uah/ics-data-sets ; http://www.ece.uah.edu/~thm0009/icsdatasets/PowerSystem_Dataset_README.pdf ; https://impactcybertrust.org/dataset_view?idDataset=1290 ; https://www.kaggle.com/datasets/bachirbarika/power-system ; https://www.mdpi.com/1996-1073/17/8/1965 ; https://arxiv.org/pdf/1912.03589 ; https://github.com/gmdidomenico77-dev/power_grid_project
- EPSS: https://api.first.org/epss/ ; https://research.empiricalsecurity.com/research/epss-v5-is-here
- KEV: https://www.cisa.gov/known-exploited-vulnerabilities-catalog
- NVD limits: https://github.com/wazuh/wazuh/issues/16555
- CVE-2023-6448: https://www.cisa.gov/news-events/ics-advisories/icsa-23-348-15 ; https://nvd.nist.gov/vuln/detail/CVE-2023-6448 ; https://www.cisa.gov/sites/default/files/2023-12/aa23-335a-irgc-affiliated-cyber-actors-exploit-plcs-in-multiple-sectors-1.pdf
- CERT-In Smart City: https://www.cert-in.org.in/PDF/Guidelines_for_Smart_City_Infrastructure.pdf
- CERT-In 2025: https://www.pib.gov.in/PressReleasePage.aspx?PRID=2244504
- CEA 2026: https://indianinfrastructure.com/2026/08/14/cea-notifies-cea-cyber-security-in-power-sector-regulations-2026/ ; https://www.medianama.com/2026/08/223-ministry-power-cybersecurity-rules/ ; https://www.lexology.com/library/detail.aspx?g=ce55d26f-c1df-46e6-97c5-1c62ecd84387
- ICCC: https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=1907135 ; https://static.pib.gov.in/WriteReadData/specificdocs/documents/2024/dec/doc20241210468201.pdf
- C-DAC: https://www.cdac.in/index.aspx?id=cyber_security
- Mumbai 2020: https://www.tribuneindia.com/news/nation/massive-power-outage-leaves-trains-stuck-on-tracks-in-mumbai-services-resume-partially-154650 ; https://www.freepressjournal.in/mumbai/thane-and-navi-mumbai-power-cut-update-at-2-pm-maha-transco-says-electricity-will-be-restored-in-next-15-hours ; https://www.thequint.com/news/india/massive-power-outage-across-mumbai-after-incoming-electric-supply-failure
- RedEcho: https://theprint.in/theprint-essential/redecho-shadowpad-how-chinese-hackers-may-have-accessed-critical-indian-computer-systems/614523/ ; https://therecord.media/suspected-china-backed-hackers-target-7-indian-electricity-grid-centers
- Kudankulam 2026: https://www.aljazeera.com/news/2026/7/16/data-breach-reportedly-targets-indias-kudankulam-nuclear-power-plant
- Op Sindoor: https://www.orfonline.org/expert-speak/operation-sindoor-and-india-s-cyber-threat-landscape
- Methods: DOI 10.1109/TDSC.2011.34 ; https://arxiv.org/abs/2103.10212 ; DOI 10.1109/TrustCom50675.2020.00030
- OT guidance: https://www.cisa.gov/resources-tools/resources/foundations-ot-cybersecurity-asset-inventory-guidance-owners-and-operators ; https://www.cyber.gov.au/business-government/secure-design/operational-technology-environments/principles-of-operational-technology-cyber-security ; https://www.cisa.gov/news-events/news/cisa-unveils-enhanced-cross-sector-cybersecurity-performance-goals
- Render: https://render.com/docs/faq ; https://render.com/docs/compute-plans