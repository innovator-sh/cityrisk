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
import numpy.typing as npt

from cityrisk.config import Action, load_actions
from cityrisk.models import Asset, Dependency, ExposureClass, NetworkEdge, Vulnerability
from engine.attack_mc import MC_KEYS, run
from engine.provenance import Badge, graph_badge
from engine.risk import RISK_KEYS, set_down_ever, set_impacts, trial_impacts, unique_rows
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


def _edge_rows(state: CityState, target: str) -> list[int]:
    src, sep, dst = target.partition("->")
    rows = [i for i, e in enumerate(state.edges) if e.src == src and e.dst == dst]
    if not sep or not rows:
        raise ValueError(f"no edge {target!r}")
    return rows


def _apply_one(new: CityState, spec: Action, act: ActionInstance) -> bool:
    """Apply one action's effect to ``new``'s records; return True if anything changed.

    Every effect can only lower risk: segmentation is applied only when it lowers seg_base, MFA
    and monitoring can only be switched on, exposure only moves to a lower entry weight, and
    tolerance deltas are positive (validated at config load). Updated records are re-validated.
    """
    a = new.assumptions
    eff = spec.effect
    changed = False
    if spec.target == "vuln":
        asset_id, _, cve_id = act.target.partition(":")
        kept = [v for v in new.vulns[asset_id] if v.cve_id != cve_id]
        changed = len(kept) != len(new.vulns[asset_id])
        new.vulns[asset_id] = kept
    elif spec.target == "edge":
        for i in _edge_rows(new, act.target):
            e = new.edges[i]
            update: dict[str, object] = {}
            seg = eff.get("set_segmentation")
            if isinstance(seg, str) and a.seg_base[seg] < a.seg_base[e.segmentation]:  # type: ignore[index]
                update["segmentation"] = seg
            if eff.get("set_mfa") is True and not e.mfa:
                update["mfa"] = True
            if eff.get("set_monitored") is True and not e.monitored:
                update["monitored"] = True
            if update:
                new.edges[i] = NetworkEdge.model_validate({**e.model_dump(), **update})
                changed = True
    elif spec.target == "asset":
        if act.target not in new.index:
            raise ValueError(f"{act.id}: unknown asset {act.target!r}")
        i = new.index[act.target]
        asset = new.assets[i]
        update = {}
        removed = eff.get("remove_weakness")
        if isinstance(removed, list):
            kept_w = [w for w in asset.weaknesses if w not in removed]
            if kept_w != asset.weaknesses:
                update["weaknesses"] = kept_w
        if eff.get("set_exposure_class") == "internal":
            target_class: ExposureClass = "ot" if asset.zone.startswith("ot_") else "corp_it"
            if a.entry_weight[target_class] < a.entry_weight[asset.exposure_class]:
                update["exposure_class"] = target_class
        if update:
            new.assets[i] = Asset.model_validate({**asset.model_dump(), **update})
            changed = True
    elif spec.target == "dependency":
        delta = eff.get("tolerance_hours_delta")
        hits = [k for k, d in enumerate(new.deps) if d.redundancy_group == act.target]
        if not hits:
            raise ValueError(f"{act.id}: unknown dependency group {act.target!r}")
        if isinstance(delta, int | float) and not isinstance(delta, bool) and delta > 0:
            for k in hits:
                d = new.deps[k]
                new.deps[k] = Dependency.model_validate(
                    {**d.model_dump(), "tolerance_hours": d.tolerance_hours + float(delta)}
                )
            changed = True
    return changed


def _ot_refusal(asset: Asset, spec: Action, max_window: int) -> str | None:
    """The OT rule (§10.9): why a patch on ``asset`` is refused, or None if it is allowed."""
    if not spec.ot_rule_applies:
        return None
    if not asset.patchable:
        return f"OT rule: {asset.asset_id} is not patchable"
    if asset.patch_window_days > max_window:
        return f"OT rule: patch window {asset.patch_window_days} d > {max_window} d"
    return None


def _patch_refusal(
    asset: Asset, cve_id: str, vulns: list[Vulnerability], spec: Action, max_window: int
) -> str | None:
    """Why a patch is refused: the OT rule (§10.9), or no fix exists (D-513); None if allowed."""
    reason = _ot_refusal(asset, spec, max_window)
    if reason is not None:
        return reason
    if spec.target == "vuln" and any(v.cve_id == cve_id and not v.fix_available for v in vulns):
        return f"No fix available: {cve_id} has no vendor fix (fix_type none)"
    return None


def _alternatives(state: CityState, asset_id: str) -> tuple[ActionInstance, ...]:
    """Compensating actions for a refused patch that would actually change something."""
    specs = _actions()
    candidates = [
        ActionInstance(act, f"{e.src}->{e.dst}")
        for e in state.edges
        if e.dst == asset_id
        for act in ("segment", "enable_mfa", "monitor")
    ]
    candidates += [
        ActionInstance("disable_service", asset_id),
        ActionInstance("remove_exposure", asset_id),
    ]
    useful = (c for c in candidates if _apply_one(state.copy(), specs[c.id], c))
    return tuple(dict.fromkeys(useful))  # parallel edges would repeat an alternative (D-512)


@dataclass(frozen=True)
class Candidate:
    action: ActionInstance
    refused: str | None  # the OT-rule reason when ``apply`` would refuse it


def candidate_actions(state: CityState, asset_id: str) -> list[Candidate]:
    """Every (action, target) on ``asset_id`` that would change something (D-405).

    Patches for each CVE (flagged when the OT rule refuses them), edge actions on edges into the
    asset, asset actions, and backup upgrades on groups the asset consumes. Order: actions.json,
    then target. Controls already in place are skipped, as in refusal alternatives.
    """
    i = state.index[asset_id]  # KeyError for an unknown asset
    asset = state.assets[i]
    max_window = state.assumptions.planner.ot_patch_window_max_days
    out: list[Candidate] = []
    for spec in _actions().values():
        if spec.target == "vuln":
            targets = [
                f"{asset_id}:{v.cve_id}"
                for v in sorted(state.vulns[asset_id], key=lambda v: v.cve_id)
            ]
        elif spec.target == "edge":
            targets = list(
                dict.fromkeys(f"{e.src}->{e.dst}" for e in state.edges if e.dst == asset_id)
            )
        elif spec.target == "asset":
            targets = [asset_id]
        else:
            targets = sorted({d.redundancy_group for d in state.deps if d.dst == asset_id})
        for target in targets:
            act = ActionInstance(spec.id, target)
            if _apply_one(state.copy(), spec, act):
                cve = target.partition(":")[2]
                vulns = state.vulns[asset_id]
                out.append(Candidate(act, _patch_refusal(asset, cve, vulns, spec, max_window)))
    return out


def apply(state: CityState, actions: list[ActionInstance]) -> tuple[CityState, list[Refusal]]:
    """Apply actions to a copy of ``state``; overrides on ``state`` survive (D-204)."""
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
            if all(v.cve_id != cve_id for v in new.vulns[asset_id]):
                raise ValueError(f"{act.id}: {cve_id} is not on {asset_id}")
            asset = new.assets[new.index[asset_id]]
            reason = _patch_refusal(asset, cve_id, new.vulns[asset_id], spec, max_window)
            if reason is not None:
                refusals.append(Refusal(act, reason, _alternatives(new, asset_id)))
                continue
        _apply_one(new, spec, act)
    new.refresh()
    return new, refusals


def _tolerance_only_impacts(
    before: CityState, after: CityState, compromised: npt.NDArray[np.bool_], groups: list[str]
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Exact per-trial impacts when only group tolerances changed (D-211).

    A set's cascade can change only if, in the baseline cascade, every provider of a changed group
    was down at some time; all other sets keep their impact, so only those sets are re-cascaded.
    """
    assert before.groups is not None
    unique, inverse = unique_rows(compromised)
    imp_b = set_impacts(before, unique)
    down = set_down_ever(before, unique)
    affected = np.zeros(len(unique), dtype=bool)
    for gid in set(groups):
        g = before.groups.group_ids.index(gid)
        providers = before.groups.providers[g].indices
        affected |= down[:, providers].all(axis=1)
    imp_a = imp_b.copy()
    if affected.any():
        imp_a[affected] = set_impacts(after, unique[affected])
    return imp_b[inverse], imp_a[inverse]


def run_whatif(
    state: CityState,
    actions: list[ActionInstance],
    trials: int | None = None,
    seed: int | None = None,
) -> WhatIfResult:
    after_state, refusals = apply(state, actions)
    specs = _actions()
    groups = (
        [a.target for a in actions]
        if actions and all(specs[a.id].target == "dependency" for a in actions)
        else None
    )
    return compare_states(state, after_state, refusals, trials, seed, groups)


def compare_states(
    state: CityState,
    after_state: CityState,
    refusals: list[Refusal],
    trials: int | None = None,
    seed: int | None = None,
    tolerance_groups: list[str] | None = None,
) -> WhatIfResult:
    """Before/after city risk with common random numbers (shared by ``run_whatif`` and the twin).

    ``tolerance_groups`` is set when only dependency tolerances changed (D-211).
    """
    mc_before = run(state, trials, seed)
    if tolerance_groups is not None:
        imp_before, imp_after = _tolerance_only_impacts(
            state, after_state, mc_before.compromised, tolerance_groups
        )
        mc_after = mc_before  # dependencies do not enter the Monte Carlo
    else:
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
            {"p_before": graph_badge(MC_KEYS), "p_after": graph_badge(MC_KEYS)},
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
