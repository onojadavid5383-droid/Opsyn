"""Minimal source identities for an already authorized project coordinator."""
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from .connections import require_active_connection, require_collection_schema
from .assignment_options import _coordinator
from .issuance import _authority
from .receipts import InboxScope


async def _connection(db, tenant, identity):
    row = (await db.execute(text('''SELECT profile_id,base_url,project_id,active
        FROM fc_inbox.connections WHERE tenant_id=:t AND id=:c'''),
        {'t':tenant,'c':identity})).mappings().first()
    if row is None:
        raise HTTPException(404, 'Collection connection not found.')
    return dict(row)


async def _recheck(db, scope, caller_id, design_id, original, origin):
    # Current staff/permissions/owner, design -> project -> connection lock order.
    await _authority(db, scope, caller_id, design_id, lock=True)
    await require_active_connection(db, scope, origin)
    if await _connection(db, UUID(scope.tenant_id), UUID(scope.connection_id)) != original:
        raise HTTPException(409, 'The approved collection connection changed during the request.')


async def collector_choices(db, caller, design_id, connection_id, runtime, after, limit):
    await require_collection_schema(db)
    await _coordinator(db, caller, design_id)
    original = await _connection(db, caller.tenant_id, connection_id)
    scope = InboxScope(str(caller.tenant_id), str(connection_id), original['project_id'])
    await _authority(db, scope, caller.id, design_id)
    async with await runtime.adapter(db, caller.tenant_id, connection_id) as adapter:
        result = await adapter.list_collectors(after=after, limit=limit)
        await _recheck(db, scope, caller.id, design_id, original, adapter.config.base_url.rstrip('/'))
    return result
