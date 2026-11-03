"""
/health must report real dependency state, with a status code a container
healthcheck can act on: 200 when the database and Redis answer, 503 otherwise.
It used to run a bare "SELECT 1" string, which SQLAlchemy 2 rejects, so the
database always showed as down -- yet the reply was still 200.
"""

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.redis_client import redis_pool
from main import app


class _Redis:
    def __init__(self, ok):
        self.ok = ok

    async def ping(self):
        if not self.ok:
            raise ConnectionError("redis down")
        return True


@pytest.fixture(autouse=True)
async def _dispose_app_engines():
    """/health pings through the app's module-level engine; without this a later
    test would get a pooled connection bound to this test's closed loop --
    and an earlier test may have left one behind, so dispose on both sides."""
    from app.core import database
    await database.engine.dispose()
    yield
    await database.engine.dispose()


@pytest.fixture
async def http():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        yield c


async def test_health_is_200_when_everything_answers(http, monkeypatch):
    monkeypatch.setattr(redis_pool, "client", _Redis(ok=True))
    r = await http.get("/health")
    assert r.status_code == 200, r.text
    assert r.json()["database"] == "ok"
    assert r.json()["redis"] == "ok"
    assert r.json()["status"] == "healthy"


async def test_health_is_503_when_redis_is_down(http, monkeypatch):
    monkeypatch.setattr(redis_pool, "client", _Redis(ok=False))
    r = await http.get("/health")
    assert r.status_code == 503
    assert r.json()["status"] == "degraded"
    assert r.json()["database"] == "ok"
    assert r.json()["redis"] == "error"


async def test_health_is_503_when_database_is_down(http, monkeypatch):
    from app.core import database
    async def _down():
        return False
    monkeypatch.setattr(database, "ping_db", _down)
    monkeypatch.setattr(redis_pool, "client", _Redis(ok=True))
    r = await http.get("/health")
    assert r.status_code == 503
    assert r.json()["database"] == "error"
