"""
Tenant context must cover every transaction of a request, not just the first.

Services commit mid-request (staff update, onboarding approval, ...). The
tenant GUC is transaction-local, so it has to be re-applied each time a new
transaction begins or everything after the first commit runs unscoped.
"""

import uuid

from sqlalchemy import text

from app.core.context import tenant_id_ctx
from app.core.database import engine, get_db

GUC = text("SELECT current_setting('app.tenant_id', true)")


async def _drive(tenant_id):
    # Drop pooled connections an earlier test (another event loop) left behind.
    await engine.dispose()
    token = tenant_id_ctx.set(tenant_id)
    seen = []
    try:
        gen = get_db()
        session = await gen.__anext__()
        seen.append((await session.execute(GUC)).scalar())
        await session.commit()
        seen.append((await session.execute(GUC)).scalar())
        await session.rollback()
        seen.append((await session.execute(GUC)).scalar())
        await gen.aclose()
    finally:
        tenant_id_ctx.reset(token)
        # The app engine's pool is bound to this test's event loop.
        await engine.dispose()
    return seen


async def test_tenant_context_survives_commit_and_rollback():
    tid = uuid.uuid4()
    assert await _drive(tid) == [str(tid)] * 3


async def test_no_tenant_context_is_empty_not_inherited():
    # A pooled connection must never carry a previous request's tenant.
    await _drive(uuid.uuid4())
    seen = await _drive(None)
    assert all(v in ("", None) for v in seen), seen
