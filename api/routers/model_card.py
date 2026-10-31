"""GET /api/model-card: models/MODEL_CARD.md and models/metrics.json (P4-4; P3 contract)."""

from __future__ import annotations

import json

from fastapi import APIRouter

from api.schemas import Badge, ModelCardOut, ModelMetric, NamedNumber, num
from engine.provenance import METRICS

router = APIRouter(tags=["model-card"])

CARD = METRICS.parent / "MODEL_CARD.md"
CORE = ("metric", "value", "split", "gate_passed")


def _is_number(v: object) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


@router.get("/model-card", response_model=ModelCardOut)
def model_card() -> ModelCardOut:
    markdown = CARD.read_text(encoding="utf-8") if CARD.exists() else ""
    if not METRICS.exists():
        return ModelCardOut(status="stub", markdown=markdown, metrics=[])
    data = json.loads(METRICS.read_text(encoding="utf-8"))
    metrics = []
    for name, e in sorted(data.items()):
        if not isinstance(e, dict) or not all(k in e for k in CORE) or not _is_number(e["value"]):
            continue  # malformed entries are skipped; make ml-verify rejects them upstream
        detail = f"{name}: {e['metric']} {e['value']} on {e['split']}"
        if not e["gate_passed"]:
            detail += "; gate not passed, so the engine does not use this model"
        b = Badge(kind="MODEL", detail=detail)
        metrics.append(
            ModelMetric(
                model=name,
                metric=str(e["metric"]),
                value=num(e["value"], b),
                split=str(e["split"]),
                gate_passed=bool(e["gate_passed"]),
                context=[
                    NamedNumber(
                        name=k,
                        value=num(
                            v,
                            Badge(kind="MODEL", detail=f"{name} metrics.json: {k} on {e['split']}"),
                        ),
                    )
                    for k, v in e.items()
                    if k not in CORE and _is_number(v)
                ],
            )
        )
    return ModelCardOut(status="loaded", markdown=markdown, metrics=metrics)
