"""IF-4B.26C collector identities: one shared service for coordinator QR and collector self-service onboarding.

An identity maps one Opsyn user to one Central App User on one connection. Provisioning and revocation follow
the IF-4B.26 pattern: a durable intent first (no provider I/O), then an explicit apply that reads Central first,
writes at most once and confirms by readback (UNCERTAIN is reconciled by applying again, never by a blind
repeat). App User tokens are never stored: a setup QR reads the token from Central at display time, after the
audit event is committed, and renders it server-side. Coordinator authority is IF-4B.26's (deployment.update plus
current project owner or settings admin) over the identity's design or any design with an active assignment for
its App User; self-service takes no identity id at all, only the signed-in user.
"""
from __future__ import annotations

import hashlib
import json
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text

from .central import CentralError, ProvisioningRefused, ProvisioningUncertain
from .connections import require_active_connection
from .issuance import _authority
from .receipts import InboxScope
from .setup_qr import SetupUnavailable, collect_settings, encode_settings, render

CURRENT = ('PROVISIONING', 'ACTIVE')
PUBLIC = ('i.id,i.connection_id,i.user_id,u.username,i.design_id,i.central_actor_id,i.state,i.replaces,'
          'i.created_by,i.created_at,i.revoked_by,i.revoked_at,i.updated_at')
EVENT = 'id,identity_id,actor_user_id,action,outcome,created_at'
QR_PER_HOUR = 10


async def _ready(db):
    if not await db.scalar(text("""SELECT to_regclass('fc_inbox.collector_identities') IS NOT NULL
        AND to_regclass('fc_inbox.collector_credential_events') IS NOT NULL""")):
        raise HTTPException(503, 'Collector onboarding must be installed first.')


async def _identity(db, tenant, identity_id, *, lock=False):
    row = (await db.execute(text(f'''SELECT {PUBLIC},i.project_id,i.display_tag,i.idempotency_key,i.request_sha256
        FROM fc_inbox.collector_identities i JOIN users u ON u.tenant_id=i.tenant_id AND u.id=i.user_id
        WHERE i.tenant_id=:t AND i.id=:i''' + (' FOR UPDATE OF i' if lock else '')),
        {'t': tenant, 'i': identity_id})).mappings().first()
    if row is None:
        raise HTTPException(404, 'Collector identity not found.')
    return row


def _public(row):
    return {key.split('.')[-1]: row[key.split('.')[-1]] for key in PUBLIC.split(',')}


def _scope(tenant, identity):
    return InboxScope(str(tenant), str(identity['connection_id']), identity['project_id'])


async def _connection(db, tenant, connection_id):
    row = (await db.execute(text('''SELECT id,project_id,profile_id,active FROM fc_inbox.connections
        WHERE tenant_id=:t AND id=:c'''), {'t': tenant, 'c': connection_id})).mappings().first()
    if row is None:
        raise HTTPException(404, 'Collection connection not found.')
    return row


async def _identity_authority(db, caller, identity, *, lock=False):
    """Coordinator authority over one identity: its design, or a design with an active assignment for its App User."""
    designs = [identity['design_id']]
    if identity['central_actor_id'] is not None:
        designs += (await db.execute(text('''SELECT DISTINCT design_id FROM fc_inbox.work_items WHERE tenant_id=:t
            AND connection_id=:c AND central_actor_id=:a AND active AND design_id<>:d ORDER BY design_id'''),
            {'t': caller.tenant_id, 'c': identity['connection_id'], 'a': identity['central_actor_id'],
             'd': identity['design_id']})).scalars().all()
    refusal = None
    for design in designs:
        try:
            await _authority(db, _scope(caller.tenant_id, identity), caller.id, design, lock=lock)
            return design
        except HTTPException as error:
            if error.status_code not in (403, 404):
                raise
            refusal = error
    raise HTTPException(403, 'Collector onboarding requires the issuing coordinator or an administrator.') from refusal


async def _event(db, tenant, identity_id, actor, action, outcome):
    await db.execute(text('''INSERT INTO fc_inbox.collector_credential_events
        (id,tenant_id,identity_id,actor_user_id,action,outcome) VALUES (:i,:t,:d,:u,:a,:o)'''),
        {'i': uuid4(), 't': tenant, 'd': identity_id, 'u': actor, 'a': action, 'o': outcome})


async def _bound_work(db, tenant, identity):
    """Active assignments issued to this identity's App User (must be retired or reissued before a plain revoke)."""
    if identity['central_actor_id'] is None:
        return []
    return [str(value) for value in (await db.execute(text('''SELECT id FROM fc_inbox.work_items WHERE tenant_id=:t
        AND connection_id=:c AND central_actor_id=:a AND active ORDER BY id LIMIT 200'''),
        {'t': tenant, 'c': identity['connection_id'], 'a': identity['central_actor_id']})).scalars().all()]


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


async def _insert(db, caller, *, connection, user_id, design_id, key, digest, replaces=None):
    identity_id = uuid4()
    await db.execute(text('''INSERT INTO fc_inbox.collector_identities (id,tenant_id,connection_id,project_id,user_id,
        design_id,display_tag,replaces,idempotency_key,request_sha256,created_by)
        VALUES (:i,:t,:c,:p,:u,:d,:g,:r,:k,:h,:by)'''),
        {'i': identity_id, 't': caller.tenant_id, 'c': connection['id'], 'p': connection['project_id'], 'u': user_id,
         'd': design_id, 'g': 'opsyn-' + uuid4().hex, 'r': replaces, 'k': key, 'h': digest, 'by': caller.id})
    await _event(db, caller.tenant_id, identity_id, caller.id, 'PROVISION_REQUESTED', 'RECORDED')
    return identity_id


async def _replay(db, caller, key, digest):
    prior = (await db.execute(text('''SELECT id,request_sha256,created_by FROM fc_inbox.collector_identities
        WHERE tenant_id=:t AND idempotency_key=:k'''), {'t': caller.tenant_id, 'k': key})).mappings().first()
    if prior is None:
        return None
    if prior['request_sha256'] != digest or prior['created_by'] != caller.id:
        raise HTTPException(409, 'This onboarding key was already used for a different request or requester.')
    return prior['id']


async def _lock_pair(db, tenant, connection_id, user_id):
    await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:k,0))'),
                     {'k': f'if-identity:{tenant}:{connection_id}:{user_id}'})


async def request_identity(db, caller, body):
    """Durable PROVISIONING intent for one collector on one connection; no provider I/O."""
    await _ready(db)
    connection = await _connection(db, caller.tenant_id, body.connection_id)
    scope = InboxScope(str(caller.tenant_id), str(connection['id']), connection['project_id'])
    await _authority(db, scope, caller.id, body.design_id)
    digest = _digest({'connection': str(body.connection_id), 'user': str(body.user_id), 'design': str(body.design_id)})
    await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:k,0))'),
                     {'k': f'if-identity-key:{caller.tenant_id}:{body.idempotency_key}'})
    prior = await _replay(db, caller, body.idempotency_key, digest)
    if prior is not None:
        return {**_public(await _identity(db, caller.tenant_id, prior)), 'reused': True}
    if not connection['active']:
        raise HTTPException(409, 'The collection connection is paused; no App User was requested.')
    if not await db.scalar(text('''SELECT EXISTS(SELECT 1 FROM users WHERE tenant_id=:t AND id=:u
        AND is_active AND NOT is_deleted)'''), {'t': caller.tenant_id, 'u': body.user_id}):
        raise HTTPException(404, 'Collector not found.')
    await _lock_pair(db, caller.tenant_id, connection['id'], body.user_id)
    if await db.scalar(text('''SELECT EXISTS(SELECT 1 FROM fc_inbox.collector_identities WHERE tenant_id=:t
        AND connection_id=:c AND user_id=:u AND state IN ('PROVISIONING','ACTIVE'))'''),
        {'t': caller.tenant_id, 'c': connection['id'], 'u': body.user_id}):
        raise HTTPException(409, 'This collector already has an App User on this connection; use replace instead.')
    identity_id = await _insert(db, caller, connection=connection, user_id=body.user_id, design_id=body.design_id,
                                key=body.idempotency_key, digest=digest)
    return {**_public(await _identity(db, caller.tenant_id, identity_id)), 'reused': False}


async def revoke_identity(db, caller, identity_id):
    """Durable REVOKING intent; refused while active assignments still use this App User."""
    await _ready(db)
    identity = await _identity(db, caller.tenant_id, identity_id, lock=True)
    await _identity_authority(db, caller, identity)
    if identity['state'] in ('REVOKING', 'REVOKED'):
        return {**_public(identity), 'reused': True}
    if identity['state'] != 'ACTIVE':
        raise HTTPException(409, 'Only an active App User can be revoked; apply the pending provisioning first.')
    bound = await _bound_work(db, caller.tenant_id, identity)
    if bound:
        raise HTTPException(409, f'{len(bound)} active assignment(s) still use this App User; retire or reissue them, '
                                 'or replace the credential instead.')
    await _mark_revoking(db, caller, identity_id)
    return {**_public(await _identity(db, caller.tenant_id, identity_id)), 'reused': False}


async def _mark_revoking(db, caller, identity_id):
    await db.execute(text('''UPDATE fc_inbox.collector_identities SET state='REVOKING', revoked_by=:u,
        updated_at=clock_timestamp() WHERE tenant_id=:t AND id=:i AND state='ACTIVE' '''),
        {'t': caller.tenant_id, 'i': identity_id, 'u': caller.id})
    await _event(db, caller.tenant_id, identity_id, caller.id, 'REVOKE_REQUESTED', 'RECORDED')


async def replace_identity(db, caller, identity_id, body):
    """Lost device or exposed code: revoke the old App User regardless of assignments and provision a new one.

    Central cannot re-token an App User, so the replacement is a new actor; assignments bound to the old one
    are returned for reissue (an issued assignment's App User is part of its snapshot and is not rewritten)."""
    await _ready(db)
    digest = _digest({'replace': str(identity_id)})
    await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:k,0))'),
                     {'k': f'if-identity-key:{caller.tenant_id}:{body.idempotency_key}'})
    old = await _identity(db, caller.tenant_id, identity_id, lock=True)
    await _identity_authority(db, caller, old)
    prior = await _replay(db, caller, body.idempotency_key, digest)
    if prior is not None:
        new = await _identity(db, caller.tenant_id, prior)
        return {'previous': _public(old), 'replacement': _public(new),
                'reissue': await _bound_work(db, caller.tenant_id, old), 'reused': True}
    if old['state'] != 'ACTIVE':
        raise HTTPException(409, 'Only an active App User can be replaced.')
    connection = await _connection(db, caller.tenant_id, old['connection_id'])
    if not connection['active']:
        raise HTTPException(409, 'The collection connection is paused; nothing was replaced.')
    await _lock_pair(db, caller.tenant_id, old['connection_id'], old['user_id'])
    await _mark_revoking(db, caller, identity_id)
    await _event(db, caller.tenant_id, identity_id, caller.id, 'REPLACE_REQUESTED', 'RECORDED')
    new_id = await _insert(db, caller, connection=connection, user_id=old['user_id'], design_id=old['design_id'],
                           key=body.idempotency_key, digest=digest, replaces=identity_id)
    return {'previous': _public(await _identity(db, caller.tenant_id, identity_id)),
            'replacement': _public(await _identity(db, caller.tenant_id, new_id)),
            'reissue': await _bound_work(db, caller.tenant_id, old), 'reused': False}


async def apply_identity(db, caller, identity_id, runtime):
    """Carry out a pending PROVISIONING or REVOKING intent against Central; finished states replay."""
    await _ready(db)
    tenant = caller.tenant_id
    identity = await _identity(db, tenant, identity_id, lock=True)
    await _identity_authority(db, caller, identity)
    if identity['state'] not in ('PROVISIONING', 'REVOKING'):
        return {**_public(identity), 'outcome': None, 'reason': None, 'reused': True}
    provisioning = identity['state'] == 'PROVISIONING'
    reason, actor = None, identity['central_actor_id']
    try:
        async with await runtime.adapter(db, tenant, identity['connection_id']) as adapter:
            if adapter.config.project_id != identity['project_id']:
                raise HTTPException(409, 'The collection connection changed project; nothing was changed.')
            if provisioning:
                actor, changed = await adapter.create_app_user(identity['username'][:160], identity['display_tag'])
            else:
                changed = await adapter.revoke_app_user(identity['central_actor_id'])
            origin = adapter.config.base_url.rstrip('/')
        outcome = 'CONFIRMED' if changed else 'ALREADY'
    except ProvisioningUncertain:
        outcome, origin, reason = 'UNCERTAIN', None, 'Central did not confirm the change; apply again to reconcile.'
    except ProvisioningRefused as error:
        outcome, origin, reason = 'REFUSED', None, str(error)
    except CentralError:
        raise HTTPException(503, 'Central could not be read; nothing was changed. Apply again later.') from None
    # Post-I/O: current authority (locked), then the unchanged active connection.
    await _identity_authority(db, caller, identity, lock=True)
    if origin is not None:
        await require_active_connection(db, _scope(tenant, identity), origin)
    action = 'PROVISION' if provisioning else 'REVOKE'
    await _event(db, tenant, identity_id, caller.id, action, outcome)
    if outcome in ('CONFIRMED', 'ALREADY'):
        if provisioning:
            await db.execute(text('''UPDATE fc_inbox.collector_identities SET state='ACTIVE', central_actor_id=:a,
                updated_at=clock_timestamp() WHERE tenant_id=:t AND id=:i'''), {'t': tenant, 'i': identity_id, 'a': actor})
        else:
            await db.execute(text('''UPDATE fc_inbox.collector_identities SET state='REVOKED',
                revoked_at=clock_timestamp(), updated_at=clock_timestamp() WHERE tenant_id=:t AND id=:i'''),
                {'t': tenant, 'i': identity_id})
    elif outcome == 'REFUSED' and provisioning:
        # Readback found no App User and Central refused: nothing exists, so the collector's slot is freed.
        await db.execute(text('''UPDATE fc_inbox.collector_identities SET state='FAILED', updated_at=clock_timestamp()
            WHERE tenant_id=:t AND id=:i'''), {'t': tenant, 'i': identity_id})
    # A refused or uncertain revoke stays REVOKING: the credential may still be live and must stay visible.
    return {**_public(await _identity(db, tenant, identity_id)), 'outcome': outcome, 'reason': reason, 'reused': False}


async def list_identities(db, caller, design_id, connection_id, after, limit):
    await _ready(db)
    connection = await _connection(db, caller.tenant_id, connection_id)
    await _authority(db, InboxScope(str(caller.tenant_id), str(connection_id), connection['project_id']),
                     caller.id, design_id)
    rows = (await db.execute(text(f'''SELECT {PUBLIC} FROM fc_inbox.collector_identities i
        JOIN users u ON u.tenant_id=i.tenant_id AND u.id=i.user_id
        WHERE i.tenant_id=:t AND i.connection_id=:c AND (CAST(:after AS uuid) IS NULL OR i.id>CAST(:after AS uuid))
        ORDER BY i.id LIMIT :n'''), {'t': caller.tenant_id, 'c': connection_id, 'after': after, 'n': limit + 1})).mappings().all()
    page = rows[:limit]
    return {'success': True, 'data': [_public(row) for row in page], 'has_more': len(rows) > limit,
            'next_cursor': str(page[-1]['id']) if len(rows) > limit and page else None}


async def identity_events(db, caller, identity_id, *, limit=100):
    await _ready(db)
    identity = await _identity(db, caller.tenant_id, identity_id)
    await _identity_authority(db, caller, identity)
    rows = (await db.execute(text(f'''SELECT {EVENT} FROM fc_inbox.collector_credential_events
        WHERE tenant_id=:t AND identity_id=:i ORDER BY created_at DESC, id LIMIT :n'''),
        {'t': caller.tenant_id, 'i': identity_id, 'n': limit})).mappings().all()
    return [dict(row) for row in rows]


async def my_identities(db, caller):
    await _ready(db)
    rows = (await db.execute(text(f'''SELECT {PUBLIC},c.profile_id FROM fc_inbox.collector_identities i
        JOIN users u ON u.tenant_id=i.tenant_id AND u.id=i.user_id
        JOIN fc_inbox.connections c ON c.tenant_id=i.tenant_id AND c.id=i.connection_id
        WHERE i.tenant_id=:t AND i.user_id=:u AND i.state IN ('PROVISIONING','ACTIVE','REVOKING')
        ORDER BY i.created_at DESC, i.id LIMIT 50'''), {'t': caller.tenant_id, 'u': caller.id})).mappings().all()
    return [{**_public(row), 'profile_id': row['profile_id']} for row in rows]


async def setup_rate_limit(client_host, caller):
    """At most QR_PER_HOUR setup codes per user and per client address; fails closed without the limiter."""
    from app.core.redis_client import redis_pool
    client = redis_pool.client
    if client is None:
        raise HTTPException(503, 'Setup codes are temporarily unavailable.')
    for key in (f'fc:setupqr:user:{caller.id}', f'fc:setupqr:ip:{client_host or "unknown"}'):
        count = await client.incr(key)
        if count == 1:
            await client.expire(key, 3600)
        if count > QR_PER_HOUR:
            raise HTTPException(429, 'Too many setup codes were requested; try again later.', headers={'Retry-After': '3600'})


async def _setup_image(db, caller, identity, runtime, *, action, kind):
    """Read the live token, commit the audit event, then render. Nothing token-derived is kept or logged."""
    tenant = caller.tenant_id
    if identity['state'] != 'ACTIVE':
        raise HTTPException(409, 'This App User is not active; no setup code is available.')
    connection = await _connection(db, tenant, identity['connection_id'])
    try:
        async with await runtime.adapter(db, tenant, identity['connection_id']) as adapter:
            if adapter.config.project_id != identity['project_id']:
                raise HTTPException(409, 'The collection connection changed project; no setup code was shown.')
            token = await adapter.app_user_token(identity['central_actor_id'])
            origin, project = adapter.config.base_url.rstrip('/'), adapter.config.project_id
    except CentralError:
        raise HTTPException(503, 'Central could not be read; no setup code was shown.') from None
    if token is None:
        await _event(db, tenant, identity['id'], caller.id, action, 'REFUSED')
        await db.commit()
        raise HTTPException(409, 'Central reports this App User as revoked; replace it to onboard again.')
    await require_active_connection(db, _scope(tenant, identity), origin)
    data = encode_settings(collect_settings(origin, project, token, f"Opsyn {connection['profile_id']}"))
    del token
    await _event(db, tenant, identity['id'], caller.id, action, 'CONFIRMED')
    await db.commit()  # audit before disclosure
    try:
        return render(data, kind)
    except SetupUnavailable:
        raise HTTPException(503, 'Setup code rendering is not installed.') from None


async def coordinator_setup(db, caller, identity_id, runtime, client_host):
    await _ready(db)
    identity = await _identity(db, caller.tenant_id, identity_id)
    await _identity_authority(db, caller, identity)
    await setup_rate_limit(client_host, caller)
    await _identity_authority(db, caller, identity, lock=True)
    return await _setup_image(db, caller, identity, runtime, action='SHOW_QR', kind='png')


async def self_setup(db, caller, connection_id, runtime, client_host, *, save=False):
    """The signed-in collector's own setup code. No identity id is accepted, so no other user's is reachable."""
    await _ready(db)
    row = (await db.execute(text('''SELECT id FROM fc_inbox.collector_identities WHERE tenant_id=:t
        AND connection_id=:c AND user_id=:u AND state='ACTIVE' '''),
        {'t': caller.tenant_id, 'c': connection_id, 'u': caller.id})).scalar()
    if row is None:
        raise HTTPException(404, 'You have no active ODK setup on this connection.')
    await setup_rate_limit(client_host, caller)
    identity = await _identity(db, caller.tenant_id, row)
    # PNG for display too: an image with no active content stays inert whatever CSP the host app applies (the shared
    # security middleware replaces route-level CSP headers; found by the IF-4B.26C-B browser journey).
    return await _setup_image(db, caller, identity, runtime, action='SELF_SAVE_QR' if save else 'SELF_SHOW_QR', kind='png')


async def require_identity_match(db, tenant, connection_id, user_id, actor_id):
    """Issuance guard: a collector with a current identity is issued only its own App User, and no App User that
    belongs to another collector's identity is issued to someone else."""
    if not await db.scalar(text("SELECT to_regclass('fc_inbox.collector_identities') IS NOT NULL")):
        return
    rows = (await db.execute(text('''SELECT user_id,central_actor_id,state FROM fc_inbox.collector_identities
        WHERE tenant_id=:t AND connection_id=:c AND state IN ('PROVISIONING','ACTIVE')
          AND (user_id=:u OR central_actor_id=:a)'''),
        {'t': tenant, 'c': connection_id, 'u': user_id, 'a': actor_id})).mappings().all()
    for row in rows:
        if row['user_id'] == user_id and row['central_actor_id'] != actor_id:
            raise HTTPException(409, "Issue this collector's own App User (Field collection setup), not another one.")
        if row['user_id'] != user_id and row['central_actor_id'] == actor_id:
            raise HTTPException(409, "This App User belongs to another collector's ODK setup.")


__all__ = ['request_identity', 'apply_identity', 'revoke_identity', 'replace_identity', 'list_identities',
           'identity_events', 'my_identities', 'coordinator_setup', 'self_setup', 'require_identity_match']
