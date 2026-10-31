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

from cityrisk.config import Assumptions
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
        prov = sparse.csr_matrix(
            (np.ones(len(rows)), (np.array(rows, dtype=np.int64), np.array(cols, dtype=np.int64))),
            shape=(n, self.V),
        )
        cons_idx = np.array(consumer, dtype=np.int64)
        cons = sparse.csr_matrix(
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
            groups=self.groups,
        )
