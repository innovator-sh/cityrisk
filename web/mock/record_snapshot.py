"""Record the real Phase 4 API's responses as mock fixtures (defects.md D-601, D-612).

Run from the repository root with the project venv (`make setup` first):

    .venv/bin/python web/mock/record_snapshot.py [--out web/mock/fixtures] [--quick]

The FastAPI app is started in-process (no network, no port) and every P4 route is called exactly
as the browser will call it; each response is written verbatim, so the mock serves the same wire
shapes, badges and values as `make run` (`web/src/api/types.gen.ts` describes them). The baseline
scenario gets the full set; the other scenarios get `city.json` and `assets.json` so the scenario
switch changes the ranking; `/uncertainty` and `/plan` (P5) are recorded for every scenario. Routes
that do not exist yet (timeline, replay: P5-1/P5-2; explain: P7) are hand-written in the shapes of `web/src/api/types.ts`, and their badge
details say "mock". This is a dev-time tool; it is not part of the Python test suite.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from api.main import create_app  # noqa: E402



def write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as fh:  # LF on every OS
        fh.write(text)


class Api:
    def __init__(self, client: TestClient) -> None:
        self.c = client

    def get(self, path: str, **params: Any) -> Any:
        r = self.c.get(f"/api{path}", params={k: v for k, v in params.items() if v is not None})
        r.raise_for_status()
        return r.json()

    def plan(self, scenario: str, budget_hours: float | None = None) -> Any:
        body: dict[str, Any] = {"scenario": scenario}
        if budget_hours is not None:
            body["budget_hours"] = budget_hours
        r = self.c.post("/api/plan", json=body)
        r.raise_for_status()
        return r.json()

    def whatif(self, actions: list[dict[str, str]], scenario: str | None = None) -> Any:
        body: dict[str, Any] = {"actions": actions}
        if scenario:
            body["scenario"] = scenario
        r = self.c.post("/api/whatif", json=body)
        r.raise_for_status()
        return r.json()


def mock_num(value: float, detail: str, kind: str = "GRAPH") -> dict[str, Any]:
    return {"value": value, "badge": {"kind": kind, "detail": detail}}


# ---- per-asset and what-if recording (real API) ------------------------------------------------


def record_whatifs(api: Api, details: dict[str, Any]) -> dict[str, Any]:
    """One single-action what-if per candidate in every asset's `controls`, allowed or refused."""
    keys: dict[str, dict[str, str]] = {}
    for d in details.values():
        for c in d["controls"]:
            for t in c["targets"]:
                keys[f"{c['action_id']}|{t['target']}"] = {"id": c["action_id"], "target": t["target"]}
    return {k: api.whatif([a]) for k, a in sorted(keys.items())}


# ---- hand-written pieces (routes that do not exist yet) ------------------------------------------


def timeline_payload(details: dict[str, Any], city: Any) -> dict[str, Any]:
    """Hand-written replay series scaled to the real city risk; KEV markers come from the API."""
    detail = "mock series scaled to the API city risk, not engine output"
    base = city["city_risk"]["value"]
    shape = [1.0, 1.0, 1.0, 1.0, 1.0, 1.002, 1.035, 1.097, 1.16, 1.211, 1.242, 1.25, 1.245, 1.238,
             1.234, 1.23]
    points = []
    for k, m in enumerate(shape):
        level = "high" if m >= 1.3 else "elevated" if m >= 1.1 else "baseline"
        points.append(
            {
                "ts": f"2026-10-31T14:{k * 2:02d}:00Z",
                "asset_id": "WTR-009",
                "score": mock_num(0.2 + 0.05 * k, "mock replay score", "MODEL"),
                "lr": mock_num(1 + 0.4 * k, detail),
                "p_before": mock_num(0.003, detail),
                "p_after": mock_num(0.003 * (1 + 0.4 * k), detail),
                "city_risk": mock_num(base * m, detail),
                "threat_level": level,
            }
        )
    kev = [
        {"cve_id": v["cve_id"], "asset_id": aid, "date_added": v["kev_date_added"]}
        for aid, d in details.items()
        for v in d["vulns"]
        if v["in_kev"] and v["kev_date_added"]
    ]
    return {"points": points, "kev_markers": sorted(kev, key=lambda k: (k["date_added"], k["cve_id"]))}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(ROOT / "web" / "mock" / "fixtures"))
    ap.add_argument("--quick", action="store_true", help="skip details, cascades, what-ifs, plan")
    args = ap.parse_args()
    out = Path(args.out)
    t0 = time.time()
    with TestClient(create_app(rate_limit="off")) as client:
        api = Api(client)
        health = api.get("/health")
        write(out / "health.json", health)
        actions_list = api.get("/actions")
        write(out / "actions.json", actions_list)
        actions = {a["id"]: a for a in actions_list}
        write(out / "assumptions.json", api.get("/assumptions"))
        write(out / "model_card.json", api.get("/model-card"))
        for scenario in health["scenarios"]:
            write(out / scenario / "uncertainty.json", api.get("/uncertainty", scenario=scenario))
            write(out / scenario / "plan.json", api.plan(scenario))
            city = api.get("/city", scenario=scenario)
            write(out / scenario / "city.json", city)
            write(out / scenario / "assets.json", api.get("/assets", scenario=scenario))
            print(f"{scenario}: city_risk {city['city_risk']['value']:,.0f}")
        city = api.get("/city", scenario="baseline")
        write(out / "graph_network.json", api.get("/graph", kind="network"))
        write(out / "graph_dependency.json", api.get("/graph", kind="dependency"))
        ids = [a["asset_id"] for a in api.get("/assets", scenario="baseline")]
        details = {i: api.get(f"/assets/{i}") for i in ids} if not args.quick else {}
        if not args.quick:
            write(out / "timeline.json", timeline_payload(details, city))
            for aid, d in details.items():
                write(out / "assets" / f"{aid}.json", d)
                write(out / "cascade" / f"{aid}.json", api.get(f"/cascade/{aid}"))
            whatifs = record_whatifs(api, details)
            write(out / "whatifs.json", whatifs)
            print(f"what-ifs recorded: {len(whatifs)}")
    print(f"done in {time.time() - t0:.0f} s -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
