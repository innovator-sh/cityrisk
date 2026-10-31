"""What-if: apply actions and measure the city-wide change (P2-8; research.md §12.1, §10.9).

Each action's ``effect`` (config/actions.json) is interpreted here:
``set_segmentation``, ``set_mfa``, ``set_monitored`` (edge), ``remove_vuln`` (vuln),
``remove_weakness`` (asset; list), ``set_exposure_class`` (asset; ``internal`` -> corp_it for
internet/dmz/corp_it zones, ot for ot_* zones, never raising the entry weight),
``tolerance_hours_delta`` (dependency group). Effects change values, never shapes (D-019).

Targets: vuln ``ASSET:CVE``, edge ``SRC->DST``, asset ``ASSET``, dependency ``GROUP``.
OT rule: ``patch_cve`` is refused when the asset is not patchable or its patch window exceeds
``planner.ot_patch_window_max_days``; the refusal lists compensating actions.
``run_whatif`` compares before/after with common random numbers.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from cityrisk.config import Action, load_actions
from cityrisk.models import ExposureClass
from engine.attack_mc import run
from engine.provenance import Badge
from engine.risk import RISK_KEYS, trial_impacts
from engine.state import CityState


@dataclass(frozen=True)
class ActionInstance:
    id: str
    target: str


@dataclass(frozen=True)
class Refusal:
    action: ActionInstance
    reason: str
    alternatives: tuple[ActionInstance, ...]


@dataclass
class ChangedAsset:
    asset_id: str
    p_before: float
    p_after: float
    badges: dict[str, Badge] = field(default_factory=dict)


@dataclass
class WhatIfResult:
    before: float
    after: float
    delta: float  # after - before (negative = risk removed)
    delta_se: float  # paired standard error
    delta_pct: float
    changed_assets: list[ChangedAsset]
    refusals: list[Refusal]
    badges: dict[str, Badge] = field(default_factory=dict)


def _actions() -> dict[str, Action]:
    return {a.id: a for a in load_actions()}


def _alternatives(state: CityState, asset_id: str) -> tuple[ActionInstance, ...]:
    alts = [
        ActionInstance(act, f"{e.src}->{e.dst}")
        for e in state.edges
        if e.dst == asset_id
        for act in ("segment", "enable_mfa", "monitor")
    ]
    alts += [
        ActionInstance("disable_service", asset_id),
        ActionInstance("remove_exposure", asset_id),
    ]
    return tuple(alts)


def apply(state: CityState, actions: list[ActionInstance]) -> tuple[CityState, list[Refusal]]:
    specs = _actions()
    new = state.copy()
    refusals: list[Refusal] = []
    max_window = state.assumptions.planner.ot_patch_window_max_days
    for act in actions:
        spec = specs.get(act.id)
        if spec is None:
            raise ValueError(f"unknown action {act.id!r}")
        if spec.target == "vuln":
            asset_id, sep, cve_id = act.target.partition(":")
            if not sep or asset_id not in new.index:
                raise ValueError(f"{act.id}: vuln target must be ASSET:CVE, got {act.target!r}")
            asset = new.assets[new.index[asset_id]]
            if spec.ot_rule_applies and (
                not asset.patchable or asset.patch_window_days > max_window
            ):
                reason = (
                    f"OT rule: {asset_id} is not patchable"
                    if not asset.patchable
                    else f"OT rule: patch window {asset.patch_window_days} d > {max_window} d"
                )
                refusals.append(Refusal(act, reason, _alternatives(new, asset_id)))
                continue
            if spec.effect.get("remove_vuln"):
                kept = [v for v in new.vulns[asset_id] if v.cve_id != cve_id]
                if len(kept) == len(new.vulns[asset_id]):
                    raise ValueError(f"{act.id}: {cve_id} is not on {asset_id}")
                new.vulns[asset_id] = kept
        elif spec.target == "edge":
            src, sep, dst = act.target.partition("->")
            idx = [i for i, e in enumerate(new.edges) if e.src == src and e.dst == dst]
            if not sep or not idx:
                raise ValueError(f"{act.id}: no edge {act.target!r}")
            update: dict[str, object] = {}
            if "set_segmentation" in spec.effect:
                update["segmentation"] = spec.effect["set_segmentation"]
            if "set_mfa" in spec.effect:
                update["mfa"] = bool(spec.effect["set_mfa"])
            if "set_monitored" in spec.effect:
                update["monitored"] = bool(spec.effect["set_monitored"])
            for i in idx:
                new.edges[i] = new.edges[i].model_copy(update=update)
        elif spec.target == "asset":
            if act.target not in new.index:
                raise ValueError(f"{act.id}: unknown asset {act.target!r}")
            i = new.index[act.target]
            asset = new.assets[i]
            removed = spec.effect.get("remove_weakness")
            if isinstance(removed, list):
                asset = asset.model_copy(
                    update={"weaknesses": [w for w in asset.weaknesses if w not in removed]}
                )
            if spec.effect.get("set_exposure_class") == "internal":
                target_class: ExposureClass = "ot" if asset.zone.startswith("ot_") else "corp_it"
                weights = new.assumptions.entry_weight
                if weights[target_class] < weights[asset.exposure_class]:
                    asset = asset.model_copy(update={"exposure_class": target_class})
            new.assets[i] = asset
        elif spec.target == "dependency":
            delta = float(spec.effect.get("tolerance_hours_delta", 0.0))  # type: ignore[arg-type]
            hits = [k for k, d in enumerate(new.deps) if d.redundancy_group == act.target]
            if not hits:
                raise ValueError(f"{act.id}: unknown dependency group {act.target!r}")
            for k in hits:
                d = new.deps[k]
                new.deps[k] = d.model_copy(update={"tolerance_hours": d.tolerance_hours + delta})
    new.refresh()
    return new, refusals


def run_whatif(
    state: CityState,
    actions: list[ActionInstance],
    trials: int | None = None,
    seed: int | None = None,
) -> WhatIfResult:
    after_state, refusals = apply(state, actions)
    mc_before = run(state, trials, seed)
    mc_after = run(after_state, trials, seed)
    imp_before = trial_impacts(state, mc_before.compromised)
    imp_after = trial_impacts(after_state, mc_after.compromised)
    diff = imp_after - imp_before
    n = mc_before.trials
    before, after = float(imp_before.mean()), float(imp_after.mean())
    delta = after - before
    se = float(diff.std(ddof=1) / math.sqrt(n)) if n > 1 else 0.0
    changed = [
        ChangedAsset(
            state.ids[i],
            float(mc_before.P[i]),
            float(mc_after.P[i]),
            {"p_before": Badge("GRAPH", "Monte Carlo"), "p_after": Badge("GRAPH", "Monte Carlo")},
        )
        for i in np.argsort(-np.abs(mc_after.P - mc_before.P), kind="stable")
        if mc_after.P[i] != mc_before.P[i]
    ]
    keys = ", ".join(sorted(RISK_KEYS))
    badges = {
        "before": Badge("GRAPH", f"city risk; {keys}"),
        "after": Badge("GRAPH", f"city risk after actions (common random numbers); {keys}"),
        "delta": Badge("GRAPH", "after - before, common random numbers"),
        "delta_se": Badge("GRAPH", "paired standard error over trials"),
        "delta_pct": Badge("GRAPH", "100 x delta / before"),
    }
    pct = 100.0 * delta / before if before else 0.0
    return WhatIfResult(before, after, delta, se, pct, changed, refusals, badges)
