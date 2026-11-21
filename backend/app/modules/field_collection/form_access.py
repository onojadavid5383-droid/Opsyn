"""IF-4B.26 collector form-access provisioning: durable intent, then an explicit audited remote change.

Mirrors publication: `request_access` durably records a PENDING intent (no provider I/O); `apply_access`
reads Central first, writes at most once, confirms by readback and records CONFIRMED / ALREADY / REFUSED
or UNCERTAIN. A PENDING or UNCERTAIN intent is reconciled by applying it again (read-first, never a blind
re-write). Authority is the issuing coordinator's: deployment.update plus current project owner or
settings admin, checked before provider I/O and again (locked) after it. Tokens never enter this module.
"""
from __future__ import annotations

import hashlib
import json
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import text

from .central import AccessRefused, AccessUncertain, CentralError, PublicationConflict
from .connections import require_active_connection
from .issuance import _authority, _publication
from .receipts import InboxScope

FINAL = ('CONFIRMED', 'ALREADY', 'REFUSED')
PUBLIC = ('id,work_item_id,connection_id,form_id,form_version,central_actor_id,action,outcome,'
          'requested_by,created_at,resolved_at')


async def _ready(db):
    if not await db.scalar(text("SELECT to_regclass('fc_inbox.collector_grants') IS NOT NULL")):
        raise HTTPException(503, 'Collector access provisioning must be installed first.')


async def _work(db, tenant_id, work_id, *, lock=False):
    row = (await db.execute(text('''SELECT id,connection_id,project_id,form_id,form_version,schema_version_id,
        design_id,central_actor_id,active FROM fc_inbox.work_items WHERE tenant_id=:t AND id=:w'''
        + (' FOR SHARE' if lock else '')), {'t': tenant_id, 'w': work_id})).mappings().first()
    if row is None:
        raise HTTPException(404, 'Issued collection assignment not found.')
    return row


async def _shared(db, tenant_id, work):
    """Another active assignment still needs the same App User on the same form."""
    return await db.scalar(text('''SELECT EXISTS(SELECT 1 FROM fc_inbox.work_items WHERE tenant_id=:t AND id<>:w
        AND active AND connection_id=:c AND form_id=:f AND central_actor_id=:a)'''),
        {'t': tenant_id, 'w': work['id'], 'c': work['connection_id'], 'f': work['form_id'], 'a': work['central_actor_id']})


def _scope(tenant_id, work):
    return InboxScope(str(tenant_id), str(work['connection_id']), work['project_id'])


def _public(row):
    return {key: row[key] for key in PUBLIC.split(',')}


async def access_history(db, caller, work_id, *, limit=50):
    await _ready(db)
    work = await _work(db, caller.tenant_id, work_id)
    await _authority(db, _scope(caller.tenant_id, work), caller.id, work['design_id'])
    rows = (await db.execute(text(f'''SELECT {PUBLIC} FROM fc_inbox.collector_grants WHERE tenant_id=:t AND work_item_id=:w
        ORDER BY created_at DESC, id LIMIT :n'''), {'t': caller.tenant_id, 'w': work_id, 'n': limit})).mappings().all()
    return [_public(row) for row in rows]


async def request_access(db, caller, work_id, body):
    """Durable PENDING intent; same key + same request replays it, a different request conflicts."""
    await _ready(db)
    action = body.action
    work = await _work(db, caller.tenant_id, work_id)
    await _authority(db, _scope(caller.tenant_id, work), caller.id, work['design_id'])
    digest = hashlib.sha256(json.dumps({'work': str(work_id), 'action': action}, sort_keys=True).encode()).hexdigest()
    await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:k,0))'),
                     {'k': f'if-access:{caller.tenant_id}:{body.idempotency_key}'})
    prior = (await db.execute(text(f'''SELECT {PUBLIC},request_sha256 FROM fc_inbox.collector_grants
        WHERE tenant_id=:t AND idempotency_key=:k'''), {'t': caller.tenant_id, 'k': body.idempotency_key})).mappings().first()
    if prior is not None:
        if prior['request_sha256'] != digest or prior['requested_by'] != caller.id:
            raise HTTPException(409, 'This access key was already used for a different request or requester.')
        return {**_public(prior), 'reused': True}
    if action == 'GRANT' and not work['active']:
        raise HTTPException(409, 'Form access is granted only for an active assignment.')
    if action == 'REVOKE' and await _shared(db, caller.tenant_id, work):
        raise HTTPException(409, 'Another active assignment still needs this collector on this form; access was kept.')
    row = (await db.execute(text(f'''INSERT INTO fc_inbox.collector_grants (id,tenant_id,work_item_id,connection_id,
        project_id,form_id,form_version,central_actor_id,action,idempotency_key,request_sha256,requested_by)
        VALUES (:i,:t,:w,:c,:p,:f,:v,:a,:action,:k,:h,:u) RETURNING {PUBLIC}'''),
        {'i': uuid4(), 't': caller.tenant_id, 'w': work_id, 'c': work['connection_id'], 'p': work['project_id'],
         'f': work['form_id'], 'v': work['form_version'], 'a': work['central_actor_id'], 'action': action,
         'k': body.idempotency_key, 'h': digest, 'u': caller.id})).mappings().one()
    return {**_public(row), 'reused': False}


async def _resolve(db, tenant_id, intent_id, outcome):
    return (await db.execute(text(f'''UPDATE fc_inbox.collector_grants SET outcome=:o, resolved_at=clock_timestamp()
        WHERE tenant_id=:t AND id=:i RETURNING {PUBLIC}'''), {'t': tenant_id, 'i': intent_id, 'o': outcome})).mappings().one()


async def apply_access(db, caller, work_id, intent_id, runtime):
    await _ready(db)
    tenant = caller.tenant_id
    work = await _work(db, tenant, work_id)
    scope = _scope(tenant, work)
    await _authority(db, scope, caller.id, work['design_id'])
    intent = (await db.execute(text(f'''SELECT {PUBLIC} FROM fc_inbox.collector_grants
        WHERE tenant_id=:t AND id=:i AND work_item_id=:w'''), {'t': tenant, 'i': intent_id, 'w': work_id})).mappings().first()
    if intent is None:
        raise HTTPException(404, 'Collector access request not found.')
    if intent['outcome'] in FINAL:
        return {**_public(intent), 'reason': None, 'reused': True}
    grant = intent['action'] == 'GRANT'
    if grant and not work['active']:
        raise HTTPException(409, 'Form access is granted only for an active assignment.')
    if not grant and await _shared(db, tenant, work):
        raise HTTPException(409, 'Another active assignment still needs this collector on this form; access was kept.')
    artifact, _ = await _publication(db, scope, work['schema_version_id'])
    reason = None
    try:
        async with await runtime.adapter(db, tenant, work['connection_id']) as adapter:
            changed = await adapter.set_form_access(work['central_actor_id'], artifact, grant=grant)
            origin = adapter.config.base_url.rstrip('/')
        outcome = 'CONFIRMED' if changed else 'ALREADY'
    except AccessUncertain:
        outcome, origin, reason = 'UNCERTAIN', None, 'Central did not confirm the change; apply again to reconcile.'
    except (AccessRefused, PublicationConflict) as error:
        outcome, origin, reason = 'REFUSED', None, str(error)
    except CentralError:
        raise HTTPException(503, 'Central could not be read; nothing was changed. Apply again later.') from None
    # Post-I/O: current authority (locked, design -> project), then the unchanged active connection.
    await _authority(db, scope, caller.id, work['design_id'], lock=True)
    if origin is not None:
        await require_active_connection(db, scope, origin)
    current = await _work(db, tenant, work_id, lock=True)
    if current['central_actor_id'] != work['central_actor_id'] or current['form_id'] != work['form_id']:
        raise HTTPException(409, 'The assignment changed during the access request; apply again to reconcile.')
    row = await _resolve(db, tenant, UUID(str(intent_id)), outcome)
    return {**_public(row), 'reason': reason, 'reused': False}
