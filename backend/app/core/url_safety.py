# ============================================================
# OPSYN — app/core/url_safety.py
# Validation for URLs that tenant admins configure and the server
# then calls (SmartOLT api_url today; Slack/Teams webhooks next).
#
# A tenant admin is trusted inside their tenant, not with the
# server's network position. Without this check a configured URL
# could point the API or Celery workers at internal services
# (cloud metadata, the database, Redis, other containers).
#
# Rules: https only, no credentials in the URL, a real hostname or
# public IP, and every address the name resolves to must be public.
# Checked when the URL is saved AND again right before each call
# (DNS can change between the two). Redirects must stay disabled
# at the call site (httpx's default) so a public host can't bounce
# the request inward.
#
# Residual risk: a name that resolves differently between this
# check and the connection (DNS rebinding) is not pinned here.
# ============================================================

from __future__ import annotations

import asyncio
import ipaddress
import socket
from typing import Iterable, Optional
from urllib.parse import urlsplit

BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa")
BLOCKED_HOSTS = {"localhost", "localhost.localdomain"}


class UnsafeURLError(ValueError):
    """The URL is not allowed as an outbound destination."""


def _check_ip(ip: ipaddress._BaseAddress, host: str) -> None:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if not ip.is_global or ip.is_multicast:
        raise UnsafeURLError(f"'{host}' resolves to a non-public address.")


def _parse(url: str, allowed_hosts: Optional[Iterable[str]]) -> str:
    """Static checks; returns the lower-cased hostname."""
    if not isinstance(url, str) or not url.strip():
        raise UnsafeURLError("URL is required.")
    try:
        parts = urlsplit(url.strip())
        port = parts.port            # raises ValueError on a bad port
    except ValueError:
        raise UnsafeURLError("URL is malformed.")
    if parts.scheme != "https":
        raise UnsafeURLError("URL must use https.")
    if parts.username or parts.password:
        raise UnsafeURLError("URL must not contain credentials.")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise UnsafeURLError("URL must include a host.")
    if port is not None and not (1 <= port <= 65535):
        raise UnsafeURLError("URL port is invalid.")
    if host in BLOCKED_HOSTS or host.endswith(BLOCKED_HOST_SUFFIXES):
        raise UnsafeURLError(f"'{host}' is not an allowed host.")
    if allowed_hosts is not None:
        allowed = [h.lower() for h in allowed_hosts]
        if not any(host == h or (h.startswith("*.") and host.endswith(h[1:])) for h in allowed):
            raise UnsafeURLError(f"'{host}' is not an allowed host for this integration.")
    try:
        _check_ip(ipaddress.ip_address(host), host)   # IP literal: check directly
    except ValueError as exc:
        if isinstance(exc, UnsafeURLError):
            raise
        # not an IP literal -> hostname, checked after resolution
    return host


def _resolve(host: str) -> list[str]:
    """All addresses `host` resolves to. Separate so tests can replace it."""
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    return list({info[4][0] for info in infos})


def _check_resolved(host: str, addresses: list[str]) -> None:
    if not addresses:
        raise UnsafeURLError(f"'{host}' did not resolve.")
    for addr in addresses:
        _check_ip(ipaddress.ip_address(addr.split("%", 1)[0]), host)


def validate_outbound_url(url: str, *, allowed_hosts: Optional[Iterable[str]] = None) -> str:
    """Validate `url` for saving. Returns it stripped; raises UnsafeURLError."""
    host = _parse(url, allowed_hosts)
    try:
        ipaddress.ip_address(host)
        return url.strip()
    except ValueError:
        pass
    try:
        addresses = _resolve(host)
    except OSError:
        raise UnsafeURLError(f"'{host}' could not be resolved.")
    _check_resolved(host, addresses)
    return url.strip()


async def assert_outbound_url(url: str, *, allowed_hosts: Optional[Iterable[str]] = None) -> None:
    """Request-time re-check, resolving off the event loop."""
    await asyncio.to_thread(validate_outbound_url, url, allowed_hosts=allowed_hosts)
