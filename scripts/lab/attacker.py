"""Scripted attacker for the lab recording (P9-B1; defects D-902).

The same script runs in-process (``record.py``, deterministic) or over TCP from an attacker VM
against the victim VM's host-only address. It does what a default-credential intrusion on a PLC
does: connect, guess passwords, log in with the vendor default, read, then write a register.
It targets one host that you name. It never scans.
"""

from __future__ import annotations

import socket
import sys
from collections.abc import Callable

Send = Callable[[str], str]

# (tick, request): ticks are the lab clock (config tick_seconds apiece), fixed so a recording is
# reproducible. Real network latency never enters the file.
SCRIPT: list[tuple[int, str]] = [
    (0, "CONNECT"),
    (1, "LOGIN root root"),
    (2, "LOGIN admin 1234"),
    (3, "LOGIN admin password"),
    (4, "LOGIN operator operator"),
    (7, "LOGIN admin admin"),
    (9, "READ 40001"),
    (10, "READ 40002"),
    (13, "WRITE 40001 9999"),
    (14, "WRITE 40002 0"),
]


def run(send: Send) -> list[str]:
    """Play SCRIPT through ``send(line) -> reply``; return the replies."""
    return [send(f"{tick} {cmd}") for tick, cmd in SCRIPT]


def tcp_sender(host: str, port: int) -> tuple[Send, Callable[[], None]]:
    sock = socket.create_connection((host, port), timeout=5)
    stream = sock.makefile("rw", encoding="utf-8", newline="\n")

    def send(line: str) -> str:
        stream.write(line + "\n")
        stream.flush()
        return stream.readline().strip()

    return send, sock.close


if __name__ == "__main__":
    host = sys.argv[1]
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 5020
    send_, close = tcp_sender(host, port)
    try:
        print(run(send_))
    finally:
        close()
