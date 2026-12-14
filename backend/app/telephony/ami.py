"""Minimal Asterisk Manager Interface (AMI) client.

Used only for operations ARI cannot perform — currently blind transfer via
the ``Redirect`` action. AMI listens on the internal docker network only
(5038 is never published); credentials come from env, never from tenants.
"""
from __future__ import annotations

import logging
import os
import socket
from typing import Any

logger = logging.getLogger(__name__)


class AmiError(RuntimeError):
    pass


def _conn() -> socket.socket:
    """Connect + login. Returns (socket, leftover_buffer)."""
    host = os.getenv("ASTERISK_AMI_HOST", "asterisk")
    port = int(os.getenv("ASTERISK_AMI_PORT", "5038"))
    user = os.getenv("ASTERISK_AMI_USERNAME", "insightpilots")
    secret = os.getenv("ASTERISK_AMI_PASSWORD", "")
    if not secret:
        raise AmiError("ASTERISK_AMI_PASSWORD not configured")
    sock = socket.create_connection((host, port), timeout=8)
    # AMI greeting is a single unterminated-status line, not a packet.
    greeting = b""
    while not greeting.endswith(b"\n"):
        chunk = sock.recv(1)
        if not chunk:
            raise AmiError("AMI closed before greeting")
        greeting += chunk
    sock.sendall(_pack({"Action": "Login", "Username": user, "Secret": secret}))
    resp, _ = _read_packet(sock, b"")
    if resp.get("Response") != "Success":
        sock.close()
        raise AmiError(f"AMI login failed: {resp.get('Message', resp)}")
    return sock


def _pack(fields: dict[str, str]) -> bytes:
    out = "".join(f"{k}: {v}\r\n" for k, v in fields.items())
    return (out + "\r\n").encode()


def _read_packet(sock: socket.socket, buf: bytes) -> tuple[dict[str, str], bytes]:
    """Read one AMI packet; returns (fields, remaining_buffer)."""
    while True:
        idx = buf.find(b"\r\n\r\n")
        sep = 4
        if idx < 0:
            idx = buf.find(b"\n\n")
            sep = 2
        if idx >= 0:
            break
        chunk = sock.recv(4096)
        if not chunk:
            raise AmiError("AMI connection closed")
        buf += chunk
    raw = buf[:idx].decode("utf-8", "replace")
    packet: dict[str, str] = {}
    for line in raw.splitlines():
        if ": " in line:
            k, v = line.split(": ", 1)
            packet[k.strip()] = v.strip()
    return packet, buf[idx + sep:]


def command(fields: dict[str, str]) -> dict[str, str]:
    """Send one AMI action; return its response packet."""
    sock = _conn()
    buf = b""
    try:
        sock.sendall(_pack(fields))
        for _ in range(8):
            packet, buf = _read_packet(sock, buf)
            if packet.get("Response") == "Error":
                raise AmiError(f"AMI error: {packet.get('Message', '?')}")
            if packet.get("Response") in ("Success", "Follows", "Goodbye"):
                return packet
        raise AmiError("AMI: no response")
    finally:
        try:
            sock.sendall(_pack({"Action": "Logoff"}))
        except OSError:
            pass
        sock.close()


def blind_transfer(channel: str, target: str,
                   context: str = "transfer-dial") -> dict[str, Any]:
    """Blind-transfer a live channel to ``target`` via AMI ``Redirect``.

    ``target`` is a dialplan extension in ``context`` — the provisioner
    generates a ``transfer-dial`` context routing to internal extensions or
    the active PSTN trunk, so transfers cannot bypass outbound policy.
    """
    return command({
        "Action": "Redirect",
        "Channel": channel,
        "Context": context,
        "Exten": target,
        "Priority": "1",
    })
