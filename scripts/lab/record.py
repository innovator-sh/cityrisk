"""Record the lab attack to ``data/lab/lab_attack.json`` (P9-B1; defects D-902).

    python -m scripts.lab.record                              # in-process, deterministic: committed
    python -m scripts.lab.record --victim-log victim.log      # from a real VM run's victim log

Same inputs give byte-identical output. The manifest holds the recording's sha256, the way the
feed cache does, and the engine refuses a recording that does not match it.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path

from scripts.lab import attacker
from scripts.lab.plc_sim import FakePLC

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "lab" / "lab_attack.json"
MANIFEST = ROOT / "data" / "lab" / "manifest.json"
SOURCE_IN_PROCESS = "scripts/lab: scripted attacker vs FakePLC, in-process, lab clock"
SOURCE_VM = "scripts/lab: scripted attacker vs FakePLC on a closed host-only VM network"


def record_in_process() -> list[dict[str, object]]:
    plc = FakePLC()
    events: list[dict[str, object]] = []

    def send(line: str) -> str:
        reply, event = plc.handle(line)
        events.append(event)
        return reply

    attacker.run(send)
    return events


def read_victim_log(path: Path) -> list[dict[str, object]]:
    """The victim's own log (``plc_sim.serve`` prints one event dict per line)."""
    events: list[dict[str, object]] = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            e = ast.literal_eval(line)
        except (ValueError, SyntaxError, MemoryError, RecursionError):
            raise ValueError(f"{path}:{n}: not an event line") from None
        if not (
            isinstance(e, dict)
            and set(e) == {"tick", "event"}
            and isinstance(e["tick"], int)
            and isinstance(e["event"], str)
        ):
            raise ValueError(f"{path}:{n}: expected {{'tick': int, 'event': str}}")
        events.append(e)
    return events


def write(events: list[dict[str, object]], source: str, out: Path = OUT) -> str:
    doc = {"source": source, "events": events}
    text = json.dumps(doc, indent=1, sort_keys=True) + "\n"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    manifest = {"file": out.name, "sha256": sha, "events": len(events), "source": source}
    MANIFEST.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    return sha


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--victim-log", type=Path, default=None)
    args = ap.parse_args()
    if args.victim_log:
        print(write(read_victim_log(args.victim_log), SOURCE_VM))
    else:
        print(write(record_in_process(), SOURCE_IN_PROCESS))
