"""Greedy mitigation planner vs a CVSS-first baseline under a budget (P5-4; research.md §10.9).

- Candidates (D-505, D-510): every action that would change something
  (``whatif.candidate_actions``), ranked by the gateway value G of the asset it touches
  (vuln/asset: that asset; edge: its destination; dependency group: its highest-G provider) and
  capped at ``planner.candidate_cap``.
- OT rule first: patches the engine refuses (OT rule, or no fix exists, D-513) are not
  candidates. They are reported in ``ot_refusals`` with their compensating alternatives, and any
  chosen step that is such an alternative carries ``compensating_for`` (the CVE IDs).
- Greedy (D-504): each round picks the best risk-removed-per-hour among candidates that fit the
  remaining budget and strictly lower city risk; ties go to the earlier candidate. It stops when
  nothing affordable removes risk.
- Baseline: ``patch_cve`` by descending CVSS (ties by asset, then CVE), skipping OT-refused
  patches and any that do not fit the budget.

Exact and fast (D-502): every action only lowers p_local, entry weight or edge f, and the
propagation is monotone, so lowering node i can only alter trials in which i was compromised, and
lowering an edge only trials in which it delivered a compromise (both ends compromised). Only
those trials are re-run, on the same uniforms. Tolerance changes use
the P2 fast path (D-211). Each step equals a full ``run_whatif`` of the actions chosen so far.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

from cityrisk.config import load_actions
from engine.attack_mc import MC_KEYS, percolate, run
from engine.provenance import Badge, assumption_badge, graph_badge
from engine.risk import RISK_KEYS, gateway_values, trial_impacts
from engine.state import CityState
from engine.whatif import (
    ActionInstance,
    Refusal,
    _tolerance_only_impacts,
    apply,
    candidate_actions,
)

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]


@dataclass(frozen=True)
class PlanCandidate:
    action: ActionInstance
    effort_hours: float
    touched: str  # the asset whose G ranks this candidate (D-505)
    compensating_for: tuple[str, ...]  # CVE IDs whose OT-refused patch this action replaces


@dataclass
class PlanStep:
    action: ActionInstance
    asset_id: str  # the asset the step touches (D-505, D-510)
    effort_hours: float
    delta: float  # city risk change from this step (negative = removed)
    city_risk_after: float
    cumulative_hours: float
    cumulative_removed: float  # plan start minus city_risk_after (P5-4; D-515)
    compensating_for: tuple[str, ...]
    badges: dict[str, Badge] = field(default_factory=dict)


@dataclass
class PlanResult:
    before: float
    budget_hours: float
    ours: list[PlanStep]
    baseline: list[PlanStep]
    ot_refusals: list[Refusal]
    candidates_considered: int
    trials: int
    seed: int
    badges: dict[str, Badge] = field(default_factory=dict)

    @property
    def ours_curve(self) -> list[tuple[float, float]]:
        return [(0.0, self.before)] + [(s.cumulative_hours, s.city_risk_after) for s in self.ours]

    @property
    def baseline_curve(self) -> list[tuple[float, float]]:
        return [(0.0, self.before)] + [
            (s.cumulative_hours, s.city_risk_after) for s in self.baseline
        ]


# ---- candidates --------------------------------------------------------------------------------


def _touched(state: CityState, act: ActionInstance, target_kind: str, g: FloatArray) -> str:
    if target_kind == "vuln":
        return act.target.partition(":")[0]
    if target_kind == "edge":
        return act.target.partition("->")[2]
    if target_kind == "dependency":  # the provider whose loss the upgrade buffers most (D-510)
        providers = sorted({d.src for d in state.deps if d.redundancy_group == act.target})
        return max(providers, key=lambda a: g[state.index[a]])  # ties: lowest asset ID
    return act.target


def ot_refusals(state: CityState) -> list[Refusal]:
    """Every patch the engine refuses (OT rule or no fix), with alternatives that would help."""
    out: list[Refusal] = []
    for aid in state.ids:
        for c in candidate_actions(state, aid):
            if c.refused:
                out += apply(state, [c.action])[1]
    return out


def candidates(
    state: CityState,
    gateway: FloatArray | None = None,
    cap: int | None = None,
    refusals: list[Refusal] | None = None,
) -> list[PlanCandidate]:
    specs = {a.id: a for a in load_actions()}
    g = gateway_values(state).G if gateway is None else gateway
    cap = cap or state.assumptions.planner.candidate_cap
    refused = ot_refusals(state) if refusals is None else refusals
    compensates: dict[ActionInstance, list[str]] = {}
    for r in refused:
        for alt in r.alternatives:
            compensates.setdefault(alt, []).append(r.action.target.partition(":")[2])
    pool: dict[ActionInstance, PlanCandidate] = {}
    for aid in state.ids:
        for c in candidate_actions(state, aid):
            if c.refused or c.action in pool:
                continue
            spec = specs[c.action.id]
            pool[c.action] = PlanCandidate(
                c.action,
                spec.effort_hours,
                _touched(state, c.action, spec.target, g),
                tuple(sorted(set(compensates.get(c.action, [])))),
            )
    ranked = sorted(pool.values(), key=lambda c: -g[state.index[c.touched]])  # stable
    return ranked[:cap]


# ---- exact incremental evaluation --------------------------------------------------------------


class _Evaluator:
    """The current state with its per-trial compromised sets and impacts (common random
    numbers); evaluates and applies one action at a time, re-running only affected trials."""

    def __init__(self, state: CityState) -> None:
        mc = run(state)
        self.state = state
        self.trials = mc.trials
        self.seed = mc.seed
        self.comp = mc.compromised.copy()
        self.imp = trial_impacts(state, self.comp)
        self.specs = {a.id: a for a in load_actions()}

    @property
    def city_risk(self) -> float:
        return float(self.imp.mean())

    def evaluate(self, act: ActionInstance) -> tuple[float, object]:
        """(delta, opaque update) for applying ``act`` to the current state."""
        cur = self.state
        after, refusals = apply(cur, [act])
        if refusals:
            return 0.0, None
        if self.specs[act.id].target == "dependency":
            imp_b, imp_a = _tolerance_only_impacts(cur, after, self.comp, [act.target])
            return float((imp_a - imp_b).sum() / self.trials), (after, None, None, imp_a)
        raised = (
            (after.p_local > cur.p_local).any()
            or (after.entry_w > cur.entry_w).any()
            or (after.f > cur.f).any()
        )
        if raised:  # never expected (every effect lowers values); stay exact by re-running all
            rows = np.arange(self.trials)
        else:
            # A lowered node can only change trials where it was compromised; a lowered edge
            # only trials where it delivered a compromise (source and destination compromised).
            nodes = np.flatnonzero((after.p_local < cur.p_local) | (after.entry_w < cur.entry_w))
            edges = np.flatnonzero(after.f < cur.f)
            if nodes.size == 0 and edges.size == 0:
                return 0.0, (after, np.zeros(0, dtype=np.int64), None, None)
            hit = self.comp[:, nodes].any(axis=1)
            if edges.size:
                hit |= (self.comp[:, cur.edge_src[edges]] & self.comp[:, cur.edge_dst[edges]]).any(
                    axis=1
                )
            rows = np.flatnonzero(hit)
        if rows.size == 0:
            return 0.0, (after, rows, None, None)
        sub = percolate(
            after.p_local,
            after.entry_w,
            after.edge_src,
            after.edge_dst,
            after.f,
            self.trials,
            self.seed,
            after.assumptions.max_hops,
            rows=rows,
        )
        new_imp = trial_impacts(after, sub)
        return float((new_imp - self.imp[rows]).sum() / self.trials), (after, rows, sub, new_imp)

    def commit(self, update: object) -> None:
        assert isinstance(update, tuple)
        after, rows, sub, new_imp = update
        self.state = after
        if rows is None:  # tolerance change: same compromised sets, new impacts
            self.imp = new_imp
        elif sub is not None:
            self.comp[rows] = sub
            self.imp[rows] = new_imp


def _step(
    ev: _Evaluator,
    start: float,
    before: float,
    cand: PlanCandidate,
    hours: float,
    delta_badge: Badge,
) -> PlanStep:
    after = ev.city_risk
    return PlanStep(
        cand.action,
        cand.touched,
        cand.effort_hours,
        after - before,
        after,
        hours,
        start - after,
        cand.compensating_for,
        {
            "effort_hours": assumption_badge(f"config/actions.json: {cand.action.id}.effort_hours"),
            "delta": delta_badge,
            "city_risk_after": graph_badge(RISK_KEYS),
            "cumulative_hours": assumption_badge("config/actions.json: sum of effort_hours"),
            "cumulative_removed": Badge(
                "GRAPH",
                "city risk at plan start - city risk after this step; common random numbers",
            ),
        },
    )


def _greedy(state: CityState, pool: list[PlanCandidate], budget: float) -> list[PlanStep]:
    ev = _Evaluator(state)
    start = ev.city_risk
    remaining = list(pool)
    steps: list[PlanStep] = []
    hours = 0.0
    badge = Badge("GRAPH", "greedy step: city risk after - before, common random numbers")
    while True:
        best: tuple[float, int, object] | None = None
        for i, c in enumerate(remaining):
            if hours + c.effort_hours > budget:
                continue
            delta, update = ev.evaluate(c.action)
            if delta >= 0.0:
                continue
            ratio = -delta / c.effort_hours
            if best is None or ratio > best[0]:
                best = (ratio, i, update)
        if best is None:
            return steps
        _, i, update = best
        cand = remaining.pop(i)
        before = ev.city_risk
        ev.commit(update)
        hours += cand.effort_hours
        steps.append(_step(ev, start, before, cand, hours, badge))


def _baseline(state: CityState, refused: list[Refusal], budget: float) -> list[PlanStep]:
    effort = {a.id: a.effort_hours for a in load_actions()}["patch_cve"]
    blocked = {r.action for r in refused}
    ordered = sorted(
        (v for vs in state.vulns.values() for v in vs),
        key=lambda v: (-v.cvss_base, v.asset_id, v.cve_id),
    )
    seen: set[tuple[str, str]] = set()
    vulns = []
    for v in ordered:  # one patch per (asset, CVE): a duplicated row is not patched twice (D-512)
        if (v.asset_id, v.cve_id) not in seen:
            seen.add((v.asset_id, v.cve_id))
            vulns.append(v)
    ev = _Evaluator(state)
    start = ev.city_risk
    steps: list[PlanStep] = []
    hours = 0.0
    badge = Badge("GRAPH", "CVSS-first step: city risk after - before, common random numbers")
    for v in vulns:
        act = ActionInstance("patch_cve", f"{v.asset_id}:{v.cve_id}")
        if act in blocked or hours + effort > budget:
            continue
        _, update = ev.evaluate(act)
        before = ev.city_risk
        if update is not None:
            ev.commit(update)
        hours += effort
        cand = PlanCandidate(act, effort, v.asset_id, ())
        steps.append(_step(ev, start, before, cand, hours, badge))
    return steps


def plan(
    state: CityState,
    budget_hours: float | None = None,
    cap: int | None = None,
    gateway: FloatArray | None = None,
) -> PlanResult:
    budget = state.assumptions.planner.budget_hours if budget_hours is None else budget_hours
    refused = ot_refusals(state)
    pool = candidates(state, gateway, cap, refused)
    mc = run(state)
    before = float(trial_impacts(state, mc.compromised).mean())
    budget_badge = (
        assumption_badge("planner.budget_hours")
        if budget_hours is None
        else Badge("ASSUMPTION", "planner.budget_hours (request value)")
    )
    return PlanResult(
        before=before,
        budget_hours=float(budget),
        ours=_greedy(state, pool, budget),
        baseline=_baseline(state, refused, budget),
        ot_refusals=refused,
        candidates_considered=len(pool),
        trials=mc.trials,
        seed=mc.seed,
        badges={
            "before": graph_badge(RISK_KEYS),
            "budget_hours": budget_badge,
            "candidates_considered": Badge(
                "GRAPH", "candidate actions after the planner.candidate_cap cut"
            ),
            "trials": graph_badge(["mc_trials"] + [k for k in MC_KEYS if k == "seed"]),
            "seed": assumption_badge("seed"),
        },
    )
