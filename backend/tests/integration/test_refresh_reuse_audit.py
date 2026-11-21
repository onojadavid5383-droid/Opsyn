"""
Refresh-token reuse is audited with the user's tenant (found during chunk 2.7's browser runs).

A reused refresh token revokes its session family (a security control) and writes an `auth.refresh_reuse` audit row.
That row used to be written without a tenant: `audit_logs.tenant_id` is NOT NULL, so the write failed and left the
request's session in a failed transaction. Now the tenant comes from the user (as login does), inside a savepoint.
"""

import json
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis_client import redis_pool
from app.modules.all_modules import Role
from app.modules.audit.router import AuditLog
from app.modules.auth import router as auth
from app.modules.staff.models import User
from app.modules.tenants.models import Tenant


class _ReusedTokenRedis:
    """A refresh record exists, but the rotation script reports it was already used (-1)."""
    def __init__(self, user_id: str):
        self.record = json.dumps({"user_id": user_id, "family_id": "fam-1", "issued_at": 0, "last_used": 0, "ua": "x"})
        self.revoked: dict[str, str] = {}

    async def get(self, key):
        return self.record if key.startswith("refresh:") else None

    async def eval(self, *args):
        return -1

    async def setex(self, key, ttl, value):
        self.revoked[key] = value


@pytest.fixture
async def db(db_engine):
    async with db_engine.connect() as conn:
        outer = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()


async def test_reuse_revokes_the_family_and_audits_it_with_the_users_tenant(db, monkeypatch):
    tag = uuid.uuid4().hex[:8]
    tenant = Tenant(id=uuid.uuid4(), name=f"t {tag}", slug=f"t-{tag}", plan="starter", is_active=True, settings={})
    db.add(tenant)
    await db.flush()
    role = Role(tenant_id=tenant.id, name="Staff", level=1, is_system_role=True)
    db.add(role)
    await db.flush()
    user = User(tenant_id=tenant.id, username=f"u-{tag}", email=f"u-{tag}@example.com", password_hash="x",
                role_id=role.id, is_active=True)
    db.add(user)
    await db.flush()

    fake = _ReusedTokenRedis(str(user.id))
    monkeypatch.setattr(redis_pool, "client", fake)
    assert await auth._consume_refresh("stolen-token", "x", 0, db) is None
    assert fake.revoked == {"session-family:fam-1": "revoked"}

    rows = (await db.execute(select(AuditLog).where(AuditLog.action == "auth.refresh_reuse", AuditLog.actor_id == user.id))).scalars().all()
    assert len(rows) == 1 and rows[0].tenant_id == tenant.id
    # the session is still usable after the audit write (no failed transaction left behind)
    assert (await db.execute(select(User.id).where(User.id == user.id))).scalar_one() == user.id
