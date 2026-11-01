# CityRisk

AI-based cyber-risk prediction and prioritisation for a simulated Mumbai (D3COY 1.0, PS 03).

CityRisk ranks fixes by how much **city-wide** risk they remove, not by CVSS. It scores a seeded
synthetic city: power, water, telecom, hospitals, transport and the ICCC with its IoT, plus the IT
that supports them. It joins cached threat-intelligence feeds (CISA KEV, FIRST EPSS, NVD, MITRE
ATT&CK for ICS) to the city's assets, simulates thousands of attack campaigns over the network, and
plays a 24-hour dependency cascade for each one. City risk is the essential service the city is
expected to lose, in person-hours. Each asset's rank is how much of that risk disappears if the
asset could not be taken over.

Two models trained on public industrial datasets (HAI water treatment, MSU/ORNL power grid) turn
recorded telemetry into evidence, so the threat level changes while a replay runs. A planner orders
the work for a budget of hours and compares it with patching by CVSS. A dashboard shows the city as
a map, runs an attack and its outage, and answers two questions on screen: why is this asset high
risk, and how much does fixing it reduce overall risk.

> Synthetic data only: private (RFC1918) addresses, no scanning of anything, no network calls at
> runtime. Not for operational use.

## The badge rule

Every number in the API and the dashboard carries a provenance badge:

| Badge | Meaning | Shows |
|---|---|---|
| `FEED` | From a cached feed | Feed name and fetch date |
| `MODEL` | From a trained model | Model name and held-out metric |
| `GRAPH` | Computed by the engine | The assumptions it used |
| `ASSUMPTION` | A configuration value | Its key in `config/` |
| `SYNTHETIC` | Generated data | |

A language model never produces numbers. The optional explainer is off by default; when it is on, a
validator removes any number that is not in the engine's output.

## Quick start

Requirements: Docker. For the development setup also Python 3.11, Node 20 or later, and `make`.

```bash
make setup && make seed && make precompute && docker compose up --build
```

Then open <http://localhost:8000>. One container serves the dashboard at `/` and the API at `/api`;
it needs no network once built. Docker alone is enough for the container: `docker compose up --build`
builds the dashboard and precomputes the cache inside the image. The `make` steps set up the
development environment and the local cache.

Development mode, with reload:

```bash
make run    # API on http://localhost:8000 (docs at /api/docs)
make web    # dashboard on http://localhost:5173
```

Checks: `make lint`, `make test`, `make smoke`. Demo operations, the offline check and the browser
end-to-end suite are in [`docs/RUNBOOK.md`](docs/RUNBOOK.md).

## Live demo

<https://dvd1906-cityrisk.hf.space> (Hugging Face Space [DvD1906/cityrisk](https://huggingface.co/spaces/DvD1906/cityrisk)). It sleeps after 48 hours without traffic; the first request
after a restart takes a little longer.

## Documentation

- [`docs/architecture.md`](docs/architecture.md): one-page architecture, adapters, scale path,
  deploy shape. The full design is [`research.md` §4](research.md#4-architecture).
- [`research.md`](research.md): the specification of record.
- [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md): the 4-minute demo, numbers filled from the API by
  `scripts/fill_demo_script.py`.
- [`docs/RUNBOOK.md`](docs/RUNBOOK.md): bring-up, checks, fallbacks, the Space.
- [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md): what the results do not mean, and open defects.
- [`docs/FACTS.md`](docs/FACTS.md): verified facts for the pitch, with sources.
- [`docs/PERFORMANCE.md`](docs/PERFORMANCE.md): measured speed, and what may be claimed.
- [`docs/PHASE_STATUS.md`](docs/PHASE_STATUS.md): phase status and handoffs.
  [`docs/phases/defects.md`](docs/phases/defects.md): every deviation from the spec and its
  resolution.

## Licence

Code: Apache-2.0 (see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE)).

Data in this repository:

- **HAI Security Dataset** (21.03), CC BY-SA 4.0: scored replay series derived from it are
  committed under `data/city/replay/` and offered under CC BY-SA 4.0, with credit to the authors
  (Shin, Lee, Yun, Min, CSET '21, DOI 10.1145/3474718.3474719).
- **MSU/ORNL Power System Attack Datasets** (Adhikari, Pan, Morris; Mississippi State University and
  Oak Ridge National Laboratory): scored replay series derived from them are committed with
  attribution. The authors have published no licence; the files are included for non-commercial
  research and demonstration and will be removed on their request (defects.md D-529).
- Feed caches under `data/feeds/` (CISA KEV, FIRST EPSS, NVD, MITRE ATT&CK for ICS) with the notices
  in `NOTICE`.

Citations, what was derived and how: [`data/city/replay/README.md`](data/city/replay/README.md).
