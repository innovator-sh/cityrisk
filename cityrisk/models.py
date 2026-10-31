"""Pydantic v2 models mirroring ``schemas/*.schema.json`` (schema version v1, frozen after P0).

Hand-written to match the JSON Schemas field for field; ``tests/test_schema_valid.py`` checks that
both accept the same good samples, reject the same bad ones, and declare the same properties and
required sets. Models are strict (no type coercion) so they agree with JSON Schema typing.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SCHEMA_VERSION = "v1"

Sector = Literal[
    "power", "water", "telecom", "health", "transport", "iccc_iot", "it_support", "finance"
]
Zone = Literal["internet", "dmz", "corp_it", "ot_l3", "ot_l2", "ot_l1"]
ExposureClass = Literal["internet", "vendor", "corp_it", "ot"]
Weakness = Literal[
    "default_creds",
    "snmp_misconfig",
    "remote_access_unrestricted",
    "legacy_os",
    "shared_vendor_creds",
    "flat_it_ot",
]
BadgeKind = Literal["FEED", "MODEL", "GRAPH", "ASSUMPTION", "SYNTHETIC"]
DepType = Literal["power", "water", "telecom", "control", "data"]
Segmentation = Literal["flat", "vlan", "firewalled", "unidirectional"]
CvssSource = Literal["NVD", "CNA", "CISA"]
KevRansomware = Literal["Known", "Unknown"]
FixType = Literal["patch", "config", "upgrade", "none"]
PSource = Literal["EPSS", "KEV_FLOOR", "MODEL", "WEAKNESS_FLOOR"]
SbomFormat = Literal["SPDX", "CycloneDX", "none"]

# Widened from research.md §6.1 `\d{3}` so the 5,000-asset state profile fits (defects.md D-003).
ASSET_ID_PATTERN = r"^[A-Z]{2,4}-\d{3,4}$"
CVE_ID_PATTERN = r"^CVE-\d{4}-\d{4,}$"
DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"

AssetId = Annotated[str, Field(pattern=ASSET_ID_PATTERN)]
NonEmptyStr = Annotated[str, Field(min_length=1)]
NonNegFloat = Annotated[float, Field(ge=0)]
Probability = Annotated[float, Field(ge=0, le=1)]
IsoDate = Annotated[str, Field(pattern=DATE_PATTERN)]
FieldName = Annotated[str, Field(pattern=r"^[a-z_]+$")]


class _Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class Asset(_Record):
    """research.md §6.1."""

    asset_id: AssetId
    name: NonEmptyStr
    sector: Sector
    asset_type: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
    zone: Zone
    purdue_level: Annotated[int, Field(ge=0, le=5)]
    lat: Annotated[float, Field(ge=-90, le=90)]
    lon: Annotated[float, Field(ge=-180, le=180)]
    exposure_class: ExposureClass
    exposed_services: list[str] = []
    os_firmware: str | None = None
    vendor_id: str | None = None
    cpe_list: list[str] = []
    weaknesses: list[Weakness] = []
    edr: bool
    patchable: bool
    patch_window_days: Annotated[int, Field(ge=0)]
    population_served: NonNegFloat  # number, not integer: §16 fixture uses 20/24 (D-002)
    life_safety: Annotated[int, Field(ge=0, le=3)]
    icu_beds: NonNegFloat = 0.0
    txn_per_hr: NonNegFloat = 0.0
    restore_time_hours: Annotated[float, Field(gt=0)]
    owner: str | None = None
    provenance: dict[FieldName, BadgeKind]

    @field_validator("weaknesses")
    @classmethod
    def _unique_weaknesses(cls, v: list[Weakness]) -> list[Weakness]:
        if len(set(v)) != len(v):
            raise ValueError("weaknesses must be unique")
        return v


class Dependency(_Record):
    """research.md §6.2. ``src`` provides, ``dst`` consumes."""

    src: AssetId
    dst: AssetId
    dep_type: DepType
    redundancy_group: NonEmptyStr
    tolerance_hours: NonNegFloat


class NetworkEdge(_Record):
    """research.md §6.3."""

    src: AssetId
    dst: AssetId
    segmentation: Segmentation
    mfa: bool
    monitored: bool
    crosses_zone: bool
    protocol: NonEmptyStr


class Vulnerability(_Record):
    """research.md §6.4. All fields are required; feed gaps are explicit nulls."""

    asset_id: AssetId
    cve_id: Annotated[str, Field(pattern=CVE_ID_PATTERN)]
    cvss_base: Annotated[float, Field(ge=0, le=10)]
    cvss_vector: str | None
    cvss_source: CvssSource
    epss: Probability | None
    epss_percentile: Probability | None
    epss_date: IsoDate | None
    epss_model: str | None
    in_kev: bool
    kev_date_added: IsoDate | None
    kev_ransomware: KevRansomware | None
    fix_available: bool
    fix_type: FixType
    p_source: PSource

    @model_validator(mode="after")
    def _consistency(self) -> Self:
        if self.in_kev and (self.kev_date_added is None or self.kev_ransomware is None):
            raise ValueError("in_kev=true requires kev_date_added and kev_ransomware")
        if not self.in_kev and (self.kev_date_added is not None or self.kev_ransomware is not None):
            raise ValueError("in_kev=false requires kev_date_added and kev_ransomware to be null")
        if self.p_source == "EPSS" and self.epss is None:
            raise ValueError("p_source=EPSS requires an epss value")
        if self.p_source == "KEV_FLOOR" and not self.in_kev:
            raise ValueError("p_source=KEV_FLOOR requires in_kev=true")
        return self


class Vendor(_Record):
    """research.md §6.5."""

    vendor_id: NonEmptyStr
    name: NonEmptyStr
    remote_access: bool
    shared_creds: bool
    sbom_format: SbomFormat


ENTITY_MODELS: dict[str, type[_Record]] = {
    "asset": Asset,
    "dependency": Dependency,
    "network_edge": NetworkEdge,
    "vulnerability": Vulnerability,
    "vendor": Vendor,
}
