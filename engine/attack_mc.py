"""Attack reachability by Monte Carlo site/bond percolation (P2-4; research.md §10.3, erratum E1).

Per trial: entry_ok ~ Bern(entry_w), exploit_ok ~ Bern(p_local) drawn ONCE per node (E1),
edge_ok ~ Bern(f). Compromised = exploit_ok nodes reachable from (entry_ok & exploit_ok) seeds over
edge_ok edges through exploit_ok nodes, within max_hops. P = mean over trials.

Common random numbers (D-019): three named streams (entry, exploit, edge), each a fixed-shape
uniform matrix ([T,V], [T,V], [T,E]). Re-running with the same seed and shapes reuses the same
uniforms, so a what-if or G changes only the thresholds and every trial's compromised set can only
shrink when a probability is lowered.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import OrderedDict
from dataclasses import dataclass, field
from functools import lru_cache
from typing import TYPE_CHECKING

import networkx as nx
import numpy as np
import numpy.typing as npt
from scipy import sparse

from cityrisk.config import load_attack_map
from engine.provenance import Badge, graph_badge
from engine.rng import stream

if TYPE_CHECKING:
    from engine.state import CityState

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]
BoolArray = npt.NDArray[np.bool_]
MC_KEYS = [
    "mc_trials",
    "seed",
    "max_hops",
    "entry_weight",
    "seg_base",
    "mfa_factor",
    "monitored_factor",
    "kev_floor",
    "weakness_floor",
    "edr_factor",
]


@lru_cache(maxsize=4)  # each entry is [T,V]+[T,V]+[T,E] float64 (D-205)
def _uniforms(seed: int, trials: int, n_nodes: int, n_edges: int) -> tuple[FloatArray, ...]:
    u_entry = stream(seed, "attack_mc.entry").random((trials, n_nodes))
    u_exploit = stream(seed, "attack_mc.exploit").random((trials, n_nodes))
    u_edge = stream(seed, "attack_mc.edge").random((trials, n_edges))
    for u in (u_entry, u_exploit, u_edge):
        u.setflags(write=False)
    return u_entry, u_exploit, u_edge


def percolate(
    p_local: FloatArray,
    entry_w: FloatArray,
    edge_src: IntArray,
    edge_dst: IntArray,
    f: FloatArray,
    trials: int,
    seed: int,
    max_hops: int,
    rows: IntArray | None = None,
) -> BoolArray:
    """Compromised matrix [trials, V] (or [len(rows), V]) for the given arrays (pure function).

    ``rows`` re-runs only those trials, on exactly the uniforms the full run would use.
    """
    n_nodes, n_edges = len(p_local), len(edge_src)
    u_entry, u_exploit, u_edge = _uniforms(seed, trials, n_nodes, n_edges)
    if rows is not None:
        u_entry, u_exploit, u_edge = u_entry[rows], u_exploit[rows], u_edge[rows]
    exploit_ok = u_exploit < p_local
    compromised = (u_entry < entry_w) & exploit_ok
    if n_edges == 0:
        return compromised
    edge_ok = u_edge < f
    to_dst: sparse.csr_matrix = sparse.csr_matrix(  # annotated: D-615
        (np.ones(n_edges), (np.arange(n_edges), edge_dst)), shape=(n_edges, n_nodes)
    )
    frontier = compromised.copy()
    for _ in range(max_hops):
        active = frontier[:, edge_src] & edge_ok  # [T, E]
        if not active.any():
            break
        reached = np.asarray(to_dst.T @ active.T.astype(np.float64)).T > 0  # [T, V]
        new = reached & exploit_ok & ~compromised
        if not new.any():
            break
        compromised |= new
        frontier = new
    return compromised


def tree_check_arrays(
    p_local: FloatArray, entry_w: FloatArray, edge_src: IntArray, edge_dst: IntArray, f: FloatArray
) -> FloatArray:
    """P(v) = p_local(v) x [1 - (1 - e(v)) x prod_u (1 - P(u) f(u->v))], acyclic graphs only.

    Exact when parents are independent (trees); used by tests, not by the product.
    """
    n_nodes = len(p_local)
    g: nx.DiGraph[int] = nx.DiGraph()
    g.add_nodes_from(range(n_nodes))
    g.add_edges_from(zip(edge_src.tolist(), edge_dst.tolist(), strict=True))
    if not nx.is_directed_acyclic_graph(g):
        raise ValueError("tree_check needs an acyclic graph")
    p = np.zeros(n_nodes)
    incoming: dict[int, list[int]] = {}
    for e, d in enumerate(edge_dst.tolist()):
        incoming.setdefault(int(d), []).append(e)
    for v in nx.topological_sort(g):
        miss = 1.0 - entry_w[v]
        for e in incoming.get(v, []):
            miss *= 1.0 - p[edge_src[e]] * f[e]
        p[v] = p_local[v] * (1.0 - miss)
    return p


@dataclass
class MCResult:
    compromised: BoolArray  # [T, V]
    P: FloatArray  # [V]
    trials: int
    seed: int
    badges: dict[str, Badge] = field(default_factory=dict)


def trials_badge(state: CityState, trials: int) -> Badge:
    if trials == state.mc_trials:
        return Badge("ASSUMPTION", f"profiles.{state.assumptions.profile}.mc_trials")
    return Badge("ASSUMPTION", f"mc_trials override ({trials})")


_RUN_CACHE: OrderedDict[str, BoolArray] = OrderedDict()
_RUN_CACHE_SIZE = 8


def _run_key(state: CityState, trials: int, seed: int) -> str:
    h = hashlib.sha256()
    for arr in (state.p_local, state.entry_w, state.f, state.edge_src, state.edge_dst):
        h.update(np.ascontiguousarray(arr).tobytes())
    h.update(f"{trials}:{seed}:{state.assumptions.max_hops}".encode())
    return h.hexdigest()


def run(state: CityState, trials: int | None = None, seed: int | None = None) -> MCResult:
    """Monte Carlo for ``state``; memoised on the exact inputs, so the baseline of repeated
    what-ifs is computed once (D-212). The returned arrays are read-only."""
    trials = trials or state.mc_trials or state.assumptions.mc_trials
    seed = state.seed if seed is None else seed
    key = _run_key(state, trials, seed)
    comp = _RUN_CACHE.get(key)
    if comp is None:
        comp = percolate(
            state.p_local,
            state.entry_w,
            state.edge_src,
            state.edge_dst,
            state.f,
            trials,
            seed,
            state.assumptions.max_hops,
        )
        comp.setflags(write=False)
        _RUN_CACHE[key] = comp
        while len(_RUN_CACHE) > _RUN_CACHE_SIZE:
            _RUN_CACHE.popitem(last=False)
    _RUN_CACHE.move_to_end(key)
    badges = {
        "P": graph_badge(MC_KEYS),
        "trials": trials_badge(state, trials),
        "seed": Badge("ASSUMPTION", "seed"),
    }
    p = comp.mean(axis=0)
    p.setflags(write=False)
    return MCResult(comp, p, trials, seed, badges)


def tree_check(state: CityState) -> FloatArray:
    return tree_check_arrays(state.p_local, state.entry_w, state.edge_src, state.edge_dst, state.f)


# ---- top attack paths --------------------------------------------------------------------------


@dataclass
class Hop:
    asset_id: str
    p_local: float
    f_in: float  # factor of the edge into this hop (1.0 for the entry hop)
    attack_ids: list[str]
    badges: dict[str, Badge] = field(default_factory=dict)


@dataclass
class AttackPath:
    hops: list[Hop]
    prob: float  # e(entry) x p_local(entry) x prod(f x p_local) along the path
    badges: dict[str, Badge] = field(default_factory=dict)


def _attack_catalogue(state: CityState) -> dict[str, dict[str, str]]:
    from engine.provenance import ROOT

    path = ROOT / "data" / "feeds" / "attack_ics.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return {t["technique_id"]: t for t in data["techniques"]}


def hop_techniques(state: CityState, node: int, entry: bool) -> list[str]:
    """ATT&CK IDs for a hop from config/attack_map.yaml; every ID must exist in the cache."""
    amap = load_attack_map()
    catalogue = _attack_catalogue(state)
    asset = state.assets[node]
    ids: list[str] = []
    if entry:
        ids += amap.entry_exposure.get(asset.exposure_class, [])
    else:
        ids += amap.lateral
    if state.vulns[asset.asset_id]:
        ids += amap.vulnerability
    for w in asset.weaknesses:
        ids += amap.weakness.get(w, [])
    ids += amap.asset_type.get(asset.asset_type, [])
    unique = sorted(set(ids))
    missing = [t for t in unique if t not in catalogue]
    if missing:
        raise KeyError(f"ATT&CK IDs not in data/feeds/attack_ics.json: {missing}")
    return unique


def top_paths(state: CityState, target: str, k: int = 3) -> list[AttackPath]:
    """Up to k most likely entry->target paths, weight -log(f x p_local(dst)) (§10.3)."""
    t = state.index[target]
    if state.p_local[t] <= 0.0:
        return []
    g: nx.DiGraph[int] = nx.DiGraph()
    source = -1
    for v in range(state.V):
        start = state.entry_w[v] * state.p_local[v]
        if start > 0.0:
            g.add_edge(source, v, weight=-math.log(start), f=1.0)
    for e in range(state.E):
        s, d = int(state.edge_src[e]), int(state.edge_dst[e])
        w = state.f[e] * state.p_local[d]
        if w > 0.0 and state.p_local[s] > 0.0:
            g.add_edge(s, d, weight=-math.log(w), f=float(state.f[e]))
    if source not in g or t not in g or not nx.has_path(g, source, t):
        return []
    paths: list[AttackPath] = []
    for nodes in nx.shortest_simple_paths(g, source, t, weight="weight"):
        hops_nodes = nodes[1:]
        weight = sum(g[a][b]["weight"] for a, b in zip(nodes, nodes[1:], strict=False))
        hops = [
            Hop(
                state.ids[n],
                float(state.p_local[n]),
                float(g[nodes[i]][n]["f"]),
                hop_techniques(state, n, entry=(i == 0)),
                {
                    "p_local": graph_badge(["kev_floor", "weakness_floor", "edr_factor"]),
                    "f_in": graph_badge(["seg_base", "mfa_factor", "monitored_factor"]),
                },
            )
            for i, n in enumerate(hops_nodes)
        ]
        paths.append(AttackPath(hops, math.exp(-weight), {"prob": graph_badge(MC_KEYS)}))
        if len(paths) == k:
            break
    return paths
