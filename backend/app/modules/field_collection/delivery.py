"""Assigned manual collection briefs with current source/local gates and immutable audit."""
import json
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text

from .central import CentralError, PublicationConflict
from .connections import require_active_connection
from .delivery_packet import make_packet
from .deployment_bridge import _actor
from .intake import _artifact, _binding, _item, require_intake_schema


async def _asset(db, item, *, lock=False):
    row = (await db.execute(text('''SELECT asset_code,updated_at,deployment_id FROM net_assets
        WHERE tenant_id=:t AND design_id=:d AND id=:a AND deleted_at IS NULL'''
        + (' FOR SHARE' if lock else '')),
        {'t': item['tenant_id'], 'd': item['design_id'], 'a': item['target_id']})).mappings().first()
    if (row is None or row['updated_at'] != item['base_updated_at']
            or row['deployment_id'] != item['deployment_id']):
        raise HTTPException(409, 'The assigned target changed; reconcile before delivering collection work.')
    return row


async def _package(db, item):
    from app.modules.deployment.service import open_deployment
    # the work item's own package (a design can have several since 0130), still in construction
    package = await open_deployment(db, item['design_id'], item['deployment_id'])
    if package is None or package.id != item['deployment_id'] or package.status != 'IN_PROGRESS':
        raise HTTPException(409, 'Collection delivery requires the current open construction package.')


async def _record(db, item, caller, key, packet, digest):
    params = {'t': item['tenant_id'], 'key': key}
    prior = (await db.execute(text('SELECT * FROM fc_inbox.deliveries WHERE tenant_id=:t AND idempotency_key=:key'), params)).mappings().first()
    if prior is not None:
        if (prior['work_item_id'] != item['id'] or prior['delivered_by'] != caller
                or prior['packet_sha256'] != digest or prior['packet'] != packet):
            raise HTTPException(409, 'This delivery key belongs to a different assignment, actor or packet.')
        return {**prior, 'reused': True}
    row = (await db.execute(text('''INSERT INTO fc_inbox.deliveries
        (tenant_id,id,idempotency_key,work_item_id,delivered_by,packet,packet_sha256)
        VALUES (:t,:i,:key,:w,:u,CAST(:packet AS jsonb),:hash) RETURNING *'''),
        {**params, 'i': uuid4(), 'w': item['id'], 'u': caller, 'packet': json.dumps(packet, allow_nan=False),
         'hash': digest})).mappings().one()
    return {**row, 'reused': False}


async def deliver_assignment(db, scope, caller, work_id, body, runtime):
    await require_intake_schema(db)
    if not await db.scalar(text("SELECT to_regclass('fc_inbox.deliveries') IS NOT NULL")):
        raise HTTPException(503, 'Collection delivery schema must be installed first.')
    await _actor(db, scope, caller, 'asbuilt.capture')
    item = await _item(db, scope, work_id)
    if item['assigned_user_id'] != caller:
        raise HTTPException(403, 'Collection delivery is restricted to the assigned capturer.')
    await _package(db, item)
    reference = await _binding(db, item)
    artifact, _ = await _artifact(db, item)
    await _asset(db, item)
    try:
        async with await runtime.adapter(db, item['tenant_id'], item['connection_id']) as adapter:
            await adapter.require_published(artifact)
            if (not await adapter.collector_active(item['central_actor_id'])
                    or not await adapter.collector_form_access(item['central_actor_id'], artifact)):
                raise HTTPException(403, 'The assigned collector needs active access to this open Central form.')
            origin = adapter.config.base_url.rstrip('/')
    except PublicationConflict:
        raise HTTPException(409, 'The exact published Central form changed; reconcile before delivery.') from None
    except CentralError:
        raise HTTPException(503, 'Collection source authority could not be verified; no assignment brief was issued.') from None
    async with db.begin_nested():
        await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:k,0))'),
                         {'k': f'if-delivery:{scope.tenant_id}:{body.idempotency_key}'})
        await db.execute(text('SELECT id FROM designs WHERE tenant_id=:t AND id=:d AND deleted_at IS NULL FOR UPDATE'),
                         {'t': item['tenant_id'], 'd': item['design_id']})
        await require_active_connection(db, scope, origin)
        item = await _item(db, scope, work_id, lock=True)
        await _actor(db, scope, caller, 'asbuilt.capture')
        if item['assigned_user_id'] != caller:
            raise HTTPException(403, 'The collection capturer assignment changed.')
        from app.modules.design.service import load_design
        from app.modules.deployment.service import _require_open
        design = await load_design(db, item['tenant_id'], str(item['design_id']))
        package = await _require_open(db, design, package_id=item['deployment_id'])
        if package.id != item['deployment_id']:
            raise HTTPException(409, 'The construction package changed during delivery.')
        current, _ = await _artifact(db, item)
        if current != artifact or await _binding(db, item) != reference:
            raise HTTPException(409, 'Published collection mapping changed during delivery.')
        asset = await _asset(db, item, lock=True)
        try:
            packet, digest = make_packet(item, artifact, asset['asset_code'], reference)
        except ValueError:
            raise HTTPException(422, 'The collection assignment does not meet the bounded brief contract.') from None
        record = await _record(db, item, caller, body.idempotency_key, packet, digest)
        return {key: record[key] for key in ('id', 'work_item_id', 'issued_at', 'packet', 'packet_sha256', 'reused')}
