# ============================================================
# OPSYN — app/core/utils.py
# Shared utility helpers for request handling.
# G.1.3: IP extraction for audit logging.
# ============================================================

from typing import Optional
from fastapi import Request


def get_client_ip(request: Request) -> Optional[str]:
    """Return the client IP for audit logging.

    Deliberately does NOT read X-Forwarded-For itself: any client can send
    that header, so trusting it here would let a caller write an arbitrary IP
    into the audit trail. Proxy resolution happens once, at the edge -- nginx
    overwrites X-Forwarded-For with $remote_addr and uvicorn runs with
    --proxy-headers (docker-compose.prod.yml), so request.client.host is
    already the real client address behind the proxy.
    """
    if request.client:
        return request.client.host
    return None
