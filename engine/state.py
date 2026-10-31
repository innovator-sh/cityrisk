"""CityState: the records plus every derived array the engine works on (P2-2; research.md §4.2).

Node order is ``ids`` (sorted asset ids); edge order is the file order of ``network_edges.csv``.
Shapes never change after construction: a what-if edits records and calls ``refresh()``, which
recomputes values only (a removed edge keeps its column with f = 0; defects.md D-019).
``engine/`` imports nothing from api/, web/, llm/ or ml/.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import numpy.typing as npt
from scipy import sparse

from cityrisk.config import Assumptions, load_profile
from cityrisk.io import read_csv, read_json
from cityrisk.models import Asset, Dependency, NetworkEdge, Vulnerability
from engine.impact import loss_rates
from engine.likelihood import (
    LikelihoodTrace,
    edge_factor,
    entry_weight,
    load_model_predictions,
    local_probability,
)

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]
ROOT = Path(__file__).resolve().parents[1]
PREDICTIONS = ROOT / "models" / "cve_model_predictions.json"


@dataclass
class DepGroups:
    """Dependency redundancy groups, vectorised: a group is lost when all its providers are down."""

    group_ids: list[str]
    consumer: IntArray  # [G] consumer node index
    tolerance: FloatArray  # [G] hours
    providers: sparse.csr_matrix  # [G, V] 1 where the node provides the group
    consumers: sparse.csr_matrix  # [G, V] 1 at the group's consumer
    size: IntArray  # [G] number of providers

    def copy(self) -> DepGroups:
        return DepGroups(
            list(self.group_ids),
            self.consumer.copy(),
            self.tolerance.copy(),
            self.providers.copy(),
            self.consumers.copy(),
            self.size.copy(),
        )


@dataclass
class CityState:
    ids: list[str]
    index: dict[str, int]
    assets: list[Asset]
    vulns: dict[str, list[Vulnerability]]
    edges: list[NetworkEdge]
    deps: list[Dependency]
    assumptions: Assumptions
    seed: int
    model_p: dict[str, float]
    edge_src: IntArray = field(default_factory=lambda: np.zeros(0, dtype=np.int64))
    edge_dst: IntArray = field(default_factory=lambda: np.zeros(0, dtype=np.int64))
    p_local: FloatArray = field(default_factory=lambda: np.zeros(0))
    entry_w: FloatArray = field(default_factory=lambda: np.zeros(0))
    f: FloatArray = field(default_factory=lambda: np.zeros(0))
    loss_rate: FloatArray = field(default_factory=lambda: np.zeros(0))
    restore_h: FloatArray = field(default_factory=lambda: np.zeros(0))
    traces: list[LikelihoodTrace] = field(default_factory=list)
    groups: DepGroups | None = None
    mc_trials: int = 0  # from profiles.yaml for assumptions.profile (D-210)
    # Array-level edits that must survive refresh(): node index -> p_local, edge index -> f.
    # Use override_p_local / override_edge_factor instead of writing the arrays (D-204).
    p_override: dict[int, float] = field(default_factory=dict)
    f_override: dict[int, float] = field(default_factory=dict)

    @property
    def V(self) -> int:
        return len(self.ids)

    @property
    def E(self) -> int:
        return len(self.edges)

    # ---- construction -------------------------------------------------------------------------

    @classmethod
    def from_records(
        cls,
        assets: list[Asset],
        vulns: list[Vulnerability],
        edges: list[NetworkEdge],
        deps: list[Dependency],
        assumptions: Assumptions,
        model_p: dict[str, float] | None = None,
    ) -> CityState:
        ordered = sorted(assets, key=lambda a: a.asset_id)
        ids = [a.asset_id for a in ordered]
        index = {aid: i for i, aid in enumerate(ids)}
        by_asset: dict[str, list[Vulnerability]] = {aid: [] for aid in ids}
        for v in vulns:
            by_asset[v.asset_id].append(v)
        for e in edges:
            if e.src not in index or e.dst not in index:
                raise ValueError(f"edge {e.src}->{e.dst} references an unknown asset")
        for d in deps:
            if d.src not in index or d.dst not in index:
                raise ValueError(f"dependency {d.src}->{d.dst} references an unknown asset")
        state = cls(
            ids=ids,
            index=index,
            assets=ordered,
            vulns=by_asset,
            edges=list(edges),
            deps=list(deps),
            assumptions=assumptions,
            seed=assumptions.seed,
            model_p=dict(model_p or {}),
            mc_trials=load_profile(assumptions.profile).mc_trials,
        )
        state.edge_src = np.array([index[e.src] for e in edges], dtype=np.int64)
        state.edge_dst = np.array([index[e.dst] for e in edges], dtype=np.int64)
        state.refresh()
        return state

    @classmethod
    def from_dir(
        cls, path: Path, assumptions: Assumptions, predictions: Path | None = None
    ) -> CityState:
        """Load a city directory (``data/city/<scenario>/`` or a fixture)."""
        assets = [Asset.model_validate(r) for r in read_json(path / "assets.json")]
        vulns = [
            Vulnerability.model_validate(r)
            for r in read_csv(path / "vulnerabilities.csv", Vulnerability)
        ]
        edges = [
            NetworkEdge.model_validate(r) for r in read_csv(path / "network_edges.csv", NetworkEdge)
        ]
        deps = [
            Dependency.model_validate(r) for r in read_csv(path / "dependencies.csv", Dependency)
        ]
        model_p = load_model_predictions(predictions or PREDICTIONS)
        return cls.from_records(assets, vulns, edges, deps, assumptions, model_p)

    # ---- derived arrays ----------------------------------------------------------------------

    def refresh(self) -> None:
        """Recompute every derived value from the records (shapes stay fixed)."""
        a = self.assumptions
        self.traces = [
            local_probability(x, self.vulns[x.asset_id], a, self.model_p) for x in self.assets
        ]
        self.p_local = np.array([t.p_local for t in self.traces], dtype=np.float64)
        self.entry_w = np.array([entry_weight(x, a) for x in self.assets], dtype=np.float64)
        self.f = np.array([edge_factor(e, a) for e in self.edges], dtype=np.float64)
        self.loss_rate = loss_rates(self.assets, a)
        self.restore_h = np.array([x.restore_time_hours for x in self.assets], dtype=np.float64)
        self.groups = self._build_groups()
        for i, p in self.p_override.items():
            self.p_local[i] = p
        for e, f in self.f_override.items():
            self.f[e] = f

    def override_p_local(self, asset_id: str, value: float) -> None:
        """Pin an asset's p_local (e.g. an anomaly-updated prior); kept across refresh()."""
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"p_local override {value} outside [0, 1]")
        i = self.index[asset_id]
        self.p_override[i] = float(value)
        self.p_local[i] = float(value)

    def override_edge_factor(self, edge_index: int, value: float) -> None:
        """Pin an edge factor (e.g. cutting IT->OT conduits); kept across refresh()."""
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"edge factor override {value} outside [0, 1] (E19)")
        self.f_override[edge_index] = float(value)
        self.f[edge_index] = float(value)

    def _build_groups(self) -> DepGroups:
        members: dict[str, list[Dependency]] = {}
        for d in self.deps:
            members.setdefault(d.redundancy_group, []).append(d)
        group_ids = sorted(members)
        consumer, tolerance, rows, cols = [], [], [], []
        for g, gid in enumerate(group_ids):
            ds = members[gid]
            if len({d.dst for d in ds}) != 1 or len({d.tolerance_hours for d in ds}) != 1:
                raise ValueError(f"group {gid}: providers disagree on consumer or tolerance")
            consumer.append(self.index[ds[0].dst])
            tolerance.append(ds[0].tolerance_hours)
            for d in ds:
                rows.append(g)
                cols.append(self.index[d.src])
        n = len(group_ids)
        prov: sparse.csr_matrix = sparse.csr_matrix(  # annotated for every stub version (D-615)
            (np.ones(len(rows)), (np.array(rows, dtype=np.int64), np.array(cols, dtype=np.int64))),
            shape=(n, self.V),
        )
        cons_idx = np.array(consumer, dtype=np.int64)
        cons: sparse.csr_matrix = sparse.csr_matrix(
            (np.ones(n), (np.arange(n, dtype=np.int64), cons_idx)), shape=(n, self.V)
        )
        return DepGroups(
            group_ids=group_ids,
            consumer=cons_idx,
            tolerance=np.array(tolerance, dtype=np.float64),
            providers=prov,
            consumers=cons,
            size=np.asarray(prov.sum(axis=1)).ravel().astype(np.int64),
        )

    def with_assumptions(self, assumptions: Assumptions) -> CityState:
        """A copy re-derived under other assumptions (session overrides, P4; D-402).

        ``seed`` and ``profile`` must not change: they fix the random streams and the trial count.
        p_local/edge-factor overrides survive, as in ``copy``.
        """
        for key in ("seed", "profile"):
            if getattr(assumptions, key) != getattr(self.assumptions, key):
                raise ValueError(f"with_assumptions cannot change {key!r}")
        new = self.copy()
        new.assumptions = assumptions
        new.refresh()
        return new

    def trace(self, asset_id: str) -> LikelihoodTrace:
        """The likelihood trace ("why is p_local what it is") for one asset."""
        return self.traces[self.index[asset_id]]

    def cascade_signature(self) -> str:
        """Hash of everything the cascade and impact depend on (keys the impact cache)."""
        assert self.groups is not None
        h = hashlib.sha256()
        for arr in (self.restore_h, self.loss_rate, self.groups.tolerance, self.groups.consumer):
            h.update(np.ascontiguousarray(arr).tobytes())
        h.update(self.groups.providers.indices.tobytes())
        h.update(self.groups.providers.indptr.tobytes())
        h.update(self.groups.consumers.indices.tobytes())
        h.update(repr(self.assumptions.horizon_hours).encode())
        h.update(repr(self.assumptions.cascade_step_hours).encode())
        return h.hexdigest()

    def copy(self) -> CityState:
        """Copy for what-ifs: arrays and record lists are copied; records themselves are frozen."""
        return CityState(
            ids=list(self.ids),
            index=dict(self.index),
            assets=list(self.assets),
            vulns={k: list(v) for k, v in self.vulns.items()},
            edges=list(self.edges),
            deps=list(self.deps),
            assumptions=self.assumptions,
            seed=self.seed,
            model_p=dict(self.model_p),
            edge_src=self.edge_src.copy(),
            edge_dst=self.edge_dst.copy(),
            p_local=self.p_local.copy(),
            entry_w=self.entry_w.copy(),
            f=self.f.copy(),
            loss_rate=self.loss_rate.copy(),
            restore_h=self.restore_h.copy(),
            traces=list(self.traces),
            groups=self.groups.copy() if self.groups is not None else None,
            mc_trials=self.mc_trials,
            p_override=dict(self.p_override),
            f_override=dict(self.f_override),
        )
