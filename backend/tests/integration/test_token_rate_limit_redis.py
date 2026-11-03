"""Redemption budgets have a bounded lifetime in the actual Redis server."""

import hashlib
import uuid

import pytest
from fastapi import HTTPException
from redis.asyncio import Redis
from starlette.requests import Request

from app.core.config import settings
from app.core.redis_client import redis_pool
from app.modules.auth.router import _limit_token_redemption


@pytest.mark.parametrize("action", ["reset", "activate"])
async def test_redemption_budget_expires_without_sliding_on_retries(monkeypatch, action):
    ip = f"test-{uuid.uuid4().hex}"
    key = f"auth-{action}:" + hashlib.sha256(ip.encode()).hexdigest()
    request = Request({"type": "http", "headers": [], "client": (ip, 1)})
    client = Redis.from_url(settings.REDIS_URL, decode_responses=True)
    monkeypatch.setattr(redis_pool, "client", client)
    monkeypatch.setattr(settings, "TOKEN_REDEEM_RATE_LIMIT_ATTEMPTS", 2)
    try:
        await _limit_token_redemption(request, action)
        assert 0 < await client.ttl(key) <= settings.TOKEN_REDEEM_RATE_LIMIT_WINDOW
        # Simulate a nearly elapsed window without waiting in the test.
        await client.expire(key, 30)
        await _limit_token_redemption(request, action)
        with pytest.raises(HTTPException) as exc:
            await _limit_token_redemption(request, action)
        assert exc.value.status_code == 429
        assert 0 < await client.ttl(key) <= 30
        assert await client.get(key) == "3"
    finally:
        await client.delete(key)
        await client.aclose()
