"""Record the real Phase 4 API's responses as mock fixtures (defects.md D-601, D-612).

Run from the repository root with the project venv (`make setup` first):

    .venv/bin/python web/mock/record_snapshot.py [--out web/mock/fixtures] [--quick]

The FastAPI app is started in-process (no network, no port) and every P4 route is called exactly
as the browser will call it; each response is written verbatim, so the mock serves the same wire
shapes, badges and values as `make run` (`web/src/api/types.gen.ts` describes them). The baseline
scenario gets the full set; the other scenarios get `city.json` and `assets.json` so the scenario
switch changes the ranking; `/uncertainty`, `/plan`, `/timeline` and one `/replay` run (P5) are recorded for every scenario. Routes
that do not exist yet are hand-written in the shapes of `web/src/api/types.ts`, and their badge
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


REPLAY_SPEED = 1000  # ticks per second: a full replay takes about 10 s
REPLAY_STRIDE = 5  # keep every 5th tick in the fixture
REPLAY_TIMEOUT_S = 90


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


def record_replay(api: Api, out: Path) -> None:
    """Run one real replay in-process and record the idle timeline, the start reply and the series.

    The replay is whatever the API serves on this machine: the real HAI file if `make replay-data`
    was run, otherwise the labelled synthetic fallback (D-524). The series is thinned (every
    REPLAY_STRIDE-th tick) so the fixture stays small while the burst is kept.
    """
    write(out / "timeline_idle.json", api.get("/timeline"))
    r = api.c.post("/api/replay/start", json={"source": "hai", "speed": REPLAY_SPEED})
    r.raise_for_status()
    started = r.json()
    deadline = time.time() + REPLAY_TIMEOUT_S
    tl = api.get("/timeline")
    while time.time() < deadline:
        tl = api.get("/timeline")
        if tl["replays"] and tl["replays"][0]["done"]:
            break
        time.sleep(0.5)
    tl["points"] = tl["points"][::REPLAY_STRIDE]
    write(out / "replay_start.json", started)
    write(out / "timeline.json", tl)
    api.c.post("/api/replay/stop", json={"replay_id": started["replay_id"]})
    print(f"replay recorded: {len(tl['points'])} points, source {started['source']}")


def record_p7(api: Api, out: Path, ids: list[str]) -> None:
    """The explainer, compliance and incident-draft routes (P7) for every asset, and the replay
    sources with their target assets."""
    write(out / "replay_sources.json", api.get("/replay/sources"))
    for aid in ids:
        write(out / "explain" / f"{aid}.json", api.get(f"/explain/{aid}"))
        write(out / "compliance" / f"{aid}.json", api.get(f"/compliance/{aid}"))
        write(out / "incident" / f"{aid}.json", api.get(f"/report/incident-draft/{aid}"))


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
            record_replay(api, out)
            for aid, d in details.items():
                write(out / "assets" / f"{aid}.json", d)
                write(out / "cascade" / f"{aid}.json", api.get(f"/cascade/{aid}"))
            record_p7(api, out, ids)
            whatifs = record_whatifs(api, details)
            write(out / "whatifs.json", whatifs)
            print(f"what-ifs recorded: {len(whatifs)}")
    print(f"done in {time.time() - t0:.0f} s -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
