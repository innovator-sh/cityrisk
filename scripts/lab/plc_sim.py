"""Victim for the lab recording: a toy PLC with a default password (P9-B1; defects D-902).

``FakePLC`` is pure logic, so the recording is deterministic and testable under the network
guard. ``serve()`` wraps the same logic in a TCP listener for the VirtualBox run, where the
victim VM binds its host-only address (RFC1918, for example 192.168.56.20). Nothing here scans,
reaches the internet or listens by default; run it only inside a closed lab network.

Wire format, one request per line: ``<tick> <CMD> [args]`` with CMD one of
``CONNECT``, ``LOGIN <user> <password>``, ``READ <reg>``, ``WRITE <reg> <value>``.
Every request produces one victim-side log event (what a real PLC or its gateway would log).
"""

from __future__ import annotations

import socketserver
import sys

DEFAULT_USER = "admin"
DEFAULT_PASSWORD = "admin"  # the weakness: a vendor default that was never changed
LOOPBACK = "127.0.0.1"


class FakePLC:
    """One session of a toy PLC. ``handle`` returns (reply, event dict)."""

    def __init__(self) -> None:
        self.authed = False
        self.registers: dict[str, int] = {"40001": 0, "40002": 1}

    def handle(self, line: str) -> tuple[str, dict[str, object]]:
        tick_s, _, rest = line.strip().partition(" ")
        words = rest.split()
        if not tick_s.isdigit() or not words:
            return "ERR", {"tick": 0, "event": "rejected"}
        tick = int(tick_s)
        cmd, *args = words
        if cmd == "CONNECT":
            return "OK", {"tick": tick, "event": "connect"}
        if cmd == "LOGIN" and len(args) == 2:
            if (args[0], args[1]) == (DEFAULT_USER, DEFAULT_PASSWORD):
                self.authed = True
                return "OK", {"tick": tick, "event": "default_cred_ok"}
            return "DENIED", {"tick": tick, "event": "login_failed"}
        if cmd in ("READ", "WRITE") and not self.authed:
            return "DENIED", {"tick": tick, "event": "rejected"}
        if cmd == "READ" and len(args) == 1:
            return str(self.registers.get(args[0], 0)), {"tick": tick, "event": "register_read"}
        if cmd == "WRITE" and len(args) == 2:
            if not args[1].lstrip("-").isdigit():
                return "ERR", {"tick": tick, "event": "rejected"}
            self.registers[args[0]] = int(args[1])
            return "OK", {"tick": tick, "event": "register_write"}
        return "ERR", {"tick": tick, "event": "rejected"}


def serve(host: str = LOOPBACK, port: int = 5020) -> None:
    """Listen for the attacker. Bind a lab-only address; the default is loopback."""

    class Handler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            plc = FakePLC()
            for raw in iter(lambda: self.rfile.readline(4096), b""):  # capped line length
                reply, event = plc.handle(raw.decode())
                print(event, flush=True)  # the victim's log, one dict per line
                self.wfile.write((reply + "\n").encode())

    with socketserver.TCPServer((host, port), Handler) as srv:
        srv.serve_forever()


if __name__ == "__main__":
    serve(*(sys.argv[1:2] or [LOOPBACK]))
