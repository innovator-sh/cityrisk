"""Replay telemetry sources over pre-scored parquet (P5-1; research.md §8, §10.4; D-025, D-033).

The ML collaborator's drop scores the held-out dataset segments ahead of time, so playback is a
file read: no model inference and no scikit-learn at runtime (D-025). Each source yields
``TelemetryRecord`` rows for one synthetic asset (``narrative.json`` ``replay_targets``):

- ``HAIReplay``: HAI 21.03 process P3 windows (``ts, score, label, label_any``), water pump.
- ``MSUReplay``: MSU/ORNL grid rows (``row, p_attack_raw, score, marker, label``), substation.
- ``SyntheticReplay``: a labelled sine-plus-noise stream, badged SYNTHETIC; always available,
  so the timeline works with no drop (``models/UNAVAILABLE``) or without the replay files.

Badges: a source carries the model's MODEL badge only when ``metrics.json`` says its gate passed
(``engine.provenance.model_badge``). Rows marked ``provenance == "SYNTHETIC"`` (the contract
stub) and the synthetic source are badged SYNTHETIC.

Files: the scored HAI series are committed (CC BY-SA 4.0, ``data/city/replay/README.md``, D-528);
the MSU series stay local (licence unknown, D-033) and ``make replay-data`` unpacks them from the
drop archive. With no file for a source, or no drop, the API plays ``SyntheticReplay`` instead
(P5-1; D-524).
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd

from engine.provenance import Badge, model_badge
from engine.rng import stream

Source = Literal["hai", "msu", "synthetic"]
MODELS: dict[str, str] = {"hai": "hai_if", "msu": "msu_rf"}
PREFIX: dict[str, str] = {"hai": "hai_", "msu": "msu_"}
HAI_INTERVAL_S = 10.0  # the drop's HAI windows advance 10 s apart (P3-1: 60 s windows, 10 s stride)
MSU_INTERVAL_S = 1.0  # MSU rows carry no timestamp; one row per nominal second of playback
SYNTHETIC_ROWS = 600


@dataclass(frozen=True)
class TelemetryRecord:
    ts: str
    asset_id: str
    score: float
    label: int  # 1 = the dataset marks this row as an attack
    source: Source
    model: str | None  # LR table entry for the score; None = neutral evidence


def available(replay_dir: Path, source: Source) -> list[str]:
    """Replay file names for a source, without prefix or suffix (e.g. ``test4``, ``data10``)."""
    if source == "synthetic":
        return ["sine"]
    prefix = PREFIX[source]
    return sorted(p.stem[len(prefix) :] for p in replay_dir.glob(f"{prefix}*.parquet"))


def _path(replay_dir: Path, source: Source, file: str) -> Path:
    stem = file if file.startswith(PREFIX[source]) else PREFIX[source] + file
    return replay_dir / f"{stem}.parquet"


class ParquetReplay:
    source: Source
    interval_s: float

    def __init__(self, path: Path, asset_id: str) -> None:
        self.path = path
        self.asset_id = asset_id
        self.frame = pd.read_parquet(path)
        missing = set(self.required) - set(self.frame.columns)
        if missing:
            raise ValueError(f"{path.name}: missing columns {sorted(missing)} (P3 contract)")
        scores = self.frame["score"].to_numpy(dtype=float)
        if not np.isfinite(scores).all():  # NaN/inf would read as top-bin evidence (D-523)
            bad = int((~np.isfinite(scores)).sum())
            raise ValueError(f"{path.name}: {bad} non-finite scores (P3 contract: finite)")
        self.synthetic = "provenance" in self.frame.columns and bool(
            (self.frame["provenance"] == "SYNTHETIC").all()
        )

    required: tuple[str, ...] = ()

    @property
    def model(self) -> str:
        return MODELS[self.source]

    def badge(self) -> Badge:
        if self.synthetic:
            return Badge("SYNTHETIC", f"{self.path.name}: contract stub, not dataset rows")
        gate = model_badge(self.model)
        if gate is None:  # gate failed or no metrics: the score is not evidence we may show
            return Badge("SYNTHETIC", f"{self.model}: no passed gate in models/metrics.json")
        return gate

    def __len__(self) -> int:
        return len(self.frame)


class HAIReplay(ParquetReplay):
    source: Source = "hai"
    interval_s = HAI_INTERVAL_S
    required = ("ts", "score", "label")

    def records(self) -> Iterator[TelemetryRecord]:
        model = self.model
        for ts, score, label in zip(
            self.frame["ts"], self.frame["score"], self.frame["label"], strict=True
        ):
            yield TelemetryRecord(
                pd.Timestamp(ts).isoformat(), self.asset_id, float(score), int(label), "hai", model
            )


class MSUReplay(ParquetReplay):
    source: Source = "msu"
    interval_s = MSU_INTERVAL_S
    required = ("row", "score", "label")

    def records(self) -> Iterator[TelemetryRecord]:
        model = self.model
        for row, score, label in zip(
            self.frame["row"], self.frame["score"], self.frame["label"], strict=True
        ):
            yield TelemetryRecord(
                f"{self.path.stem} row {int(row)}",
                self.asset_id,
                float(score),
                int(label),
                "msu",
                model,
            )


class SyntheticReplay:
    """A labelled stream for when no real replay exists: calm, one attack burst, calm again.

    Scores span the given model's LR bins (lowest to highest edge), so the LR update visibly
    moves; everything it produces is badged SYNTHETIC.
    """

    source: Source = "synthetic"
    interval_s = HAI_INTERVAL_S
    synthetic = True

    def __init__(self, asset_id: str, edges: list[float], model: str | None, seed: int) -> None:
        self.asset_id = asset_id
        self.model = model
        lo, hi = (min(edges), max(edges)) if edges else (0.0, 1.0)
        rng = stream(seed, "replay.synthetic")
        t = np.arange(SYNTHETIC_ROWS)
        attack = (t >= SYNTHETIC_ROWS // 3) & (t < SYNTHETIC_ROWS // 2)
        calm = lo + (hi - lo) * (0.35 + 0.1 * np.sin(2 * math.pi * t / 60))
        burst = hi + (hi - lo) * 0.2
        self.scores = np.where(attack, burst, calm) + rng.normal(0.0, (hi - lo) * 0.03, len(t))
        self.labels = attack.astype(int)

    def badge(self) -> Badge:
        return Badge("SYNTHETIC", "synthetic replay: sine plus noise with one labelled burst")

    def __len__(self) -> int:
        return SYNTHETIC_ROWS

    def records(self) -> Iterator[TelemetryRecord]:
        for k, (score, label) in enumerate(zip(self.scores, self.labels, strict=True)):
            yield TelemetryRecord(
                f"synthetic t+{int(k * self.interval_s)}s",
                self.asset_id,
                float(score),
                int(label),
                "synthetic",
                self.model,
            )


Replay = HAIReplay | MSUReplay | SyntheticReplay


def open_replay(
    replay_dir: Path,
    source: Source,
    file: str,
    targets: dict[str, str],
    lr_table: dict[str, dict[str, object]] | None,
    seed: int,
    target_source: str = "hai",
) -> Replay:
    """The replay for ``source``/``file``; raises FileNotFoundError for an unknown file.

    ``target_source`` picks the asset a synthetic stream is mapped to (the one the caller asked
    for, when the synthetic stream stands in for it, D-524)."""
    if source == "synthetic":
        model = "hai_if" if lr_table and "hai_if" in lr_table else None
        edges = list(lr_table["hai_if"]["edges"]) if model and lr_table else []  # type: ignore[call-overload]
        return SyntheticReplay(targets.get(target_source, ""), edges, model, seed)
    path = _path(replay_dir, source, file)
    if not path.exists():
        raise FileNotFoundError(  # names the folder, never the server path (D-523)
            f"no {source} replay {file!r} in {replay_dir.name}/; available: "
            f"{available(replay_dir, source) or 'none (run make replay-data)'}"
        )
    cls = HAIReplay if source == "hai" else MSUReplay
    return cls(path, targets[source])
