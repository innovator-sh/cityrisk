"""GET /api/graph?kind=dependency|network: Cytoscape JSON (P4-4)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter

from api.deps import Results, ResultsDep
from api.schemas import Edge, EdgeData, Elements, GraphOut, Node, NodeData, num
from engine.provenance import Badge as EngineBadge
from engine.provenance import graph_badge

router = APIRouter(tags=["graph"])

DECILE_BADGE = EngineBadge("GRAPH", "decile of G among assets with G > 0; 0 = no gateway value")
F_BADGE = graph_badge(["seg_base", "mfa_factor", "monitored_factor"])


def _nodes(res: Results) -> list[Node]:
    st = res.state
    return [
        Node(
            data=NodeData(
                id=a.asset_id,
                label=a.name,
                sector=a.sector,
                zone=a.zone,
                asset_type=a.asset_type,
                lat=a.lat,
                lon=a.lon,
                P=num(res.risk.P[i], res.b(res.risk.badges["P"])),
                G=num(res.gateway.G[i], res.b(res.gateway.badges["G"])),
                G_decile=num(res.deciles[i], DECILE_BADGE),
                urgency=res.urgency[i],
            )
        )
        for i, a in enumerate(st.assets)
    ]


@router.get("/graph", response_model=GraphOut)
def graph(res: ResultsDep, kind: Literal["dependency", "network"] = "dependency") -> GraphOut:
    st = res.state
    if kind == "network":
        edges = [
            Edge(
                data=EdgeData(
                    id=f"n{e_i}",
                    source=e.src,
                    target=e.dst,
                    kind="network",
                    f=num(st.f[e_i], res.b(F_BADGE)),
                    segmentation=e.segmentation,
                    mfa=e.mfa,
                    monitored=e.monitored,
                    crosses_zone=e.crosses_zone,
                    protocol=e.protocol,
                )
            )
            for e_i, e in enumerate(st.edges)
        ]
    else:
        edges = [
            Edge(
                data=EdgeData(
                    id=f"d{d_i}",
                    source=d.src,
                    target=d.dst,
                    kind="dependency",
                    dep_type=d.dep_type,
                    redundancy_group=d.redundancy_group,
                    tolerance_hours=num(
                        d.tolerance_hours,
                        EngineBadge("SYNTHETIC", "synthetic city (generator): tolerance_hours"),
                    ),
                )
            )
            for d_i, d in enumerate(st.deps)
        ]
    return GraphOut(kind=kind, elements=Elements(nodes=_nodes(res), edges=edges))
