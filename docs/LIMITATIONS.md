# Limitations

## Slide (research.md §20)

- The city is synthetic.
- Probabilities are relative and conditional on a campaign.
- EPSS is not success probability against our asset.
- OR-only attack model; no AND preconditions in v1.
- Cascade ignores partial degradation and repair crews.
- Impact weights are value judgements and editable.
- Models are trained on foreign testbeds.
- Some CVSS values come from CNAs where NVD lacks them.

## Open defects

Every entry in [`phases/defects.md`](phases/defects.md) whose status is OPEN, and what it means for
someone using CityRisk.

| ID | What it means for a user |
|---|---|
| D-035 | The organiser questions (venue internet, cloud LLM, pitch length, rubric, licence) are unanswered. The demo assumes no internet, the LLM off, a 4-minute pitch with a 2-minute cut, and Apache-2.0. |
| D-036 | The training-data source of the CVE exploit model is not yet recorded in `models/MODEL_CARD.md`. The model is used only for CVEs that have no EPSS score; KEV and EPSS values are not affected. |
| D-406 | The API docs page (`/api/docs`) loads Swagger UI from a CDN in the browser, so it is blank with no internet. The dashboard and the API work offline. |
| D-609 | KEV markers are listed under the threat chart, not drawn on its time axis: their dates are real, while the replay clock is simulated. |
| D-621 | One replay test (`test_server_stops_while_streaming`) fails on Windows because it sends a POSIX signal. A Windows machine running `make test` shows one red test; the server is not at fault. |
| D-803 | Some spec text does not match the code: there are no named adapter classes (data enters through `CityState.from_records`, `generator/vulns.py` and `ml/replay.py`), and the map is our own SVG, not react-leaflet or Cytoscape. Documentation only; behaviour is unaffected. |

## Demo-specific notes

- **Synthetic city.** Every asset, address and dependency is generated (private RFC1918 addresses
  only). Nothing real is scanned. Results describe this city and the configured control strengths,
  not a real one (see [`PERFORMANCE.md`](PERFORMANCE.md), "How to say it").
- **Replays feed the control chain by design** (defects.md D-519): HAI water-treatment telemetry
  feeds Water HMI 1 (WTR-002), and MSU/ORNL grid telemetry feeds Power SCADA Server 1 (PWR-003). The
  mapping from a foreign testbed to a synthetic asset is a modelling choice.
- **HAI alone reaches Elevated, not High.** The High threshold needs MSU-scale evidence; play the
  grid replay to show High.
- **The HAI model raises false alarms.** The threat level can show Elevated on normal readings,
  including the first readings of the file, before any labelled attack. `DEMO_SCRIPT.md` gives the
  count for the replay the dashboard plays.
- **The live threat level belongs to the baseline city.** Telemetry describes the served scenario;
  the other scenarios always show Normal.
- **Briefs are templates.** The optional LLM explainer is off; it would be the only runtime network
  call (defects.md D-702).
- **MSU replay rights.** No licence is published for the MSU/ORNL dataset. The derived series are
  included with attribution and come out on the authors' request (defects.md D-529).
- **Speed claims** hold for the demo profile on the measured hardware only
  ([`PERFORMANCE.md`](PERFORMANCE.md)).
- **Shared link.** The Space has a cold start after a restart and sleeps after 48 hours idle (see
  [`RUNBOOK.md`](RUNBOOK.md)). Inside the huggingface.co page, browsers that block third-party
  cookies drop settings changes; the direct `*.hf.space` address works.
