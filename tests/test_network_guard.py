"""P0-5: tests cannot reach the network, but local sockets still work."""

from __future__ import annotations

import os
import socket

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("CITYRISK_ALLOW_NET") == "1", reason="network explicitly allowed"
)


def test_dns_lookup_blocked() -> None:
    with pytest.raises(RuntimeError, match="network disabled"):
        socket.create_connection(("example.com", 80), timeout=1)


def test_raw_connect_to_public_ip_blocked() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        with pytest.raises(RuntimeError, match="network disabled"):
            s.connect(("1.1.1.1", 80))


def test_loopback_and_socketpair_still_work() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        with socket.create_connection(server.getsockname(), timeout=1):
            conn, _ = server.accept()
            conn.close()
    a, b = socket.socketpair()  # asyncio event loops depend on this
    a.close()
    b.close()
