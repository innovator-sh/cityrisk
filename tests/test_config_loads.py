"""P0-4: every config file loads, validates and matches research.md §11–§12."""

from __future__ import annotations

import re
from typing import Any, get_args

import pytest
import yaml

from cityrisk import config
from cityrisk.models import Sector

# research.md §11, verbatim values. A change here must be a deliberate, logged decision.
RESEARCH_11: dict[str, Any] = {
    "seed": 42,
    "profile": "demo",
    "horizon_hours": 24,
    "cascade_step_hours": 0.25,
    "mc_trials": 5000,
    "mc_trials_report": 20000,
    "max_hops": 12,
    "kev_floor": 0.85,
    "kev_ransomware_floor": 0.95,
    "weakness_floor": {
        "default_creds": 0.6,
        "snmp_misconfig": 0.6,
        "remote_access_unrestricted": 0.5,
        "shared_vendor_creds": 0.6,
    },
    "edr_factor": 0.8,
    "entry_weight": {"internet": 1.0, "vendor": 0.7, "corp_it": 0.4, "ot": 0.15},
    "seg_base": {"flat": 0.8, "vlan": 0.5, "firewalled": 0.1, "unidirectional": 0.0},
    "mfa_factor": 0.3,
    "monitored_factor": 0.7,
    "life_safety_multiplier": 2.0,
    "icu_weight": 3.0,
    "econ_weight": 0.01,
    "lr_bins": 10,
    "lr_clip": [0.5, 20],
    "uncertainty": {
        "outer_draws": 40,
        "inner_trials": 1000,
        "beta_concentration": 20,
        "backup_jitter": [0.7, 1.3],
    },
    "planner": {"budget_hours": 40, "ot_patch_window_max_days": 30},
    "urgency_bands": {"h24": 0.05, "d7": 0.20},
}
# Deliberate, logged deviations from the §11 values above (key -> value in config).
DEVIATIONS: dict[str, Any] = {
    "entry_weight.ot": 0.0,  # research.md says 0.15; measured and decided in P2 (defects.md D-101)
}
# Declared in P0 for later phases (defects.md D-006).
P0_DECLARED: dict[str, Any] = {
    "planner.candidate_cap": 200,
    "threat_level_ratios": {"elevated": 1.1, "high": 1.3},
    "lr_window_ticks": 5,
}
# research.md §12.1: id -> (target, effort_hours)
RESEARCH_12_1 = {
    "patch_cve": ("vuln", 4),
    "enable_mfa": ("edge", 3),
    "remove_default_creds": ("asset", 1),
    "remove_exposure": ("asset", 2),
    "segment": ("edge", 6),
    "unidirectional_gateway": ("edge", 16),
    "disable_service": ("asset", 1),
    "monitor": ("edge", 2),
    "backup_upgrade": ("dependency", 8),
}


def _raw_assumptions() -> dict[str, Any]:
    raw: dict[str, Any] = yaml.safe_load((config.config_dir() / "assumptions.yaml").read_text())
    return raw


def _flatten(d: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(_flatten(v, f"{key}."))
        else:
            out[key] = v
    return out


def test_assumptions_validate() -> None:
    a = config.load_assumptions()
    assert a.seed == 42
    assert a.profile in config.load_profiles()


def test_every_research_11_key_present_with_its_value() -> None:
    raw = _flatten(_raw_assumptions())
    for key, value in _flatten(RESEARCH_11).items():
        assert key in raw, f"missing §11 key {key}"
        expected = DEVIATIONS.get(key, value)
        assert raw[key] == expected, f"{key}: {raw[key]!r} != {expected!r} (§11 / D-101)"


def test_p0_declared_keys_present() -> None:
    raw = _flatten(_raw_assumptions())
    for key, value in _flatten(P0_DECLARED).items():
        assert raw.get(key) == value, key


def test_no_factor_exceeds_one() -> None:
    """E19: every node and edge factor is <= 1."""
    a = config.load_assumptions()
    factors = [a.edr_factor, a.mfa_factor, a.monitored_factor]
    factors += list(a.entry_weight.values()) + list(a.seg_base.values())
    factors += list(a.weakness_floor.values())
    assert all(0 <= f <= 1 for f in factors)


def test_every_assumption_key_has_badge_note() -> None:
    notes = config.load_assumption_notes()
    raw = _raw_assumptions()
    for key in raw:
        assert key in notes, f"assumption {key} has no badge comment"
    for sub in raw["weakness_floor"]:
        assert f"weakness_floor.{sub}" in notes


def test_profiles_sum_to_assets() -> None:
    profiles = config.load_profiles()
    assert set(profiles) == {"demo", "city", "state"}
    for p in profiles.values():
        assert set(p.sector_counts) == set(get_args(Sector))
        assert sum(p.sector_counts.values()) == p.assets
    demo = profiles["demo"]
    assert (demo.assets, demo.mc_trials) == (90, 5000)
    assert demo.sector_counts["transport"] == 12
    assert demo.sector_counts["finance"] == 0  # banks off (§2 row 2)
    assert (profiles["city"].assets, profiles["state"].assets) == (600, 5000)
    assert profiles["state"].sparse and profiles["state"].mc_trials == 2000


def test_bad_profile_sum_rejected() -> None:
    body = {"assets": 10, "mc_trials": 1, "sector_counts": dict.fromkeys(get_args(Sector), 1)}
    with pytest.raises(ValueError, match="sum to 8"):
        config.Profile.model_validate(body)


def test_actions_match_research_12_1() -> None:
    actions = {a.id: a for a in config.load_actions()}
    assert set(actions) == set(RESEARCH_12_1)
    for aid, (target, effort) in RESEARCH_12_1.items():
        assert (actions[aid].target, actions[aid].effort_hours) == (target, effort), aid
    assert actions["patch_cve"].ot_rule_applies
    assert sum(a.ot_rule_applies for a in actions.values()) == 1
    assert actions["segment"].effect == {"set_segmentation": "firewalled"}
    assert actions["backup_upgrade"].effect == {"tolerance_hours_delta": 12}


def test_every_controls_ref_is_whitelisted() -> None:
    controls = config.load_controls()
    pattern = re.compile(config.REF_PATTERN)
    refs = controls.all_refs()
    assert refs
    for r in refs:
        assert pattern.match(r.ref), r.ref


def test_controls_cover_every_action() -> None:
    controls = config.load_controls()
    action_ids = {a.id for a in config.load_actions()}
    assert set(controls.actions) == action_ids
    assert all(controls.actions[a] for a in action_ids)


def test_incident_draft_entry() -> None:
    inc = config.load_controls().topics.incident_draft
    assert inc.reporting_window_hours == 6
    assert inc.sabotage_window_hours == 24
    assert {"asset", "sector", "suspected_vector", "affected_services"} <= set(inc.fields)
    assert any(r.ref == "CEA Regulations 2026" for r in inc.refs)


def test_unwhitelisted_ref_rejected() -> None:
    with pytest.raises(ValueError):
        config.Ref.model_validate(
            {
                "ref": "NIST CSF 2.0 PR.AA",
                "title": None,
                "note": None,
                "url": None,
                "verified": False,
            }
        )


def test_scenarios_declared() -> None:
    scenarios = config.load_scenarios()
    assert set(scenarios) == {"vendor_compromise", "iot_botnet", "insider_sldc"}
    assert not config.RESERVED_SCENARIOS & set(scenarios)


@pytest.mark.parametrize(
    ("target", "effect"),
    [
        ("edge", {"set_segmentation": "airgap"}),
        ("edge", {"set_mfa": False}),  # controls may only switch protections on
        ("edge", {"remove_vuln": True}),  # key not valid for the target
        ("dependency", {"tolerance_hours_delta": -4}),
        ("asset", {"remove_weakness": ["weak_password"]}),
        ("asset", {"set_exposure_class": "internet"}),
        ("vuln", {}),
    ],
)
def test_invalid_action_effects_rejected(target: str, effect: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        config.Action.model_validate(
            {
                "id": "x",
                "target": target,
                "effort_hours": 1,
                "effect": effect,
                "ot_rule_applies": False,
                "description": "d",
            }
        )
