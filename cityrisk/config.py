"""Load and validate everything under ``config/`` (research.md §11, §12; defects.md D-004…D-006).

Config directory resolution: ``$CITYRISK_CONFIG_DIR`` if set, else ``./config`` when it exists,
else the repo's ``config/`` next to this package.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Any, Literal, Self, get_args

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from cityrisk.models import ExposureClass, Sector, Segmentation, Weakness

Prob = Annotated[float, Field(ge=0, le=1)]
PosInt = Annotated[int, Field(gt=0)]
PosFloat = Annotated[float, Field(gt=0)]

REF_PATTERN = (
    r"^(CERT-In Smart City §\d+(\.\d+)?|CEA Regulations 2026|CISA AA23-335A"
    r"|ACSC OT Principles 2024|CISA OT Asset Inventory 2025)"
)
RESERVED_SCENARIOS = frozenset({"baseline", "cache", "replay"})
EffectKey = Literal[
    "set_segmentation",
    "set_mfa",
    "set_monitored",
    "remove_vuln",
    "remove_weakness",
    "set_exposure_class",
    "tolerance_hours_delta",
]


class _Cfg(BaseModel):
    # allow_inf_nan=False: an infinite weight would overflow impact (defects.md D-411)
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


def _exact_keys(keys: Iterable[str], expected: tuple[str, ...], name: str) -> None:
    found = set(keys)
    if found != set(expected):
        raise ValueError(f"{name} keys must be exactly {sorted(expected)}, got {sorted(found)}")


def _ordered_pair(lo: float, hi: float, name: str) -> None:
    if not lo < hi:
        raise ValueError(f"{name}: expected lo < hi, got [{lo}, {hi}]")


# --------------------------------------------------------------------------- assumptions


class Uncertainty(_Cfg):
    outer_draws: PosInt
    inner_trials: PosInt
    beta_concentration: PosFloat
    backup_jitter: tuple[PosFloat, PosFloat]

    @model_validator(mode="after")
    def _check(self) -> Self:
        _ordered_pair(*self.backup_jitter, "uncertainty.backup_jitter")
        return self


class Planner(_Cfg):
    budget_hours: PosFloat
    ot_patch_window_max_days: Annotated[int, Field(ge=0)]
    candidate_cap: PosInt


class UrgencyBands(_Cfg):
    h24: Prob
    d7: Prob

    @model_validator(mode="after")
    def _check(self) -> Self:
        _ordered_pair(self.h24, self.d7, "urgency_bands")
        return self


class ThreatLevelRatios(_Cfg):
    elevated: Annotated[float, Field(gt=1)]
    high: Annotated[float, Field(gt=1)]

    @model_validator(mode="after")
    def _check(self) -> Self:
        _ordered_pair(self.elevated, self.high, "threat_level_ratios")
        return self


class Assumptions(_Cfg):
    """research.md §11 plus the keys P0 declares for later phases (D-006)."""

    seed: Annotated[int, Field(ge=0)]
    profile: str
    horizon_hours: PosFloat
    cascade_step_hours: PosFloat
    mc_trials: PosInt
    mc_trials_report: PosInt
    max_hops: PosInt
    kev_floor: Prob
    kev_ransomware_floor: Prob
    weakness_floor: dict[Weakness, Prob]
    edr_factor: Prob
    entry_weight: dict[ExposureClass, Prob]
    seg_base: dict[Segmentation, Prob]
    mfa_factor: Prob
    monitored_factor: Prob
    life_safety_multiplier: Annotated[float, Field(ge=0)]
    icu_weight: Annotated[float, Field(ge=0)]
    econ_weight: Annotated[float, Field(ge=0)]
    lr_bins: PosInt
    lr_clip: tuple[PosFloat, PosFloat]
    uncertainty: Uncertainty
    planner: Planner
    urgency_bands: UrgencyBands
    threat_level_ratios: ThreatLevelRatios
    lr_window_ticks: PosInt

    @model_validator(mode="after")
    def _check(self) -> Self:
        # Every node and edge factor is a probability or a multiplier <= 1 (E19); Prob enforces it.
        _exact_keys(self.entry_weight.keys(), get_args(ExposureClass), "entry_weight")
        _exact_keys(self.seg_base.keys(), get_args(Segmentation), "seg_base")
        _ordered_pair(*self.lr_clip, "lr_clip")
        steps = self.horizon_hours / self.cascade_step_hours
        if abs(steps - round(steps)) > 1e-9:
            raise ValueError("horizon_hours must be a whole number of cascade steps")
        if self.kev_ransomware_floor < self.kev_floor:
            raise ValueError("kev_ransomware_floor must be >= kev_floor")
        return self


# --------------------------------------------------------------------------- profiles


class Profile(_Cfg):
    assets: PosInt
    mc_trials: PosInt
    sparse: bool = False
    sector_counts: dict[Sector, Annotated[int, Field(ge=0)]]

    @model_validator(mode="after")
    def _check(self) -> Self:
        _exact_keys(self.sector_counts.keys(), get_args(Sector), "sector_counts")
        total = sum(self.sector_counts.values())
        if total != self.assets:
            raise ValueError(f"sector_counts sum to {total}, expected assets={self.assets}")
        return self


# --------------------------------------------------------------------------- actions


EFFECTS_BY_TARGET: dict[str, set[str]] = {
    "vuln": {"remove_vuln"},
    "edge": {"set_segmentation", "set_mfa", "set_monitored"},
    "asset": {"remove_weakness", "set_exposure_class"},
    "dependency": {"tolerance_hours_delta"},
}


class Action(_Cfg):
    id: Annotated[str, Field(pattern=r"^[a-z_]+$")]
    target: Literal["vuln", "edge", "asset", "dependency"]
    effort_hours: PosFloat
    effect: dict[EffectKey, bool | int | float | str | list[str]]
    ot_rule_applies: bool
    description: str

    @model_validator(mode="after")
    def _check_effect(self) -> Self:
        """Effects must fit the target and can only lower risk (engine/whatif.py; D-207)."""
        wrong = set(self.effect) - EFFECTS_BY_TARGET[self.target]
        if wrong or not self.effect:
            raise ValueError(
                f"{self.id}: effect keys {sorted(self.effect)} invalid for {self.target}"
            )
        for key, value in self.effect.items():
            ok = {
                "set_segmentation": isinstance(value, str) and value in get_args(Segmentation),
                "set_mfa": value is True,
                "set_monitored": value is True,
                "remove_vuln": value is True,
                "remove_weakness": isinstance(value, list)
                and bool(value)
                and all(w in get_args(Weakness) for w in value),
                "set_exposure_class": value == "internal",
                "tolerance_hours_delta": isinstance(value, int | float)
                and not isinstance(value, bool)
                and value > 0,
            }[key]
            if not ok:
                raise ValueError(f"{self.id}: invalid value {value!r} for effect {key}")
        return self


class ActionsFile(_Cfg):
    comment: str = Field(alias="_comment")
    actions: list[Action]

    @model_validator(mode="after")
    def _check(self) -> Self:
        ids = [a.id for a in self.actions]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate action ids")
        return self


# --------------------------------------------------------------------------- controls


class Ref(_Cfg):
    ref: Annotated[str, Field(pattern=REF_PATTERN)]
    title: str | None
    note: str | None
    url: str | None
    verified: bool


class IncidentDraft(_Cfg):
    refs: list[Ref]
    reporting_window_hours: PosFloat
    sabotage_window_hours: PosFloat
    fields: list[str]


class Topics(_Cfg):
    asset_inventory: list[Ref]
    vendor: list[Ref]
    incident_draft: IncidentDraft


class Controls(_Cfg):
    comment: str = Field(alias="_comment")
    actions: dict[str, list[Ref]]
    topics: Topics

    def all_refs(self) -> list[Ref]:
        refs = [r for rs in self.actions.values() for r in rs]
        refs += self.topics.asset_inventory + self.topics.vendor + self.topics.incident_draft.refs
        return refs


# --------------------------------------------------------------------------- loaders


def config_dir() -> Path:
    env = os.environ.get("CITYRISK_CONFIG_DIR")
    if env:
        return Path(env)
    local = Path.cwd() / "config"
    if (local / "assumptions.yaml").exists():
        return local
    return Path(__file__).resolve().parent.parent / "config"


def _yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_assumptions(path: Path | None = None) -> Assumptions:
    """Load ``assumptions.yaml``; ``path`` lets fixtures supply their own file (P2 mini_city)."""
    return Assumptions.model_validate(_yaml(path or config_dir() / "assumptions.yaml"))


def load_profiles() -> dict[str, Profile]:
    raw = _yaml(config_dir() / "profiles.yaml")
    return {name: Profile.model_validate(body) for name, body in raw.items()}


def load_profile(name: str) -> Profile:
    profiles = load_profiles()
    if name not in profiles:
        raise KeyError(f"unknown profile {name!r}; known: {sorted(profiles)}")
    return profiles[name]


def load_actions() -> list[Action]:
    raw = json.loads((config_dir() / "actions.json").read_text(encoding="utf-8"))
    return list(ActionsFile.model_validate(raw).actions)


class Twin(_Cfg):
    """config/twin.json: the failover-twin what-if action (both numbers are ASSUMPTIONS)."""

    id: Annotated[str, Field(pattern=r"^[a-z_]+$")]
    effort_hours: PosFloat
    failover_restore_hours: PosFloat
    description: str


class TwinFile(_Cfg):
    comment: str = Field(alias="_comment")
    twin: Twin


def load_twin() -> Twin:
    raw = json.loads((config_dir() / "twin.json").read_text(encoding="utf-8"))
    return TwinFile.model_validate(raw).twin


class LabConfig(_Cfg):
    """config/lab_events.yaml: hand-set event likelihood ratios for the lab replay (ASSUMPTIONs)."""

    asset_id: str
    tick_seconds: PosFloat
    events: dict[str, PosFloat]


def load_lab() -> LabConfig:
    return LabConfig.model_validate(_yaml(config_dir() / "lab_events.yaml"))


def load_controls() -> Controls:
    raw = json.loads((config_dir() / "controls.json").read_text(encoding="utf-8"))
    return Controls.model_validate(raw)


class AttackMap(_Cfg):
    """config/attack_map.yaml: ATT&CK for ICS technique IDs per hop feature (P2-4)."""

    entry_exposure: dict[str, list[str]]
    lateral: list[str]
    vulnerability: list[str]
    weakness: dict[str, list[str]]
    asset_type: dict[str, list[str]]

    def all_ids(self) -> set[str]:
        ids = set(self.lateral) | set(self.vulnerability)
        for group in (self.entry_exposure, self.weakness, self.asset_type):
            ids |= {t for ts in group.values() for t in ts}
        return ids


def load_attack_map() -> AttackMap:
    return AttackMap.model_validate(_yaml(config_dir() / "attack_map.yaml"))


def load_scenarios() -> dict[str, list[dict[str, Any]]]:
    raw = _yaml(config_dir() / "scenarios.yaml") or {}
    bad = RESERVED_SCENARIOS & set(raw)
    if bad:
        raise ValueError(f"reserved scenario names used: {sorted(bad)}")
    for name, overrides in raw.items():
        if not isinstance(overrides, list):
            raise ValueError(f"scenario {name!r} must be a list of overrides")
    return dict(raw)


_NOTE_LINE = re.compile(r"^(?P<indent> *)(?P<key>[a-z0-9_]+):[^#]*#\s*(?P<note>.+?)\s*$")


def load_assumption_notes(path: Path | None = None) -> dict[str, str]:
    """Map dotted assumption keys to the trailing-comment badge text in ``assumptions.yaml``.

    Keys inside a flow mapping (``{a: 1, b: 2}``) share their parent's note.
    """
    notes: dict[str, str] = {}
    stack: list[tuple[int, str]] = []
    text = (path or config_dir() / "assumptions.yaml").read_text(encoding="utf-8")
    for line in text.splitlines():
        m = re.match(r"^(?P<indent> *)(?P<key>[a-z0-9_]+):", line)
        if not m:
            continue
        indent = len(m.group("indent"))
        while stack and stack[-1][0] >= indent:
            stack.pop()
        dotted = ".".join([k for _, k in stack] + [m.group("key")])
        stack.append((indent, m.group("key")))
        nm = _NOTE_LINE.match(line)
        if nm:
            notes[dotted] = nm.group("note")
    return notes
