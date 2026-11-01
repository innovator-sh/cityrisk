"""Lab attack replay (P9-B; defects D-902): recording, manifest and the LR timeline.

The recording is a scripted attacker against a toy PLC (scripts/lab). The timeline applies the
research.md 10.4 update to one asset, odds' = odds(p_local) x LR over the rolling max of
``lr_window_ticks``, with hand-set (ASSUMPTION) event LRs from config/lab_events.yaml.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from cityrisk.config import LabConfig, load_assumptions, load_lab
from engine.lab import LabRecordingError, lab_timeline, load_recording
from engine.state import CityState
from scripts.lab import attacker, record
from scripts.lab.plc_sim import FakePLC

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "mini_city"
PLC = "PLC-001"


@pytest.fixture(scope="module")
def mini() -> CityState:
    return CityState.from_dir(FIXTURE, load_assumptions(FIXTURE / "assumptions.yaml"))


@pytest.fixture(scope="module")
def cfg() -> LabConfig:
    base = load_lab()
    return LabConfig(asset_id=PLC, tick_seconds=base.tick_seconds, events=base.events)


def test_recording_is_reproducible_and_matches_the_committed_file() -> None:
    first = record.record_in_process()
    assert first == record.record_in_process()
    committed = json.loads(record.OUT.read_text("utf-8"))
    assert committed["events"] == first


def test_attacker_gets_in_only_with_the_default_password() -> None:
    plc = FakePLC()
    replies = attacker.run(lambda line: plc.handle(line)[0])
    assert replies[1:5] == ["DENIED"] * 4 and replies[5] == "OK"  # 4 guesses, then the default
    assert plc.registers["40001"] == 9999  # the register write landed after the login


def test_every_recorded_event_has_a_configured_lr() -> None:
    events = {e["event"] for e in record.record_in_process()}
    assert events <= set(load_lab().events)


def test_tampered_recording_is_refused(tmp_path: Path) -> None:
    for name in ("lab_attack.json", "manifest.json"):
        shutil.copy(record.OUT.parent / name, tmp_path / name)
    load_recording(tmp_path)  # untouched copy loads
    (tmp_path / "lab_attack.json").write_text('{"source": "x", "events": []}\n', "utf-8")
    with pytest.raises(LabRecordingError, match="sha256"):
        load_recording(tmp_path)


def test_timeline_raises_p_with_evidence_then_decays(mini: CityState, cfg: LabConfig) -> None:
    rec = load_recording()
    t = lab_timeline(mini, rec, cfg)
    window = mini.assumptions.lr_window_ticks
    last = max(e.tick for e in rec.events)
    assert [p.tick for p in t.points] == list(range(last + window + 1))
    prior = float(mini.p_local[mini.index[PLC]])
    assert t.points[0].p == pytest.approx(prior)  # a bare connect (LR 1.0) is not evidence
    peak = max(t.points, key=lambda p: p.p)
    assert peak.p > prior and peak.city_risk > t.points[0].city_risk
    assert t.points[-1].p == pytest.approx(prior)  # the rolling max forgets after the window
    assert all(0.0 <= p.p <= 1.0 for p in t.points)
    lo, hi = mini.assumptions.lr_clip
    assert all(lo <= p.lr <= hi for p in t.points)


def test_timeline_is_deterministic_and_leaves_the_input_alone(
    mini: CityState, cfg: LabConfig
) -> None:
    before = mini.p_local.copy()
    rec = load_recording()
    a, b = lab_timeline(mini, rec, cfg), lab_timeline(mini, rec, cfg)
    assert [(p.p, p.city_risk) for p in a.points] == [(p.p, p.city_risk) for p in b.points]
    assert (mini.p_local == before).all() and not mini.p_override


def test_lr_outside_the_clip_is_rejected(mini: CityState) -> None:
    bad = LabConfig(asset_id=PLC, tick_seconds=10, events={**load_lab().events, "connect": 99.0})
    with pytest.raises(ValueError, match="lr_clip"):
        lab_timeline(mini, load_recording(), bad)


def test_unknown_asset_is_rejected(mini: CityState) -> None:
    bad = LabConfig(asset_id="NOPE-999", tick_seconds=10, events=load_lab().events)
    with pytest.raises(KeyError):
        lab_timeline(mini, load_recording(), bad)


def test_victim_log_is_validated(tmp_path: Path) -> None:
    good = tmp_path / "good.log"
    good.write_text(
        "{'tick': 1, 'event': 'connect'}\n\n{'tick': 2, 'event': 'login_failed'}\n", "utf-8"
    )
    assert [e["tick"] for e in record.read_victim_log(good)] == [1, 2]
    for bad in (
        "{'event': 'connect'}",
        "{'tick': '1', 'event': 'x'}",
        "garbage",
        "{'tick': 1, 'event': 'x', 'extra': 1}",
    ):
        f = tmp_path / "bad.log"
        f.write_text(bad + "\n", "utf-8")
        with pytest.raises(ValueError, match="bad.log:1"):
            record.read_victim_log(f)


def test_plc_survives_malformed_requests() -> None:
    plc = FakePLC()
    for junk in ("", "x", "5", "5 ", "five CONNECT", "3 WRITE 40001 abc", "3 NOPE"):
        reply, event = plc.handle(junk)
        assert reply in {"ERR", "DENIED"} and event["event"] == "rejected"
