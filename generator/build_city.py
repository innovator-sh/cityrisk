"""Build the synthetic city (P1-B8): ``make seed PROFILE=demo SCENARIO=baseline``.

Writes ``assets.json, dependencies.csv, network_edges.csv, vulnerabilities.csv, vendors.csv,
narrative.json, build_meta.json`` to ``data/city/<scenario>/``. Every record is validated against
``schemas/`` (JSON Schema and the strict pydantic model); the first violation aborts the build.
The same seed and inputs produce byte-identical files. ``build_meta.json`` records a hash of the
inputs instead of a git sha or a timestamp, so committing never makes a rebuild differ (D-107).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from cityrisk import config
from cityrisk.io import write_csv, write_json
from cityrisk.models import (
    ENTITY_MODELS,
    SCHEMA_VERSION,
    Dependency,
    NetworkEdge,
    Vendor,
    Vulnerability,
)
from feeds.manifest import read_manifest
from generator.geo import assign_coordinates
from generator.graphs import build_dependencies, build_network
from generator.narrative import apply_narrative, assert_narrative
from generator.scenarios import apply_scenario
from generator.sectors import assign_vendors, build_sector, load_design
from generator.vulns import join_vulnerabilities, load_feed_context
from generator.weaknesses import apply_weaknesses

ROOT = Path(__file__).resolve().parents[1]
GENERATOR_VERSION = "1"
# Files the build reads (code + data). Config files that other phases also edit (assumptions,
# profiles, scenarios) enter only through the effective values the build uses (D-114).
INPUT_FILES = (
    "generator/__init__.py",
    "generator/build_city.py",
    "generator/geo.py",
    "generator/graphs.py",
    "generator/narrative.py",
    "generator/scenarios.py",
    "generator/sectors.py",
    "generator/vulns.py",
    "generator/weaknesses.py",
    "cityrisk/io.py",
    "cityrisk/models.py",
    "cityrisk/rng.py",
    "feeds/cve_list.py",
    "feeds/cve_list.yaml",
    "feeds/fetch_epss.py",
    "feeds/fetch_kev.py",
    "feeds/fetch_nvd.py",
    "data/feeds/cna_cvss.json",
    "config/city_design.yaml",
    "schemas/asset.schema.json",
    "schemas/dependency.schema.json",
    "schemas/network_edge.schema.json",
    "schemas/vulnerability.schema.json",
    "schemas/vendor.schema.json",
)


class BuildError(RuntimeError):
    """A generated record violates the frozen v1 schema."""


def inputs_sha256(effective: dict[str, Any]) -> str:
    """Hash of everything that decides the output: the files in INPUT_FILES, the feed shas from the
    manifest, and the effective config values (seed, profile sector counts, scenario overrides)."""
    h = hashlib.sha256()
    for rel in INPUT_FILES:
        h.update(rel.encode())
        h.update(hashlib.sha256((ROOT / rel).read_bytes()).digest())
    for name, entry in sorted(read_manifest().get("feeds", {}).items()):
        h.update(f"{name}:{entry['sha256']}".encode())
    h.update(json.dumps(effective, sort_keys=True).encode())
    return h.hexdigest()


def _validate(entity: str, records: list[dict[str, Any]]) -> None:
    schema = json.loads((ROOT / "schemas" / f"{entity}.schema.json").read_text())
    validator = Draft202012Validator(schema)
    model = ENTITY_MODELS[entity]
    for rec in records:
        errors = sorted(validator.iter_errors(rec), key=lambda e: list(e.path))
        if errors:
            raise BuildError(
                f"{entity} {rec.get('asset_id') or rec.get('src') or rec}: {errors[0].message}"
            )
        model.model_validate(rec)


def build(profile_name: str, scenario: str = "baseline", seed: int | None = None) -> dict[str, Any]:
    assumptions = config.load_assumptions()
    seed = assumptions.seed if seed is None else seed
    profile = config.load_profile(profile_name)
    scenarios = config.load_scenarios()
    if scenario != "baseline" and scenario not in scenarios:
        raise KeyError(
            f"unknown scenario {scenario!r}; known: baseline, {', '.join(sorted(scenarios))}"
        )
    design = load_design()

    assets: list[dict[str, Any]] = []
    for sector, count in profile.sector_counts.items():
        assets.extend(build_sector(sector, count, design, seed))
    apply_weaknesses(assets, design, seed)
    vendors = assign_vendors(assets, design)
    assign_coordinates(assets, design, seed)
    edges = build_network(assets, design, seed)
    deps = build_dependencies(assets, design, seed)
    edges, deps, narrative, forced = apply_narrative(assets, edges, deps, design, seed)
    vulns = join_vulnerabilities(assets, design, seed, forced, load_feed_context())

    roles = narrative["roles"]
    narrative["vpn_kev_cves"] = sorted(
        v["cve_id"] for v in vulns if v["asset_id"] == roles["vpn_gateway"] and v["in_kev"]
    )
    decoy = [v for v in vulns if v["asset_id"] == roles["decoy_mail_server"]]
    narrative["decoy"] = {
        "asset_id": roles["decoy_mail_server"],
        "cve_ids": sorted(v["cve_id"] for v in decoy),
        "cvss_base": max((v["cvss_base"] for v in decoy), default=None),
    }

    if scenario != "baseline":
        apply_scenario(scenarios[scenario], assets, edges, vendors, roles)
    assert_narrative(assets, edges, deps, narrative, design["narrative"]["path2_min_substations"])

    for a in assets:
        a["provenance"] = {k: "SYNTHETIC" for k in a if k != "provenance"}
        if a["cpe_list"]:
            a["provenance"]["cpe_list"] = "FEED"
    assets.sort(key=lambda a: a["asset_id"])

    for entity, records in (
        ("asset", assets),
        ("dependency", deps),
        ("network_edge", edges),
        ("vulnerability", vulns),
        ("vendor", vendors),
    ):
        _validate(entity, records)
    by_sector = {s: sum(a["sector"] == s for a in assets) for s in profile.sector_counts}
    if by_sector != dict(profile.sector_counts):
        raise BuildError(f"sector counts {by_sector} != profile {dict(profile.sector_counts)}")

    meta = {
        "schema_version": SCHEMA_VERSION,
        "generator_version": GENERATOR_VERSION,
        "seed": seed,
        "profile": profile_name,
        "scenario": scenario,
        "inputs_sha256": inputs_sha256(
            {
                "seed": seed,
                "profile": profile_name,
                "sector_counts": dict(profile.sector_counts),
                "scenario": scenario,
                "overrides": scenarios.get(scenario, []),
            }
        ),
        "counts": {
            "assets": len(assets),
            "dependencies": len(deps),
            "network_edges": len(edges),
            "vulnerabilities": len(vulns),
            "vendors": len(vendors),
            "by_sector": by_sector,
        },
        "feeds": {n: e["sha256"] for n, e in sorted(read_manifest().get("feeds", {}).items())},
    }
    return {
        "assets": assets,
        "dependencies": deps,
        "network_edges": edges,
        "vulnerabilities": vulns,
        "vendors": vendors,
        "narrative": narrative,
        "build_meta": meta,
    }


def write(city: dict[str, Any], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "assets.json", city["assets"])
    write_csv(out / "dependencies.csv", Dependency, city["dependencies"])
    write_csv(out / "network_edges.csv", NetworkEdge, city["network_edges"])
    write_csv(out / "vulnerabilities.csv", Vulnerability, city["vulnerabilities"])
    write_csv(out / "vendors.csv", Vendor, sorted(city["vendors"], key=lambda v: v["vendor_id"]))
    write_json(out / "narrative.json", city["narrative"])
    write_json(out / "build_meta.json", city["build_meta"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the synthetic CityRisk city.")
    parser.add_argument(
        "--profile", default=None, help="demo | city | state (default: assumptions.profile)"
    )
    parser.add_argument("--scenario", default="baseline")
    parser.add_argument("--out", default=None, help="output dir (default: data/city/<scenario>/)")
    args = parser.parse_args(argv)
    profile = args.profile or config.load_assumptions().profile
    if args.scenario in config.RESERVED_SCENARIOS - {"baseline"}:
        print(f"'{args.scenario}' is a reserved directory name, not a scenario", file=sys.stderr)
        return 2
    started = time.perf_counter()
    city = build(profile, args.scenario)
    out = Path(args.out) if args.out else ROOT / "data" / "city" / args.scenario
    write(city, out)
    c = city["build_meta"]["counts"]
    print(
        f"built {profile}/{args.scenario} -> {out}: {c['assets']} assets, "
        f"{c['network_edges']} edges, "
        f"{c['dependencies']} dependencies, {c['vulnerabilities']} vulnerabilities "
        f"in {time.perf_counter() - started:.2f}s"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
