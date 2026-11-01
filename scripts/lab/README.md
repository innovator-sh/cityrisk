# scripts/lab — recorded lab attack (P9-B, defects D-902)

A scripted attacker plays a default-credential intrusion against a toy PLC. The victim's own
log becomes `data/lab/lab_attack.json`, which `engine/lab.py` replays offline through the
likelihood-ratio update (research.md 10.4). The dashboard shows it as **recorded, never live**.

Files: `plc_sim.py` (victim), `attacker.py` (the script), `record.py` (writes the recording and
`data/lab/manifest.json` with its sha256).

## Record in-process (what is committed)

From the repo root:

    .venv/bin/python -m scripts.lab.record          # Windows: .venv\Scripts\python.exe

No sockets, no timing: the attacker's ticks are fixed, so the output is byte-identical on every
run. Re-record only when `attacker.py` changes, then commit both files in `data/lab/`.

## Optional: record on two VirtualBox VMs

Same file shape, produced by a real network run.

1. Create two VMs (any Linux with Python 3.11). Give each a second adapter set to
   **Host-only Adapter**, on `192.168.56.0/24` (RFC1918). Remove or disable every NAT and bridged
   adapter, so the lab has no route to the internet.
2. Victim VM (say `192.168.56.20`), from a checkout of this repo:

       python plc_sim.py 192.168.56.20 > victim.log

   `plc_sim.py` prints one event per request to stdout; that is the victim's log.
3. Attacker VM, naming the one target:

       python attacker.py 192.168.56.20 5020

4. Stop the victim (Ctrl+C), copy `victim.log` to the repo root on the host, then:

       python -m scripts.lab.record --victim-log victim.log

   This rewrites `data/lab/lab_attack.json` and the manifest. Review the diff before committing:
   the events must still be the ones `config/lab_events.yaml` has a likelihood ratio for.

## Safety rules

- Closed host-only network only. No bridged or NAT adapter, no internet, no shared folders to
  anything that is not this repo.
- One named target. `attacker.py` takes a single host and port and never scans or enumerates.
- Synthetic RFC1918 addresses only. Nothing here may be pointed at a real system, and no
  Shodan or Censys data is used.
- `plc_sim.py` binds loopback unless you pass an address; pass only the host-only address.
- Do not run this at the venue: the venue allows no live data (D-035). Ship the recording.
- The event likelihood ratios in `config/lab_events.yaml` are hand-set ASSUMPTIONs. Never train
  a model on labels produced by this lab.
