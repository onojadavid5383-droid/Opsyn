"""Authenticated, atomic issuance against a registered publication. No publishing."""
from __future__ import annotations

import hashlib
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from .api_contracts import PUBLIC_WORK
from .central import CentralError, PublicationConflict
from .connections import require_active_connection
from .deployment_bridge import _actor, _snapshot_hash, _version, register_position_work_item
from .intake import _artifact, _item, _store_binding, require_intake_schema
from .receipts import InboxScope


async def _authority(db, scope, caller_id, design_id, *, lock=False):
    actor = await _actor(db, scope, caller_id, 'deployment.update')
    return await _design_authority(db, UUID(scope.tenant_id), actor, design_id, lock=lock)


async def _design_authority(db, tenant_id, actor, design_id, *, lock=False):
    """Shared project scope after the caller's deployment capability is checked."""
    from app.modules.approval.service import can
    design = (await db.execute(text('''SELECT project_id FROM designs WHERE tenant_id=:t AND id=:d
        AND deleted_at IS NULL''' + (' FOR UPDATE' if lock else '')),
        {'t': tenant_id, 'd': design_id})).mappings().first()
    if design is None:
        raise HTTPException(404, 'Collection design not found.')
    owner = (await db.execute(text('''SELECT owner_id FROM projects WHERE tenant_id=:t AND id=:p'''
        + (' FOR SHARE' if lock else '')), {'t': tenant_id, 'p': design['project_id']})).mappings().first()
    if owner is None or (owner['owner_id'] != actor.id and not await can(db, actor, 'settings.admin')):
        raise HTTPException(403, 'Collection issuance requires the current project owner or an administrator.')
    return design['project_id']


async def _publication(db, scope, version_id):
    rows = (await db.execute(text('''SELECT * FROM fc_inbox.publications
        WHERE tenant_id=:t AND connection_id=:c AND project_id=:p AND schema_version_id=:v LIMIT 2'''),
        {'t': UUID(scope.tenant_id), 'c': UUID(scope.connection_id), 'p': scope.project_id, 'v': version_id})).mappings().all()
    if len(rows) != 1:
        raise HTTPException(409, 'Register one exact publication for this connection and form version first.')
    version = await _version(db, UUID(scope.tenant_id), version_id)
    return await _artifact(db, {**rows[0], 'snapshot_sha256': _snapshot_hash(version['field_snapshot'])})


async def issue_work(db, tenant_id, caller_id, body, runtime):
    await require_intake_schema(db)
    if not await db.scalar(text("SELECT to_regclass('fc_inbox.work_issuances') IS NOT NULL")):
        raise HTTPException(503, 'Collection issuance schema must be installed first.')
    connection = (await db.execute(text('SELECT project_id FROM fc_inbox.connections WHERE tenant_id=:t AND id=:c'),
        {'t': tenant_id, 'c': body.connection_id})).mappings().first()
    if connection is None:
        raise HTTPException(404, 'Collection connection not found.')
    scope = InboxScope(str(tenant_id), str(body.connection_id), connection['project_id'])
    await _authority(db, scope, caller_id, body.design_id)
    digest = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
    key = {'t': tenant_id, 'key': body.idempotency_key}

    async def prior():
        row = (await db.execute(text('''SELECT * FROM fc_inbox.work_issuances
            WHERE tenant_id=:t AND idempotency_key=:key'''), key)).mappings().first()
        if row is not None and (row['request_sha256'] != digest or row['issued_by'] != caller_id):
            raise HTTPException(409, 'This issuance key was already used for a different request or issuer.')
        return row

    existing = await prior()
    adapter = None
    artifact = None
    if existing is None:
        artifact, _ = await _publication(db, scope, body.schema_version_id)
        await _actor(db, scope, body.assigned_user_id, 'asbuilt.capture')
        await _actor(db, scope, body.reviewer_user_id, 'deployment.update')
        if body.assigned_user_id == body.reviewer_user_id:
            raise HTTPException(422, 'Capture and review require different staff.')
        from .collector_identity import require_identity_match  # IF-4B.26C; lazy: it imports this module
        await require_identity_match(db, tenant_id, body.connection_id, body.assigned_user_id, body.central_actor_id)
        try:
            async with await runtime.adapter(db, tenant_id, body.connection_id) as adapter:
                await adapter.require_published(artifact)
                if not await adapter.collector_active(body.central_actor_id):
                    raise HTTPException(403, 'The assigned Central collector is not active.')
        except PublicationConflict:
            raise HTTPException(409, 'The exact Central form must be published before issuing work.') from None
        except CentralError:
            raise HTTPException(503, 'Collection authority could not be verified; no work was issued.') from None

    async with db.begin_nested():
        # Key serializer precedes all row locks. Other collection flows do not
        # take this lock. Domain order remains design -> project -> connection -> asset.
        await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:k,0))'),
                         {'k': f'if-issue:{tenant_id}:{body.idempotency_key}'})
        await _authority(db, scope, caller_id, body.design_id, lock=True)
        existing = await prior()
        if existing is not None:
            work_id, reused = existing['work_item_id'], True
        else:
            await require_active_connection(db, scope, adapter.config.base_url.rstrip('/'))
            from .collector_identity import require_identity_match
            await require_identity_match(db, tenant_id, body.connection_id, body.assigned_user_id, body.central_actor_id)
            await db.execute(text('''SELECT v.id FROM form_schema_versions v JOIN form_schemas s ON s.id=v.schema_id
                AND s.tenant_id=v.tenant_id WHERE v.tenant_id=:t AND v.id=:v FOR SHARE OF v,s'''),
                {'t': tenant_id, 'v': body.schema_version_id})
            current, fields = await _publication(db, scope, body.schema_version_id)
            if current != artifact:
                raise HTTPException(409, 'Publication changed during issuance; reconcile before retrying.')
            work_id = UUID(await register_position_work_item(db, scope, caller_id, artifact, adapter,
                design_id=body.design_id, target_id=body.target_id, assigned_user_id=body.assigned_user_id,
                reviewer_user_id=body.reviewer_user_id, central_actor_id=body.central_actor_id,
                max_accuracy_m=body.max_accuracy_m, position_field=body.position_field, code_field=body.code_field))
            item = await _item(db, scope, work_id)
            await _store_binding(db, item, fields, body.reference_field, caller_id)
            await db.execute(text('''INSERT INTO fc_inbox.work_issuances
                (tenant_id,idempotency_key,work_item_id,request_sha256,issued_by)
                VALUES (:t,:key,:w,:hash,:u)'''), {**key, 'w': work_id, 'hash': digest, 'u': caller_id})
            reused = False
        # Replay returns the original assignment, even if transfer later stops.
        # It never updates its base timestamp, assignments or activation state.
        item = (await db.execute(text('SELECT * FROM fc_inbox.work_items WHERE tenant_id=:t AND id=:w'),
                                {'t': tenant_id, 'w': work_id})).mappings().one()
        return {**{key: item[key] for key in PUBLIC_WORK.split(',')},
                'reference_field': body.reference_field, 'reused': reused}
