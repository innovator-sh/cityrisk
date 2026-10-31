"""Shared test setup.

Network guard (research.md §0.2, P0-5): every test runs with outbound network disabled unless
``CITYRISK_ALLOW_NET=1``. Instead of replacing ``socket.socket`` (which would also break
``socket.socketpair`` and therefore asyncio event loops used by FastAPI's TestClient), the guard
blocks non-loopback ``connect``/``connect_ex`` and DNS lookups (defects.md D-038).
"""

from __future__ import annotations

import ipaddress
import os
import socket
from typing import Any

import pytest

_LOOPBACK_NAMES = {"localhost", "localhost.localdomain"}


class NetworkDisabledError(RuntimeError):
    """Raised when a test tries to reach the network."""


def _is_loopback(host: Any) -> bool:
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode(errors="ignore")
    host = str(host).strip("[]")
    if host in _LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False


def _allowed(sock: socket.socket, address: Any) -> bool:
    if sock.family not in (socket.AF_INET, socket.AF_INET6):
        return True  # AF_UNIX and friends are local by definition
    return _is_loopback(address[0])


@pytest.fixture(autouse=True)
def _network_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    if os.environ.get("CITYRISK_ALLOW_NET") == "1":
        return
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo

    def connect(self: socket.socket, address: Any) -> None:
        if not _allowed(self, address):
            raise NetworkDisabledError(f"network disabled in tests: connect to {address!r}")
        real_connect(self, address)

    def connect_ex(self: socket.socket, address: Any) -> int:
        if not _allowed(self, address):
            raise NetworkDisabledError(f"network disabled in tests: connect to {address!r}")
        return real_connect_ex(self, address)

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if not _is_loopback(host):
            raise NetworkDisabledError(f"network disabled in tests: DNS lookup of {host!r}")
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
