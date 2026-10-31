"""P2-10: engine behaviour on the real demo city (data/city/baseline; research.md §16.2)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from cityrisk.config import load_actions, load_assumptions
from engine.attack_mc import _attack_catalogue, run, top_paths
from engine.cascade import cascade
from engine.risk import gateway_values, urgency_bands
from engine.state import CityState
from engine.whatif import ActionInstance, apply, run_whatif

ROOT = Path(__file__).resolve().parents[1]
CITY = ROOT / "data" / "city" / "baseline"
NARRATIVE = json.loads((CITY / "narrative.json").read_text())
ROLES = NARRATIVE["roles"]
VPN, JUMP, HMI, PLC, MAIL = (
    ROLES[k]
    for k in ("vpn_gateway", "jump_host", "water_hmi", "unitronics_plc", "decoy_mail_server")
)


@pytest.fixture(scope="module")
def demo() -> CityState:
    return CityState.from_dir(CITY, load_assumptions())


def _down(st: CityState, *asset_ids: str) -> np.ndarray:
    down0 = np.zeros((1, st.V), dtype=bool)
    for a in asset_ids:
        down0[0, st.index[a]] = True
    return down0


def test_kev_vpn_outranks_cvss10_mail(demo: CityState) -> None:
    gv = gateway_values(demo, assets=[VPN, MAIL])
    g_vpn, g_mail = gv.G[demo.index[VPN]], gv.G[demo.index[MAIL]]
    assert g_vpn > 0 and g_vpn >= 10 * g_mail


def test_mfa_beats_unreachable_patch(demo: CityState) -> None:
    mfa = run_whatif(demo, [ActionInstance("enable_mfa", f"{VPN}->{JUMP}")])
    patch = run_whatif(demo, [ActionInstance("patch_cve", f"{MAIL}:CVE-2015-9280")])
    assert mfa.delta < patch.delta <= 0


def _ot_zone_loss(st: CityState, ot: np.ndarray) -> float:
    """Expected loss at OT-zone nodes (hours_lost x loss_rate over full compromised sets)."""
    comp = run(st).compromised
    unique, inverse = np.unique(comp, axis=0, return_inverse=True)
    hours = cascade(st, unique)
    per_set = (hours[:, ot] * st.loss_rate[ot]).sum(axis=1)
    return float(per_set[inverse.ravel()].mean())


def test_remove_it_ot_edges(demo: CityState) -> None:
    """research.md §16.2 as resolved in D-101 (entry_weight.ot = 0.0):
    - cutting every IT->OT network edge (f = 0) leaves no OT asset compromised in any trial;
    - separating IT and OT completely (network edges and IT->OT service dependencies) drops
      OT-sector loss to <= 1 % of baseline (it is 0);
    - the network cut alone leaves only dependency-driven OT loss (about 2.9 %; see D-101)."""
    ot = np.array([a.zone.startswith("ot_") for a in demo.assets])
    cut = demo.copy()
    for e in range(demo.E):
        if ot[demo.edge_dst[e]] and not ot[demo.edge_src[e]]:
            cut.override_edge_factor(e, 0.0)  # never delete the edge (D-019)
    assert run(demo).compromised[:, ot].any(), "baseline needs OT compromise to mean anything"
    assert not run(cut).compromised[:, ot].any()
    base_loss = _ot_zone_loss(demo, ot)
    network_cut_loss = _ot_zone_loss(cut, ot)
    separated = cut.copy()
    ot_ids = {a.asset_id for a, is_ot in zip(demo.assets, ot, strict=True) if is_ot}
    separated.deps = [d for d in demo.deps if not (d.dst in ot_ids and d.src not in ot_ids)]
    separated.refresh()
    assert _ot_zone_loss(separated, ot) <= 0.01 * base_loss
    assert 0 < network_cut_loss < 0.05 * base_loss  # residual = IT->OT service dependencies


def test_backup_tolerance(demo: CityState) -> None:
    anchors = NARRATIVE["test_anchors"]
    h = anchors["dual_fed_hospital"]
    feeders = sorted({d.src for d in demo.deps if d.redundancy_group == f"{h}:power"})
    assert len(feeders) == 2
    for f in feeders:
        assert cascade(demo, _down(demo, f))[0, demo.index[h]] == 0.0
    d_h, prov = anchors["diesel_hospital"], anchors["diesel_provider"]
    hours = cascade(demo, _down(demo, prov))[0]
    assert hours[demo.index[prov]] == 6.0  # the provider is out for 6 h
    assert hours[demo.index[d_h]] == 0.0  # 8 h of diesel rides through it
    # Negative control: with 4 h of diesel the same outage costs the hospital 2 h.
    shorter = demo.copy()
    shorter.deps = [
        d.model_copy(update={"tolerance_hours": 4.0}) if d.redundancy_group == f"{d_h}:power" else d
        for d in demo.deps
    ]
    shorter.refresh()
    assert cascade(shorter, _down(shorter, prov))[0, shorter.index[d_h]] == 2.0


SCADA = ROLES["power_scada"]
# One target per action with a real effect on the demo city (review finding: no no-ops), except
# remove_default_creds, which is checked on a variant below (the only default-creds asset, the
# PLC, is dominated by its KEV floor).
ACTION_TARGETS = {
    "patch_cve": "SCADA_FIRST_CVE",
    "enable_mfa": f"{VPN}->{JUMP}",
    "remove_default_creds": PLC,
    "remove_exposure": VPN,
    "segment": f"{VPN}->{JUMP}",
    "unidirectional_gateway": f"{VPN}->{JUMP}",
    "disable_service": HMI,
    "monitor": f"{VPN}->{JUMP}",
    "backup_upgrade": f"{NARRATIVE['path1']['dependency']['hospitals'][0]}:water",
}


def _target(st: CityState, action_id: str) -> str:
    target = ACTION_TARGETS[action_id]
    if target == "SCADA_FIRST_CVE":
        return f"{SCADA}:{st.vulns[SCADA][0].cve_id}"
    return target


def test_every_action_has_a_demo_target() -> None:
    assert set(ACTION_TARGETS) == {a.id for a in load_actions()}


@pytest.mark.parametrize("action_id", sorted(ACTION_TARGETS))
def test_control_lowers_risk(demo: CityState, action_id: str) -> None:
    st = demo
    if action_id == "remove_default_creds":
        st = demo.copy()  # variant: without its KEV CVE the PLC's default-creds floor decides
        st.vulns[PLC] = []
        st.refresh()
    result = run_whatif(st, [ActionInstance(action_id, _target(st, action_id))])
    assert result.delta < 0, f"{action_id} had no effect ({result.delta})"


def _sweep(st: CityState) -> list[ActionInstance]:
    """A deterministic spread of action x target combinations across the demo city."""
    acts = [
        ActionInstance("patch_cve", f"{a}:{v.cve_id}") for a, vs in st.vulns.items() for v in vs
    ]
    for e in st.edges[::12]:
        for aid in ("enable_mfa", "segment", "unidirectional_gateway", "monitor"):
            acts.append(ActionInstance(aid, f"{e.src}->{e.dst}"))
    for x in st.assets[::4]:
        for aid in ("remove_default_creds", "remove_exposure", "disable_service"):
            acts.append(ActionInstance(aid, x.asset_id))
    groups = sorted({d.redundancy_group for d in st.deps})
    acts += [ActionInstance("backup_upgrade", g) for g in groups[::40]]
    return acts


def test_no_control_ever_raises_risk(demo: CityState) -> None:
    """Under common random numbers every control lowers or keeps city risk, trial by trial."""
    raised = []
    for act in _sweep(demo):
        delta = run_whatif(demo, [act]).delta
        if delta > 1e-9:
            raised.append((act, delta))
    assert not raised


def test_ot_rule_refuses_patch_with_alternatives(demo: CityState) -> None:
    _, refusals = apply(demo, [ActionInstance("patch_cve", f"{PLC}:CVE-2023-6448")])
    assert len(refusals) == 1 and "not patchable" in refusals[0].reason
    alts = refusals[0].alternatives
    assert ActionInstance("segment", f"{HMI}->{PLC}") in alts  # the flat narrative edge
    # Only alternatives that change something are offered (no disable_service: the PLC has no
    # SNMP/remote-access weakness; the firewalled + MFA + monitored edges offer nothing).
    assert ActionInstance("disable_service", PLC) not in alts
    for alt in alts:
        assert run_whatif(demo, [alt]).delta < 0, alt
    assert run_whatif(demo, [ActionInstance("patch_cve", f"{PLC}:CVE-2023-6448")]).delta == 0.0


def test_top_paths_to_the_plc(demo: CityState) -> None:
    paths = top_paths(demo, PLC, k=3)
    assert paths and all(0.0 < p.prob <= 1.0 for p in paths)
    assert [p.prob for p in paths] == sorted((p.prob for p in paths), reverse=True)
    assert any(
        (JUMP, HMI)
        in zip([h.asset_id for h in p.hops], [h.asset_id for h in p.hops][1:], strict=False)
        for p in paths
    )
    catalogue = _attack_catalogue(demo)
    for p in paths:
        assert p.hops[-1].asset_id == PLC
        for hop in p.hops:
            assert hop.attack_ids and all(t in catalogue for t in hop.attack_ids)
    assert top_paths(demo, NARRATIVE["path1"]["dependency"]["hospitals"][0]) == []  # p_local 0


def test_urgency_bands_from_g_rank() -> None:
    a = load_assumptions()
    g = np.array([50.0, 40.0, 30.0, 20.0, 10.0] + [1.0] * 15 + [0.0] * 20)
    bands = urgency_bands(g, a)
    assert bands[:2] == ["24h", "24h"]  # ceil(0.05 x 40) = 2
    assert bands[2:8] == ["7d"] * 6  # ranks 2..7 (ceil(0.20 x 40) = 8)
    assert all(b == "30d" for b in bands[8:])
    assert urgency_bands(np.zeros(10), a) == ["30d"] * 10  # G <= 0 is never urgent
