"""P0-3: the five JSON Schemas and the pydantic models are one contract (schema v1).

For every entity: the schema is valid Draft 2020-12, the example validates in both, each bad sample
is rejected by both, and both declare the same properties and required fields.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from pydantic import BaseModel, ValidationError

from cityrisk.models import ENTITY_MODELS, SCHEMA_VERSION

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"


def _schema(entity: str) -> dict[str, Any]:
    return json.loads((SCHEMAS / f"{entity}.schema.json").read_text())


def _example(entity: str) -> dict[str, Any]:
    return json.loads((SCHEMAS / "examples" / f"{entity}.example.json").read_text())


def _mutate(entity: str, **changes: Any) -> dict[str, Any]:
    rec = copy.deepcopy(_example(entity))
    for key, value in changes.items():
        if value is _DROP:
            rec.pop(key)
        else:
            rec[key] = value
    return rec


_DROP = object()

BAD: dict[str, list[tuple[str, dict[str, Any]]]] = {
    "asset": [
        ("lowercase id", _mutate("asset", asset_id="wtr-7")),
        ("5-digit id", _mutate("asset", asset_id="WTR-12345")),
        ("unknown sector", _mutate("asset", sector="banking")),
        ("unknown zone", _mutate("asset", zone="ot_l0")),
        ("purdue > 5", _mutate("asset", purdue_level=6)),
        ("negative population", _mutate("asset", population_served=-1)),
        ("restore 0", _mutate("asset", restore_time_hours=0)),
        ("life_safety 4", _mutate("asset", life_safety=4)),
        ("duplicate weakness", _mutate("asset", weaknesses=["default_creds", "default_creds"])),
        ("unknown weakness", _mutate("asset", weaknesses=["weak_password"])),
        ("bool as string", _mutate("asset", edr="false")),
        ("bad badge", _mutate("asset", provenance={"asset_id": "GUESS"})),
        ("bad provenance key", _mutate("asset", provenance={"Asset-ID": "SYNTHETIC"})),
        ("extra field", _mutate("asset", ip="10.0.0.1")),
        ("missing provenance", _mutate("asset", provenance=_DROP)),
    ],
    "dependency": [
        ("unknown dep_type", _mutate("dependency", dep_type="gas")),
        ("negative tolerance", _mutate("dependency", tolerance_hours=-1)),
        ("bad src id", _mutate("dependency", src="power-3")),
        ("empty group", _mutate("dependency", redundancy_group="")),
        ("missing group", _mutate("dependency", redundancy_group=_DROP)),
    ],
    "network_edge": [
        ("unknown segmentation", _mutate("network_edge", segmentation="airgap")),
        ("mfa as string", _mutate("network_edge", mfa="yes")),
        ("missing protocol", _mutate("network_edge", protocol=_DROP)),
        ("extra field", _mutate("network_edge", f=0.8)),
    ],
    "vulnerability": [
        ("bad cve id", _mutate("vulnerability", cve_id="CVE-23-1")),
        ("cvss > 10", _mutate("vulnerability", cvss_base=10.5)),
        ("epss > 1", _mutate("vulnerability", epss=1.2)),
        ("unknown cvss source", _mutate("vulnerability", cvss_source="OSV")),
        ("bad date format", _mutate("vulnerability", kev_date_added="11/12/2023")),
        ("kev without date", _mutate("vulnerability", kev_date_added=None)),
        (
            "not kev but ransomware set",
            _mutate(
                "vulnerability",
                in_kev=False,
                kev_date_added=None,
                kev_ransomware="Known",
                p_source="MODEL",
            ),
        ),
        ("EPSS source without epss", _mutate("vulnerability", p_source="EPSS")),
        (
            "KEV_FLOOR source without kev",
            _mutate("vulnerability", in_kev=False, kev_date_added=None, kev_ransomware=None),
        ),
        ("missing nullable field", _mutate("vulnerability", cvss_vector=_DROP)),
    ],
    "vendor": [
        ("unknown sbom", _mutate("vendor", sbom_format="pdf")),
        ("int as bool", _mutate("vendor", remote_access=1)),
        ("missing name", _mutate("vendor", name=_DROP)),
    ],
}

GOOD_VARIANTS: list[tuple[str, str, dict[str, Any]]] = [
    # D-002: the §16 fixture sets population_served = 20/24.
    ("asset", "fractional population", _mutate("asset", population_served=20 / 24)),
    # D-003: 4-digit ids for the state profile.
    ("asset", "4-digit id", _mutate("asset", asset_id="PWR-1111")),
    ("asset", "optional fields omitted", _mutate("asset", weaknesses=_DROP, icu_beds=_DROP)),
    (
        "vulnerability",
        "EPSS-sourced, not in KEV",
        _mutate(
            "vulnerability",
            in_kev=False,
            kev_date_added=None,
            kev_ransomware=None,
            epss=0.5,
            epss_percentile=0.9,
            epss_date="2026-10-01",
            epss_model="v5",
            p_source="EPSS",
        ),
    ),
]


def _model_accepts(model: type[BaseModel], rec: dict[str, Any]) -> bool:
    try:
        model.model_validate(rec)
    except ValidationError:
        return False
    return True


@pytest.mark.parametrize("entity", sorted(ENTITY_MODELS))
def test_schema_is_valid_draft_2020_12(entity: str) -> None:
    schema = _schema(entity)
    Draft202012Validator.check_schema(schema)
    assert schema["x-schema-version"] == SCHEMA_VERSION


@pytest.mark.parametrize("entity", sorted(ENTITY_MODELS))
def test_example_validates_in_both(entity: str) -> None:
    rec = _example(entity)
    Draft202012Validator(_schema(entity)).validate(rec)
    assert _model_accepts(ENTITY_MODELS[entity], rec)


@pytest.mark.parametrize(
    ("entity", "label", "rec"),
    [(e, label, rec) for e, cases in BAD.items() for label, rec in cases],
    ids=[f"{e}:{label}" for e, cases in BAD.items() for label, _ in cases],
)
def test_bad_sample_rejected_by_both(entity: str, label: str, rec: dict[str, Any]) -> None:
    schema_ok = Draft202012Validator(_schema(entity)).is_valid(rec)
    model_ok = _model_accepts(ENTITY_MODELS[entity], rec)
    assert not schema_ok, f"JSON Schema accepted bad sample: {label}"
    assert not model_ok, f"pydantic accepted bad sample: {label}"


@pytest.mark.parametrize(
    ("entity", "label", "rec"),
    GOOD_VARIANTS,
    ids=[f"{e}:{label}" for e, label, _ in GOOD_VARIANTS],
)
def test_good_variant_accepted_by_both(entity: str, label: str, rec: dict[str, Any]) -> None:
    assert Draft202012Validator(_schema(entity)).is_valid(rec), label
    assert _model_accepts(ENTITY_MODELS[entity], rec), label


def test_every_entity_has_a_bad_sample() -> None:
    assert set(BAD) == set(ENTITY_MODELS)
    assert all(len(cases) >= 1 for cases in BAD.values())


@pytest.mark.parametrize("entity", sorted(ENTITY_MODELS))
def test_schema_and_model_declare_same_fields(entity: str) -> None:
    schema = _schema(entity)
    model = ENTITY_MODELS[entity]
    assert set(schema["properties"]) == set(model.model_fields)
    required = {name for name, f in model.model_fields.items() if f.is_required()}
    assert set(schema["required"]) == required
    assert schema["additionalProperties"] is False
