"""Facts bundle for the per-asset explainer (P7-1; research.md §15; D-030, D-703..D-705).

``build_facts`` gathers, for one asset, only numbers the API already serves: P (and its P10/P50/P90
band when one is cached), G with its share of city risk and its rank, Impact({a}), the top attack
path, KEV CVEs, the single-asset cascade, and the best action with its exact delta. Each value is
formatted once into a display string, the way the dashboard formats it (D-705). ``numbers`` is
the set of number tokens the validator's own tokenizer finds in those strings and ``ids`` the
identifiers it masks there, so a sentence built from the display strings always validates and
any other number is caught. The text layer (``llm/``) prints only the display strings; the
engine imports nothing from it.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import numpy as np

from cityrisk.config import load_actions
from engine.attack_mc import AttackPath
from engine.cascade import cascade
from engine.planner import _Evaluator
from engine.provenance import Badge, assumption_badge, feed_badge
from engine.risk import RISK_KEYS, GatewayResult, RiskResult
from engine.state import CityState
from engine.whatif import ActionInstance, apply, candidate_actions

# ---- one tokenizer for the facts and the validator (research.md §15; D-031, D-705) ------------

# Identifiers are masked before numbers are read: the digits inside them are not quantities.
# Order matters: a CVE ID must be taken whole before the asset-ID pattern sees "CVE-2023".
ID_PATTERNS = (
    r"CVE-\d{4}-\d{4,}",
    r"\bICSA-\d{2}-\d{3}-\d{2}\b",
    r"\bAA\d{2}-\d{3}A\b",
    r"\b[A-Z]{2,4}-\d{3,4}\b",
    r"\bT\d{4}(?:\.\d{3})?\b",
    r"\b\d{4}-\d{2}-\d{2}\b",
    r"§\d+(?:\.\d+)*",
    r"\bP(?:10|50|90)\b",
)
ID_RE = re.compile("|".join(f"(?:{p})" for p in ID_PATTERNS))
# research.md §15's number regex, made stricter (D-709): a leading sign and a magnitude suffix
# belong to the token ("-22.9%" is not "22.9%", "4.1 B" is not "4.1 M"), and digits glued to
# letters ("iec104", "s7comm") are part of a word, not a quantity.
NUMBER_RE = re.compile(r"(?:(?<![\w.])[-\u2212+]|(?<!\w))\d[\d,]*\.?\d*(?:%|\s?[kMB]\b)?")
NUMBER_WORDS = frozenset(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty "
    "ninety hundred hundreds thousand thousands million millions billion billions dozen dozens "
    "half halves twice thrice double doubled triple tripled quarter quarters percent".split()
)
WORD_RE = re.compile(r"[^\W\d_]+")
ID_MASK = " ID "


def mask_ids(text: str) -> tuple[str, list[str]]:
    """``text`` with every identifier replaced by a digit-free mask, and the identifiers found."""
    return ID_RE.sub(ID_MASK, text), ID_RE.findall(text)


def tokens(text: str) -> set[str]:
    """The quantities in ``text`` once identifiers are masked: numbers (with their sign and
    magnitude suffix, spaces removed: "4.1 M" reads "4.1M"), number words, and any non-ASCII
    numeral. A trailing '.' or ',' is sentence punctuation ("ranked 1." reads 1)."""
    masked, _ = mask_ids(text)
    out = {re.sub(r"\s+", "", t).rstrip(".,") for t in NUMBER_RE.findall(masked)}
    out |= {w.lower() for w in WORD_RE.findall(masked) if w.lower() in NUMBER_WORDS}
    out |= {c for c in masked if not c.isascii() and unicodedata.numeric(c, None) is not None}
    return out


# ---- display formats (the dashboard's, web/src/format.ts) --------------------------------------


def _half_up(x: float, digits: int) -> str:
    """JavaScript's ``toFixed``: the exact binary value rounded half away from zero, so the
    brief matches the UI (1.45 is stored as 1.4499... and reads "1.4"; 0.25 reads "0.3")."""
    out = Decimal(x).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    return str(out.copy_abs() if out.is_zero() else out)


def fmt_phe(v: float) -> str:
    """PHE with a magnitude suffix: 17 874 513 -> "17.9 M", 104.4 -> "104" (``fmtPhe``)."""
    a = abs(v)
    if a >= 1e9:
        return f"{_half_up(v / 1e9, 1)} B"
    if a >= 1e6:
        return f"{_half_up(v / 1e6, 1)} M"
    if a >= 1e4:
        return f"{_half_up(v / 1e3, 0)} k"
    if a >= 1e3:
        return f"{_half_up(v / 1e3, 1)} k"
    if a >= 100:
        return _half_up(v, 0)
    return _half_up(v, 1)


def fmt_prob(p: float) -> str:
    """A probability as a whole percentage: 0.704 -> "70%", 0.004 -> "<1%" (``fmtProb``)."""
    if p <= 0.0:
        return "0%"
    if p < 0.01:
        return "<1%"
    x = p * 100
    whole = math.floor(x)
    return f"{whole + 1 if x - whole >= 0.5 else whole}%"  # Math.round: ties go up


def fmt_pct(v: float) -> str:
    """Percent points, one decimal, no sign: -20.42 -> "20.4%" (``fmtPct``, unsigned)."""
    return f"{_half_up(abs(v), 1)}%"


def fmt_num(v: float) -> str:
    """A count or hours: 6.0 -> "6", 2.5 -> "2.5"."""
    return f"{v:g}"


# Plain-language labels (web/src/format.ts). None holds a digit, so none adds a number.
SECTOR_LABEL = {
    "power": "power",
    "water": "water",
    "telecom": "telecom",
    "health": "health",
    "transport": "transport",
    "iccc_iot": "smart city and IoT",
    "it_support": "IT support",
    "finance": "finance",
}
ZONE_LABEL = {
    "internet": "the internet",
    "dmz": "the perimeter",
    "corp_it": "the IT network",
    "ot_l3": "the plant operations layer",
    "ot_l2": "the supervisory control layer",
    "ot_l1": "the field-device layer",
}
OT_ZONES = ("ot_l3", "ot_l2", "ot_l1")
EXPOSURE_LABEL = {
    "internet": "exposed to the internet",
    "vendor": "open to outside vendor access",
    "corp_it": "reachable only from inside",
    "ot": "reachable only from inside the control network",
}
WEAKNESS_LABEL = {
    "default_creds": "default admin password",
    "snmp_misconfig": "network management left open",
    "remote_access_unrestricted": "open remote access",
    "legacy_os": "old operating system",
    "shared_vendor_creds": "shared vendor login",
    "flat_it_ot": "flat IT and control network",
}
URGENCY_LABEL = {"24h": "within 24 hours", "7d": "within 7 days", "30d": "within 30 days"}
ACTION_PHRASE = {
    "patch_cve": "patch {cve} on {asset}",
    "enable_mfa": "require multi-factor sign-in on the link {src} → {dst}",
    "remove_default_creds": "remove the default password on {asset}",
    "remove_exposure": "remove the outside exposure of {asset}",
    "segment": "put a firewall on the link {src} → {dst}",
    "unidirectional_gateway": "replace the link {src} → {dst} with a one-way gateway",
    "disable_service": "turn off the open service on {asset}",
    "monitor": "monitor the link {src} → {dst}",
    "backup_upgrade": "extend the {dep} backup of {asset}",
}


def action_text(act: ActionInstance) -> str:
    """One action as a plain phrase, naming its target by ID."""
    asset, _, rest = act.target.partition(":")
    src, _, dst = act.target.partition("->")
    phrase = ACTION_PHRASE.get(act.id)
    if phrase is None:
        return f"{act.id.replace('_', ' ')} on {act.target}"
    return phrase.format(asset=asset, cve=rest, dep=rest, src=src, dst=dst)


# ---- the bundle ---------------------------------------------------------------------------------

Band = tuple[tuple[float, float, float], Badge]  # (P10, P50, P90) of the asset's P, its badge


@dataclass(frozen=True)
class Facts:
    asset_id: str
    data: dict[str, Any]  # raw values (JSON-safe): tests, the incident draft
    text: dict[str, Any]  # display strings: the only thing a template or an LLM sees (D-705)
    numbers: frozenset[str]  # tokens of the display strings
    ids: frozenset[str]  # identifiers in the display strings
    badges: dict[str, Badge] = field(default_factory=dict)

    def display_strings(self) -> list[str]:
        return list(_strings(self.text))


def _strings(obj: Any) -> Iterator[str]:
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list | tuple):
        for v in obj:
            yield from _strings(v)


def _act(act: ActionInstance) -> dict[str, str]:
    return {"id": act.id, "target": act.target}


class _Choice:
    """Exact deltas for an asset's actions, best by city risk removed per effort hour (D-703)."""

    def __init__(self, state: CityState) -> None:
        self.ev = _Evaluator(state)
        self.effort = {a.id: float(a.effort_hours) for a in load_actions()}
        self.deltas: dict[ActionInstance, float] = {}

    def delta(self, act: ActionInstance) -> float:
        if act not in self.deltas:
            self.deltas[act] = self.ev.evaluate(act)[0]
        return self.deltas[act]

    def best(self, acts: Sequence[ActionInstance]) -> dict[str, Any] | None:
        """The planner's rule (D-504): the largest -delta / effort among actions that lower city
        risk; the first in candidate order on a tie. None when none lowers it."""
        top: tuple[float, ActionInstance] | None = None
        for act in acts:
            d = self.delta(act)
            if d >= 0.0:
                continue
            ratio = -d / self.effort[act.id]
            if top is None or ratio > top[0]:
                top = (ratio, act)
        if top is None:
            return None
        act = top[1]
        d = self.deltas[act]
        before = self.ev.city_risk
        return {
            "action": _act(act),
            "delta": d,
            "delta_pct": 100.0 * d / before if before else 0.0,
            "effort_hours": self.effort[act.id],
        }


def _fix_text(fix: dict[str, Any] | None) -> dict[str, str] | None:
    if fix is None:
        return None
    return {
        "action": action_text(ActionInstance(**fix["action"])),
        "removes": fmt_phe(-fix["delta"]),
        "pct": fmt_pct(fix["delta_pct"]),
        "hours": fmt_num(fix["effort_hours"]),
    }


def build_facts(
    state: CityState,
    risk: RiskResult,
    gateway: GatewayResult,
    urgency: Sequence[str],
    confidence: Sequence[str],
    asset_id: str,
    paths: Sequence[AttackPath],
    band: Band | None = None,
) -> Facts:
    """The facts behind one asset's brief; raises KeyError for an unknown asset."""
    i = state.index[asset_id]
    a = state.assets[i]
    vulns = state.vulns[asset_id]
    city = float(risk.city_risk)
    g = gateway.G
    rank = int(np.flatnonzero(np.argsort(-g, kind="stable") == i)[0]) + 1
    share = 100.0 * float(g[i]) / city if city else 0.0

    kev = sorted(
        {(v.kev_date_added or "", v.cve_id, v.kev_ransomware == "Known") for v in vulns if v.in_kev}
    )
    cvss = max((v.cvss_base for v in vulns), default=None)

    path = paths[0] if paths else None
    path_data: dict[str, Any] | None = None
    if path is not None:
        attack_ids = list(dict.fromkeys(t for h in path.hops for t in h.attack_ids))
        ot_hop = next(
            (
                h.asset_id
                for h in path.hops
                if state.assets[state.index[h.asset_id]].zone in OT_ZONES
            ),
            None,
        )
        path_data = {
            "hops": [{"asset_id": h.asset_id, "attack_ids": list(h.attack_ids)} for h in path.hops],
            "attack_ids": attack_ids,
            "prob": float(path.prob),
            "ot_hop": ot_hop,
        }

    down0 = np.zeros((1, state.V), dtype=bool)
    down0[0, i] = True
    hours = cascade(state, down0)[0]
    victims = [int(j) for j in np.flatnonzero(hours > 0) if j != i]
    by_sector: dict[str, int] = {}
    for j in victims:
        s = state.assets[j].sector
        by_sector[s] = by_sector.get(s, 0) + 1
    health_ids = [state.ids[j] for j in victims if state.assets[j].sector == "health"]
    horizon = float(state.assumptions.horizon_hours)

    choice = _Choice(state)
    cands = candidate_actions(state, asset_id)
    fix = choice.best([c.action for c in cands if c.refused is None])
    refused: list[dict[str, Any]] = []
    for c in cands:
        if c.refused is None:
            continue
        _, refusals = apply(state, [c.action])
        alts = refusals[0].alternatives if refusals else ()
        refused.append(
            {
                "action": _act(c.action),
                "cve_id": c.action.target.partition(":")[2] or None,
                "reason": c.refused,
                "alternatives": [_act(x) for x in alts],
                "alternative": choice.best(alts),
            }
        )

    data: dict[str, Any] = {
        "asset": {
            "asset_id": asset_id,
            "name": a.name,
            "sector": a.sector,
            "zone": a.zone,
            "exposure_class": a.exposure_class,
            "exposed_services": list(a.exposed_services),
            "weaknesses": list(a.weaknesses),
            "vendor_id": a.vendor_id,
        },
        "city_risk": city,
        "p": {"value": float(risk.P[i]), "band": list(band[0]) if band else None},
        "g": {"value": float(g[i]), "share_pct": share, "rank": rank, "count": state.V},
        "impact": float(risk.impact_single[i]),
        "urgency": urgency[i],
        "confidence": confidence[i],
        "cvss_max": cvss,
        "kev": [{"cve_id": c, "date_added": d, "ransomware": r} for d, c, r in kev],
        "path": path_data,
        "cascade": {
            "count": len(victims),
            "by_sector": {k: by_sector[k] for k in sorted(by_sector)},
            "health": len(health_ids),
            "health_ids": health_ids,
            "victim_ids": [state.ids[j] for j in victims],
            "horizon_hours": horizon,
        },
        "fix": fix,
        "refused": refused,
    }

    text: dict[str, Any] = {
        "asset_id": asset_id,
        "name": a.name,
        "sector": SECTOR_LABEL.get(a.sector, a.sector),
        "zone": ZONE_LABEL.get(a.zone, a.zone),
        "exposure": EXPOSURE_LABEL.get(a.exposure_class, a.exposure_class),
        "services": ", ".join(a.exposed_services) or None,
        "weaknesses": [WEAKNESS_LABEL.get(w, w.replace("_", " ")) for w in a.weaknesses],
        "city_risk": fmt_phe(city),
        "p": fmt_prob(float(risk.P[i])),
        "p_band": (
            {
                "low": f"P10 {fmt_prob(band[0][0])}",
                "mid": f"P50 {fmt_prob(band[0][1])}",
                "high": f"P90 {fmt_prob(band[0][2])}",
            }
            if band
            else None
        ),
        "g": fmt_phe(float(g[i])),
        "g_share": fmt_pct(share),
        "rank": fmt_num(rank),
        "count": fmt_num(state.V),
        "impact": fmt_phe(float(risk.impact_single[i])),
        "urgency": URGENCY_LABEL.get(urgency[i], urgency[i]),
        "confidence": confidence[i],
        "cvss_max": _half_up(cvss, 1) if cvss is not None else None,
        "kev": [
            {"cve_id": c, "date_added": d, "ransomware": "used in ransomware" if r else None}
            for d, c, r in kev
        ],
        "path": (
            {
                "chain": " → ".join(h["asset_id"] for h in path_data["hops"]),
                "entry": path_data["hops"][0]["asset_id"],
                "hops": fmt_num(len(path_data["hops"])),
                "prob": fmt_prob(path_data["prob"]),
                "attack_ids": ", ".join(path_data["attack_ids"]) or None,
                "ot_hop": path_data["ot_hop"],
            }
            if path_data
            else None
        ),
        "cascade": {
            "count": fmt_num(len(victims)),
            "by_sector": ", ".join(
                f"{by_sector[k]} {SECTOR_LABEL.get(k, k)}"
                for k in sorted(by_sector, key=lambda k: (-by_sector[k], k))
            )
            or None,
            "health": fmt_num(len(health_ids)) if health_ids else None,
            "horizon": fmt_num(horizon),
        },
        "fix": _fix_text(fix),
        "refused": [
            {
                "action": action_text(ActionInstance(**r["action"])),
                "reason": r["reason"],
                "alternative": _fix_text(r["alternative"]),
            }
            for r in refused
        ],
    }

    strings = list(_strings(text))
    numbers = frozenset(t for s in strings for t in tokens(s))
    ids = frozenset(x for s in strings for x in mask_ids(s)[1])

    badges: dict[str, Badge] = {
        "city_risk": risk.badges["city_risk"],
        "p": risk.badges["P"],
        "g": gateway.badges["G"],
        "g_share": Badge("GRAPH", "100 x G / city risk; " + ", ".join(sorted(RISK_KEYS))),
        "impact": risk.badges["impact_single"],
        "urgency": assumption_badge("urgency_bands"),
        "cascade": Badge(
            "GRAPH", "single-asset cascade over horizon_hours; cascade_step_hours, tolerances"
        ),
    }
    if band is not None:
        badges["p_band"] = band[1]
    if cvss is not None:
        badges["cvss_max"] = feed_badge("nvd")
    if kev:
        badges["kev"] = feed_badge("kev")
    if path is not None:
        badges["path"] = path.badges["prob"]
    for key, chosen in [("fix", fix)] + [
        (f"refused_{n}", r["alternative"]) for n, r in enumerate(refused)
    ]:
        if chosen is not None:
            badges[f"{key}_delta"] = Badge(
                "GRAPH",
                "exact what-if delta, common random numbers; " + ", ".join(sorted(RISK_KEYS)),
            )
            badges[f"{key}_effort"] = assumption_badge(
                f"config/actions.json: {chosen['action']['id']}.effort_hours"
            )
    for n, r in enumerate(refused):
        if tokens(r["reason"]):  # "OT rule: patch window 60 d > 30 d" (D-709 review)
            badges[f"refused_{n}_reason"] = Badge(
                "ASSUMPTION",
                "planner.ot_patch_window_max_days (OT rule); the asset's patch_window_days is "
                "synthetic city data",
            )
    return Facts(asset_id, data, text, numbers, ids, badges)
