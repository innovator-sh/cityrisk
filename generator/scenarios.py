"""Scenario overrides (P1-B7; config/scenarios.yaml).

Each override names a target (``assets``, ``edges`` or ``vendors``), a selector and one change
(``set`` fields or ``add_weaknesses``). Selectors:
- assets: ``role`` (a narrative role), ``asset_type`` (list), ``vendor_of_role``
  (+ optional ``types``);
- edges: ``src_role`` + ``dst_type`` (+ optional ``dst_sector``);
- vendors: ``vendor_of_role``.
Unknown keys or roles, empty selections and overrides that change nothing abort the build,
so a scenario can never silently do nothing.
"""

from __future__ import annotations

import json
from typing import Any

from generator.weaknesses import add_weaknesses

ASSET_KEYS = {"role", "asset_type", "vendor_of_role", "types"}
EDGE_KEYS = {"src_role", "dst_type", "dst_sector"}
VENDOR_KEYS = {"vendor_of_role"}
EDGE_FIELDS = {"segmentation", "mfa", "monitored"}
ASSET_FIELDS = {"exposure_class"}
VENDOR_FIELDS = {"shared_creds", "remote_access"}


class ScenarioError(ValueError):
    """An override is malformed or selects nothing."""


def _check(keys: set[str], allowed: set[str], what: str) -> None:
    unknown = keys - allowed
    if unknown:
        raise ScenarioError(f"unknown {what} keys: {sorted(unknown)}")


def _role(roles: dict[str, str], name: str, i: int) -> str:
    if name not in roles:
        raise ScenarioError(f"override {i}: unknown role {name!r}; known: {sorted(roles)}")
    return roles[name]


def _snapshot(objs: list[dict[str, Any]]) -> str:
    return json.dumps(objs, sort_keys=True)


def apply_scenario(
    overrides: list[dict[str, Any]],
    assets: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    vendors: list[dict[str, Any]],
    roles: dict[str, str],
) -> None:
    by_id = {a["asset_id"]: a for a in assets}
    for i, ov in enumerate(overrides):
        target, sel = ov.get("target"), ov.get("select", {})
        if target == "assets":
            _check(set(sel), ASSET_KEYS, "asset selector")
            chosen = list(assets)
            if "set" not in ov and "add_weaknesses" not in ov:
                raise ScenarioError(f"override {i}: needs 'set' or 'add_weaknesses'")
            if "role" in sel:
                chosen = [by_id[_role(roles, sel["role"], i)]]
            if "asset_type" in sel:
                chosen = [a for a in chosen if a["asset_type"] in sel["asset_type"]]
            if "vendor_of_role" in sel:
                vendor = by_id[_role(roles, sel["vendor_of_role"], i)]["vendor_id"]
                chosen = [a for a in chosen if a["vendor_id"] == vendor]
            if "types" in sel:
                chosen = [a for a in chosen if a["asset_type"] in sel["types"]]
            if not chosen:
                raise ScenarioError(f"override {i} selects no assets")
            before = _snapshot(chosen)
            for a in chosen:
                if "set" in ov:
                    _check(set(ov["set"]), ASSET_FIELDS, "asset field")
                    a.update(ov["set"])
                if "add_weaknesses" in ov:
                    add_weaknesses(a, ov["add_weaknesses"])
            if _snapshot(chosen) == before:
                raise ScenarioError(f"override {i} changes nothing")
        elif target == "edges":
            _check(set(sel), EDGE_KEYS, "edge selector")
            if "set" not in ov:
                raise ScenarioError(f"override {i}: needs 'set'")
            src = _role(roles, sel["src_role"], i)
            chosen_e = [
                e
                for e in edges
                if e["src"] == src
                and by_id[e["dst"]]["asset_type"] == sel["dst_type"]
                and ("dst_sector" not in sel or by_id[e["dst"]]["sector"] == sel["dst_sector"])
            ]
            if not chosen_e:
                raise ScenarioError(f"override {i} selects no edges")
            _check(set(ov["set"]), EDGE_FIELDS, "edge field")
            before = _snapshot(chosen_e)
            for e in chosen_e:
                e.update(ov["set"])
            if _snapshot(chosen_e) == before:
                raise ScenarioError(f"override {i} changes nothing")
        elif target == "vendors":
            _check(set(sel), VENDOR_KEYS, "vendor selector")
            if "set" not in ov:
                raise ScenarioError(f"override {i}: needs 'set'")
            vid = by_id[_role(roles, sel["vendor_of_role"], i)]["vendor_id"]
            chosen_v = [v for v in vendors if v["vendor_id"] == vid]
            if not chosen_v:
                raise ScenarioError(f"override {i} selects no vendors")
            _check(set(ov["set"]), VENDOR_FIELDS, "vendor field")
            before = _snapshot(chosen_v)
            for v in chosen_v:
                v.update(ov["set"])
            if _snapshot(chosen_v) == before:
                raise ScenarioError(f"override {i} changes nothing")
        else:
            raise ScenarioError(f"override {i}: unknown target {target!r}")
