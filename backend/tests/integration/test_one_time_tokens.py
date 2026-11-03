"""
Invite and password-reset tokens: separate types, single use.

The reset endpoint used to accept invite tokens, so anyone holding an invite
link could reset that account's password for 24 hours, as often as they liked.
Activation could also revive a deleted account. These tests call the endpoint
functions against a real database; Redis is replaced by a minimal in-memory
stand-in covering the calls these paths make.
"""

import uuid

import pytest
from fastapi import HTTPException, Response
from starlette.requests import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis_client import redis_pool
from app.core.security import create_invite_token, create_reset_token, verify_password
from app.modules.all_modules import Role
from app.modules.auth import router as auth
from app.modules.staff.models import User
from app.modules.tenants.models import Tenant


class _FakePipeline:
    def __init__(self, store):
        self._store, self._ops = store, []

    def setex(self, key, ttl, value):
        self._ops.append(lambda: self._store.__setitem__(key, value))

    def delete(self, key):
        self._ops.append(lambda: self._store.pop(key, None))

    async def execute(self):
        for op in self._ops:
            op()


class _FakeRedis:
    def __init__(self):
        self.store = {}

    async def set(self, key, value, ex=None, nx=False):
        if nx and key in self.store:
            return None
        self.store[key] = value
        return True

    async def incr(self, key):
        self.store[key] = int(self.store.get(key, 0)) + 1
        return self.store[key]

    async def expire(self, key, ttl):
        return True

    async def exists(self, key):
        return int(key in self.store)

    async def eval(self, script, numkeys, key, window):
        return await self.incr(key)

    async def smembers(self, key):
        return set()

    def pipeline(self):
        return _FakePipeline(self.store)


@pytest.fixture(autouse=True)
def fake_redis(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(redis_pool, "client", fake)

    async def _no_refresh(user_id, request, *args, **kwargs):
        return "refresh-token"
    monkeypatch.setattr(auth, "_issue_refresh", _no_refresh)
    return fake


@pytest.fixture
async def db(db_engine):
    async with db_engine.connect() as conn:
        outer = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False,
                               join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()


@pytest.fixture
async def user(db):
    tag = uuid.uuid4().hex[:8]
    tenant = Tenant(id=uuid.uuid4(), name=f"t {tag}", slug=f"t-{tag}",
                    plan="starter", is_active=True, settings={})
    db.add(tenant)
    await db.flush()
    role = Role(tenant_id=tenant.id, name="Staff", level=1, is_system_role=True)
    db.add(role)
    await db.flush()
    u = User(tenant_id=tenant.id, username=f"u-{tag}", email=f"u-{tag}@example.com",
             password_hash="unusable", role_id=role.id, is_active=False)
    db.add(u)
    await db.flush()
    return u


def _request():
    return Request({"type": "http", "method": "POST", "path": "/api/v1/auth/x",
                    "headers": [(b"user-agent", b"pytest")], "client": ("127.0.0.1", 1),
                    "scheme": "https", "server": ("test", 443)})


async def _reset(db, token, password="New-password-1"):
    return await auth.reset_password_with_token(
        auth.ResetRequest(token=token, new_password=password), _request(), db)


async def _activate(db, token, password="New-password-1"):
    return await auth.activate_account(
        auth.ActivateRequest(token=token, password=password), _request(), Response(), db)


async def test_reset_refuses_invite_tokens(db, user):
    with pytest.raises(HTTPException) as exc:
        await _reset(db, create_invite_token(str(user.id)))
    assert exc.value.status_code == 401
    assert user.password_hash == "unusable"


async def test_reset_token_works_once(db, user):
    token = create_reset_token(str(user.id))
    assert (await _reset(db, token))["success"] is True
    assert verify_password("New-password-1", user.password_hash)
    with pytest.raises(HTTPException) as exc:
        await _reset(db, token, password="Another-password-2")
    assert exc.value.status_code == 401
    assert verify_password("New-password-1", user.password_hash)


@pytest.mark.parametrize("activate", [False, True])
async def test_used_token_stays_used_after_redis_loss(db, user, fake_redis, activate):
    token = create_invite_token(str(user.id)) if activate else create_reset_token(str(user.id))
    redeem = _activate if activate else _reset
    assert (await redeem(db, token))["success"] is True
    await db.commit()
    # An admin can deactivate an activated account later; the old invitation
    # must remain unusable even when every cache marker has disappeared.
    if activate:
        user.is_active = False
        await db.flush()
    fake_redis.store.clear()
    with pytest.raises(HTTPException) as exc:
        await redeem(db, token, password="Replacement-password-2")
    assert exc.value.status_code == 401
    assert verify_password("New-password-1", user.password_hash)
    if activate:
        assert user.is_active is False


async def test_reset_refuses_deleted_user(db, user):
    user.is_deleted = True
    await db.flush()
    with pytest.raises(HTTPException) as exc:
        await _reset(db, create_reset_token(str(user.id)))
    assert exc.value.status_code == 401


async def test_rejected_password_does_not_burn_the_token(db, user):
    token = create_reset_token(str(user.id))
    with pytest.raises(HTTPException) as exc:
        await _reset(db, token, password="short")
    assert exc.value.status_code == 422
    assert (await _reset(db, token))["success"] is True


async def test_invite_cannot_reactivate_after_use(db, user):
    """Activated, then deactivated by an admin: the old link must stay dead."""
    token = create_invite_token(str(user.id))
    assert (await _activate(db, token))["success"] is True
    user.is_active = False
    await db.flush()
    with pytest.raises(HTTPException) as exc:
        await _activate(db, token)
    assert exc.value.status_code == 401
    assert user.is_active is False


async def test_invite_cannot_revive_deleted_user(db, user):
    user.is_deleted = True
    await db.flush()
    with pytest.raises(HTTPException) as exc:
        await _activate(db, create_invite_token(str(user.id)))
    assert exc.value.status_code == 401
    assert user.is_active is False


@pytest.mark.parametrize("redeem", [_reset, _activate])
async def test_token_redemption_is_rate_limited_per_ip(db, user, monkeypatch, redeem):
    monkeypatch.setattr(auth.settings, "TOKEN_REDEEM_RATE_LIMIT_ATTEMPTS", 3)
    for _ in range(3):
        with pytest.raises(HTTPException) as exc:
            await redeem(db, "not-a-token")
        assert exc.value.status_code == 401
    with pytest.raises(HTTPException) as exc:
        await redeem(db, "not-a-token")
    assert exc.value.status_code == 429
    assert exc.value.headers["Retry-After"] == str(auth.settings.TOKEN_REDEEM_RATE_LIMIT_WINDOW)


async def test_failed_redemption_does_not_burn_the_link(db, user, monkeypatch):
    """The used-marker commits with the password change. If the request fails
    after the token check, the rollback must leave the link usable -- a marker
    written to Redis first used to survive the rollback and burn the link."""
    token = create_reset_token(str(user.id))

    def _boom(_password):
        raise RuntimeError("password hashing failed")
    with monkeypatch.context() as m:
        m.setattr(auth, "hash_password", _boom)
        savepoint = await db.begin_nested()   # what get_system_db's rollback undoes
        with pytest.raises(RuntimeError):
            await _reset(db, token)
        await savepoint.rollback()

    assert (await _reset(db, token))["success"] is True
    assert verify_password("New-password-1", user.password_hash)


async def test_link_redeemed_before_0109_still_counts_as_used(db, user, fake_redis):
    """Redemptions recorded only in Redis (before migration 0109) stay final."""
    import hashlib
    token = create_reset_token(str(user.id))
    fake_redis.store["one-time-token:" + hashlib.sha256(token.encode()).hexdigest()] = "used"
    with pytest.raises(HTTPException) as exc:
        await _reset(db, token)
    assert exc.value.status_code == 401
    assert user.password_hash == "unusable"
