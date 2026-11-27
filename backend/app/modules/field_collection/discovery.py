"""Authorized one-page preparation and one-receipt processing with durable checkpoints.

Explicit API/worker-callable services; no scheduler or ambient service identity.
Raw inbox commits remain independently durable. Caller owns the request transaction.
"""
import json
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import text

from .central import CentralError, PublicationConflict
from .connections import require_active_connection
from .delivery import _asset, _package
from .deployment_bridge import _actor
from .intake import _artifact, _binding, _item, capture_assigned, require_intake_schema
from .reissue import previous_references


async def _access(db, scope, caller, work):
    await require_intake_schema(db)
    if not await db.scalar(text("SELECT to_regclass('fc_inbox.discovery_checkpoints') IS NOT NULL")):
        raise HTTPException(503, 'Collection discovery schema must be installed first.')
    await _actor(db, scope, caller, 'asbuilt.capture')
    item = await _item(db, scope, work)
    if item['assigned_user_id'] != caller:
        raise HTTPException(403, 'Discovery is restricted to the assigned capturer.')
    return item


async def _checkpoint(db, item, *, lock=False):
    params = {'t': item['tenant_id'], 'w': item['id']}
    if lock:
        await db.execute(text('''INSERT INTO fc_inbox.discovery_checkpoints (tenant_id,work_item_id)
            VALUES (:t,:w) ON CONFLICT DO NOTHING'''), params)
    row = (await db.execute(text('''SELECT * FROM fc_inbox.discovery_checkpoints
        WHERE tenant_id=:t AND work_item_id=:w''' + (' FOR UPDATE' if lock else '')), params)).mappings().first()
    return row if row is not None else {'version': 0, 'cycle': 0, 'cursor': None}


async def _page(db, item, page_id):
    row = (await db.execute(text('''SELECT * FROM fc_inbox.discovery_pages
        WHERE tenant_id=:t AND work_item_id=:w AND id=:i'''),
        {'t': item['tenant_id'], 'w': item['id'], 'i': page_id})).mappings().first()
    if row is None:
        raise HTTPException(404, 'Assigned discovery page not found.')
    return row


async def _complete(db, page):
    return bool(await db.scalar(text('SELECT 1 FROM fc_inbox.discovery_completions WHERE tenant_id=:t AND page_id=:p'),
                                {'t': page['tenant_id'], 'p': page['id']}))


async def _processed(db, page):
    rows = (await db.execute(text('''SELECT DISTINCT a.candidate_index FROM fc_inbox.discovery_attempts a
        JOIN fc_inbox.receipts r ON r.tenant_id=a.tenant_id AND r.id=a.receipt_id
        WHERE a.tenant_id=:t AND a.page_id=:p AND a.ready AND r.status='RECEIVED' AND cardinality(r.issues)=0'''),
        {'t': page['tenant_id'], 'p': page['id']})).scalars().all()
    ready = set(rows)
    return next((index for index in range(len(page['candidates'])) if index not in ready), len(page['candidates']))


async def _summary(db, item, page, *, reused=False):
    checkpoint = await _checkpoint(db, item)
    complete = await _complete(db, page)
    # Completed pages report their historical result; pending pages re-evaluate
    # current receipt state, including conflicts discovered after initial capture.
    processed = len(page['candidates']) if complete else await _processed(db, page)
    blocked = (await db.execute(text('''SELECT a.receipt_id,r.status AS receipt_status FROM fc_inbox.discovery_attempts a
        JOIN fc_inbox.receipts r ON r.tenant_id=a.tenant_id AND r.id=a.receipt_id
        WHERE a.tenant_id=:t AND a.page_id=:p AND a.candidate_index=:idx
            AND (r.status<>'RECEIVED' OR cardinality(r.issues)>0)
        ORDER BY a.captured_at DESC,a.id DESC LIMIT 1'''),
        {'t': item['tenant_id'], 'p': page['id'], 'idx': processed})).mappings().first()
    return {'id': page['id'], 'work_item_id': item['id'], 'checkpoint_version': checkpoint['version'],
            'cycle': checkpoint['cycle'], 'candidate_count': len(page['candidates']), 'processed': processed,
            'complete': complete, 'has_next_page': page['next_cursor'] is not None,
            'blocked_receipt': dict(blocked) if blocked is not None and not complete else None, 'reused': reused}


async def discovery_status(db, scope, caller, work):
    item = await _access(db, scope, caller, work)
    checkpoint = await _checkpoint(db, item)
    page_id = await db.scalar(text('''SELECT id FROM fc_inbox.discovery_pages
        WHERE tenant_id=:t AND work_item_id=:w ORDER BY checkpoint_version DESC LIMIT 1'''),
        {'t': item['tenant_id'], 'w': item['id']})
    return {'work_item_id': item['id'], 'checkpoint_version': checkpoint['version'], 'cycle': checkpoint['cycle'],
            'page': await _summary(db, item, await _page(db, item, page_id)) if page_id is not None else None}


async def _context(db, item):
    await _package(db, item)
    artifact, _ = await _artifact(db, item)
    return artifact, await _binding(db, item), await _asset(db, item)


async def _source_authority(adapter, item, artifact):
    await adapter.require_published(artifact)
    if (not await adapter.collector_active(item['central_actor_id'])
            or not await adapter.collector_form_access(item['central_actor_id'], artifact)):
        raise HTTPException(403, 'Current App User access to the open collection form is required.')


async def _guard(db, scope, caller, work, artifact, reference):
    from app.modules.design.service import load_design
    from app.modules.deployment.service import _require_open
    await db.execute(text('SELECT id FROM designs WHERE tenant_id=:t AND id=:d FOR UPDATE'),
                     {'t': work['tenant_id'], 'd': work['design_id']})
    await require_active_connection(db, scope, work['central_origin'])
    item = await _access(db, scope, caller, work['id'])
    item = await _item(db, scope, item['id'], lock=True)
    design = await load_design(db, item['tenant_id'], str(item['design_id']))
    package = await _require_open(db, design, package_id=item['deployment_id'])     # its own package (0130)
    current, _ = await _artifact(db, item)
    if package.id != item['deployment_id'] or current != artifact or await _binding(db, item) != reference:
        raise HTTPException(409, 'Collection package or publication changed during discovery.')
    await _asset(db, item, lock=True)
    return item, await _checkpoint(db, item, lock=True)


async def prepare_discovery(db, scope, caller, work, body, runtime):
    item = await _access(db, scope, caller, work)
    checkpoint = await _checkpoint(db, item)
    if checkpoint['version'] != body.checkpoint_version:
        raise HTTPException(409, 'Discovery checkpoint changed; refresh status before preparing.')
    artifact, reference, asset = await _context(db, item)
    previous = await previous_references(db, item)
    existing = await db.scalar(text('''SELECT id FROM fc_inbox.discovery_pages WHERE tenant_id=:t
        AND work_item_id=:w AND checkpoint_version=:v'''),
        {'t': item['tenant_id'], 'w': item['id'], 'v': checkpoint['version']})
    try:
        async with await runtime.adapter(db, item['tenant_id'], item['connection_id']) as adapter:
            await _source_authority(adapter, item, artifact)
            discovered = None if existing is not None else await adapter.discover_page(artifact,
                actor_id=item['central_actor_id'], work_id=item['id'], reference_field=reference,
                code_field=item['code_field'], asset_code=asset['asset_code'], cursor=checkpoint['cursor'],
                previous_references=previous)
    except PublicationConflict:
        raise HTTPException(409, 'The collection form changed; reconcile discovery.') from None
    except CentralError:
        raise HTTPException(503, 'Discovery source could not be verified; checkpoint was not advanced.') from None
    async with db.begin_nested():
        item, current = await _guard(db, scope, caller, item, artifact, reference)
        if current['version'] != checkpoint['version'] or current['cursor'] != checkpoint['cursor']:
            raise HTTPException(409, 'Discovery checkpoint changed during source reading.')
        prior = await db.scalar(text('''SELECT id FROM fc_inbox.discovery_pages WHERE tenant_id=:t
            AND work_item_id=:w AND checkpoint_version=:v'''),
            {'t': item['tenant_id'], 'w': item['id'], 'v': checkpoint['version']})
        if prior is not None:
            return await _summary(db, item, await _page(db, item, prior), reused=True)
        if discovered.next_cursor is not None and await db.scalar(text('''SELECT 1 FROM fc_inbox.discovery_pages
            WHERE tenant_id=:t AND work_item_id=:w AND cycle=:cycle
              AND (start_cursor=:next OR next_cursor=:next) LIMIT 1'''),
            {'t': item['tenant_id'], 'w': item['id'], 'cycle': checkpoint['cycle'], 'next': discovered.next_cursor}):
            raise HTTPException(503, 'Discovery continuation loop detected; reconcile the source.')
        page_id = uuid4()
        await db.execute(text('''INSERT INTO fc_inbox.discovery_pages
            (tenant_id,id,work_item_id,checkpoint_version,cycle,start_cursor,next_cursor,candidates,scanned,created_by)
            VALUES (:t,:i,:w,:v,:cycle,:start,:next,CAST(:ids AS jsonb),:scanned,:u)'''),
            {'t': item['tenant_id'], 'i': page_id, 'w': item['id'], 'v': checkpoint['version'], 'cycle': checkpoint['cycle'],
             'start': checkpoint['cursor'], 'next': discovered.next_cursor, 'ids': json.dumps(discovered.candidates),
             'scanned': discovered.scanned, 'u': caller})
        return await _summary(db, item, await _page(db, item, page_id))


async def _advance(db, item, page, checkpoint, caller):
    if await _complete(db, page):
        return
    if checkpoint['version'] != page['checkpoint_version'] or checkpoint['cursor'] != page['start_cursor']:
        raise HTTPException(409, 'Discovery page no longer matches its checkpoint.')
    # Stabilize current readiness through checkpoint commit. Raw inbox writes
    # use a separate pool and may have discovered a later conflict.
    await db.execute(text('''SELECT r.id FROM fc_inbox.receipts r WHERE r.tenant_id=:t AND EXISTS
        (SELECT 1 FROM fc_inbox.discovery_attempts a WHERE a.tenant_id=r.tenant_id AND a.receipt_id=r.id
            AND a.page_id=:p AND a.ready) ORDER BY r.id FOR UPDATE'''),
        {'t': page['tenant_id'], 'p': page['id']})
    if await _processed(db, page) != len(page['candidates']):
        return
    await db.execute(text('''INSERT INTO fc_inbox.discovery_completions (tenant_id,page_id,work_item_id,completed_by)
        VALUES (:t,:p,:w,:u)'''), {'t': item['tenant_id'], 'p': page['id'], 'w': item['id'], 'u': caller})
    advanced = await db.scalar(text('''UPDATE fc_inbox.discovery_checkpoints
        SET version=version+1,cycle=cycle+:ended,cursor=:next,updated_at=clock_timestamp()
        WHERE tenant_id=:t AND work_item_id=:w AND version=:v RETURNING version'''),
        {'t': item['tenant_id'], 'w': item['id'], 'v': checkpoint['version'], 'next': page['next_cursor'],
         'ended': 1 if page['next_cursor'] is None else 0})
    if advanced is None:
        raise HTTPException(409, 'Discovery checkpoint changed before completion.')


async def apply_discovery(db, scope, caller, work, page_id, runtime, inbox):
    item = await _access(db, scope, caller, work)
    page = await _page(db, item, page_id)
    if page['created_by'] != caller:
        raise HTTPException(403, 'This discovery page belongs to another capturer.')
    if await _complete(db, page):
        return await _summary(db, item, page, reused=True)
    artifact, reference, _ = await _context(db, item)
    try:
        async with await runtime.adapter(db, item['tenant_id'], item['connection_id']) as adapter:
            await _source_authority(adapter, item, artifact)
    except PublicationConflict:
        raise HTTPException(409, 'The collection form changed; reconcile discovery.') from None
    except CentralError:
        raise HTTPException(503, 'Current discovery source authority could not be verified.') from None
    index = await _processed(db, page)
    # Exactly one intake per request. Its network phase runs before any row lock;
    # partial media or conflicts retain evidence but do not consume the candidate.
    result = None
    if index < len(page['candidates']):
        result = await capture_assigned(db, scope, caller, work, page['candidates'][index], runtime, inbox)
    async with db.begin_nested():
        item, checkpoint = await _guard(db, scope, caller, item, artifact, reference)
        if result is not None:
            receipt = (await db.execute(text('SELECT status,issues FROM fc_inbox.receipts WHERE tenant_id=:t AND id=:r'),
                {'t': item['tenant_id'], 'r': UUID(result['receipt_id'])})).mappings().one()
            ready = receipt['status'] == 'RECEIVED' and not receipt['issues']
            await db.execute(text('''INSERT INTO fc_inbox.discovery_attempts
                (tenant_id,id,page_id,work_item_id,candidate_index,receipt_id,receipt_status,ready,captured_by)
                VALUES (:t,:i,:p,:w,:idx,:r,:status,:ready,:u) ON CONFLICT DO NOTHING'''),
                {'t': item['tenant_id'], 'i': uuid4(), 'p': page['id'], 'w': item['id'], 'idx': index,
                 'r': UUID(result['receipt_id']), 'status': receipt['status'], 'ready': ready, 'u': caller})
        await _advance(db, item, page, checkpoint, caller)
        return await _summary(db, item, page)
