"""
Every response to an allowed origin must carry CORS headers -- including the
401 that AuthMiddleware answers on its own. CORS used to be the innermost
middleware, so that 401 never passed through it: a cross-origin browser saw an
opaque network error instead of 401 and the token-refresh flow never started.
"""

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from main import app

ORIGIN = settings.ALLOWED_ORIGINS[0]


@pytest.fixture
async def http():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        yield c


async def test_401_from_auth_middleware_carries_cors_headers(http):
    r = await http.get("/api/v1/staff", headers={"Origin": ORIGIN})
    assert r.status_code == 401
    assert r.headers.get("access-control-allow-origin") == ORIGIN
    assert r.headers.get("access-control-allow-credentials") == "true"
    assert r.headers.get("x-content-type-options") == "nosniff"   # security headers too


async def test_preflight_for_protected_route_succeeds(http):
    r = await http.options("/api/v1/staff", headers={
        "Origin": ORIGIN, "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization"})
    assert r.status_code == 200
    assert r.headers.get("access-control-allow-origin") == ORIGIN


async def test_disallowed_origin_gets_no_cors_headers(http):
    r = await http.get("/api/v1/staff", headers={"Origin": "https://attacker.example"})
    assert r.status_code == 401
    assert "access-control-allow-origin" not in r.headers


def test_cors_is_the_outermost_middleware():
    from starlette.middleware.cors import CORSMiddleware
    assert app.user_middleware[0].cls is CORSMiddleware
