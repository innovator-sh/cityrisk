"""`make precompute` (P8-1): compute the slow results once so the API starts warm.

    python -m engine.precompute [--profile demo] [--scenarios baseline,vendor_compromise,...]
                                [--data-dir data/city] [--cache-dir data/city/cache]

For every scenario this computes the uncertainty band (research.md §10.6; 40 outer draws x 1,000
trials), the one result the API does not build at startup. It writes it to
``<cache-dir>/<scenario>/uncertainty.json`` in the format the API already reads
(``engine.uncertainty.save_cached``, keyed by a hash of every input, D-012). A file whose key
still matches is kept, so a second run costs nothing. The other results (Monte Carlo, cascade,
gateway value, top paths, default plan) take a few seconds and the API computes them when it
starts; the seed makes them identical to any earlier run.

It also writes ``cache_meta.json`` (seed, profile, assumptions sha256, cache keys) and reports
whether the scored replay files are present in ``data/city/replay/``. Nothing is inferred here.
Without those files the API falls back to the synthetic replay (D-524).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from cityrisk.config import Assumptions, load_assumptions, load_profile, load_scenarios
from engine.state import CityState
from engine.uncertainty import cache_key, load_cached, save_cached, uncertainty

ROOT = Path(__file__).resolve().parents[1]
ASSUMPTIONS_FILE = ROOT / "config" / "assumptions.yaml"


def _assumptions(profile: str) -> Assumptions:
    load_profile(profile)  # unknown profile: KeyError with the list of profiles
    base = load_assumptions()
    if profile == base.profile:
        return base
    return Assumptions.model_validate({**base.model_dump(), "profile": profile})


def precompute(
    profile: str, scenarios: list[str], data_dir: Path, cache_dir: Path
) -> dict[str, dict[str, object]]:
    """Warm the uncertainty cache for each scenario. Returns a per-scenario report."""
    assumptions = _assumptions(profile)
    report: dict[str, dict[str, object]] = {}
    for name in scenarios:
        city = data_dir / name
        if not (city / "assets.json").is_file():
            raise FileNotFoundError(f"{city} has no city data: run make seed SCENARIO={name}")
        state = CityState.from_dir(city, assumptions)
        key = cache_key(state)
        path = cache_dir / name / "uncertainty.json"
        t = time.perf_counter()
        hit = load_cached(path, key) is not None
        if not hit:
            save_cached(uncertainty(state), path, key)
        report[name] = {
            "key": key,
            "reused": hit,
            "seconds": round(time.perf_counter() - t, 1),
        }
    meta = {
        "profile": profile,
        "seed": assumptions.seed,
        "assumptions_sha256": hashlib.sha256(ASSUMPTIONS_FILE.read_bytes()).hexdigest(),
        "scenarios": {k: v["key"] for k, v in report.items()},
    }
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "cache_meta.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--profile", default="demo")
    ap.add_argument("--scenarios", default=",".join(["baseline", *load_scenarios()]))
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data" / "city")
    ap.add_argument("--cache-dir", type=Path, default=None)
    args = ap.parse_args(argv)
    cache_dir = args.cache_dir or args.data_dir / "cache"
    names = [s.strip() for s in args.scenarios.split(",") if s.strip()]
    report = precompute(args.profile, names, args.data_dir, cache_dir)
    for name, r in report.items():
        state = "reused" if r["reused"] else f"computed in {r['seconds']} s"
        print(f"{name}: uncertainty band {state}")
    replay = args.data_dir / "replay"
    files = sorted(p.name for p in replay.glob("*.parquet")) if replay.is_dir() else []
    if files:
        print(f"replay files: {', '.join(files)}")
    else:
        print("replay files: none; the API serves the synthetic replay (D-524)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
