"""Finite, current-authenticated discovery jobs; no scheduler or stored identity.

Claim commits in a separate HTTP request before source I/O. Lease fencing and
job events commit with discovery changes in the caller's step transaction.
"""
from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text

from .api_contracts import DiscoveryRequest
from .deployment_bridge import _actor
from .discovery import _access, _checkpoint, _context, apply_discovery, prepare_discovery

TERMINAL = frozenset({'PAUSED', 'SUCCEEDED', 'CANCELLED', 'EXPIRED'})
PUBLIC = ('id', 'work_item_id', 'state', 'revision', 'claims', 'steps', 'failures', 'code',
          'next_attempt_at', 'expires_at', 'created_at', 'updated_at')


def retry_policy(failures):
    """Fixed initial bounded policy; never persist provider bodies/error strings."""
    return ('RETRY', 30 if failures == 1 else 120) if failures < 3 else ('PAUSED', 0)


async def _base(db, scope, actor, work):
    await _actor(db, scope, actor, 'asbuilt.capture')
    if not await db.scalar(text("SELECT to_regclass('fc_inbox.discovery_jobs') IS NOT NULL")):
        raise HTTPException(503, 'Discovery job schema must be installed first.')
    assigned = await db.scalar(text('''SELECT assigned_user_id FROM fc_inbox.work_items
        WHERE tenant_id=:t AND id=:w'''), {'t': scope.tenant_id, 'w': work})
    if assigned != actor:
        raise HTTPException(403, 'Discovery jobs require the current assigned capturer.')


async def _job(db, scope, actor, work, job_id, *, lock=False):
    await _base(db, scope, actor, work)
    row = (await db.execute(text('''SELECT * FROM fc_inbox.discovery_jobs
        WHERE tenant_id=:t AND work_item_id=:w AND id=:j''' + (' FOR UPDATE' if lock else '')),
        {'t': scope.tenant_id, 'w': work, 'j': job_id})).mappings().first()
    if row is None:
        raise HTTPException(404, 'Assigned discovery job not found.')
    if row['requested_by'] != actor:
        raise HTTPException(403, 'This discovery job belongs to another capturer.')
    return dict(row)


async def _now(db):
    # Read after any FOR UPDATE wait, not before waiting for the lease row.
    return await db.scalar(text('SELECT clock_timestamp()'))


def _public(row, *, reused=False):
    return {**{key: row[key] for key in PUBLIC}, 'reused': reused}


async def _event(db, row, actor, action):
    await db.execute(text('''INSERT INTO fc_inbox.discovery_job_events
        (tenant_id,job_id,revision,actor_id,action,state,code) VALUES (:t,:j,:v,:u,:a,:s,:c)'''),
        {'t': row['tenant_id'], 'j': row['id'], 'v': row['revision'], 'u': actor,
         'a': action, 's': row['state'], 'c': row['code']})


async def _write(db, row, actor, action, **changes):
    current = {**row, **changes, 'revision': row['revision'] + 1, 'updated_at': await _now(db)}
    fields = ('state', 'page_id', 'revision', 'claims', 'steps', 'failures', 'code',
              'lease_token', 'lease_until', 'next_attempt_at', 'updated_at')
    await db.execute(text('UPDATE fc_inbox.discovery_jobs SET '
        + ','.join(f'{key}=:{key}' for key in fields) + ' WHERE tenant_id=:t AND id=:j'),
        {**{key: current[key] for key in fields}, 't': row['tenant_id'], 'j': row['id']})
    await _event(db, current, actor, action)
    return current


async def create_job(db, scope, actor, work, body):
    await _base(db, scope, actor, work)
    prior = await db.scalar(text('''SELECT id FROM fc_inbox.discovery_jobs
        WHERE tenant_id=:t AND work_item_id=:w AND idempotency_key=:k'''),
        {'t': scope.tenant_id, 'w': work, 'k': body.idempotency_key})
    if prior is not None:
        return _public(await _job(db, scope, actor, work, prior), reused=True)
    item = await _access(db, scope, actor, work)
    await _context(db, item)
    async with db.begin_nested():
        checkpoint = await _checkpoint(db, item, lock=True)
        job_id = uuid4()
        inserted = await db.scalar(text('''INSERT INTO fc_inbox.discovery_jobs
            (tenant_id,id,work_item_id,requested_by,idempotency_key,start_cycle,state)
            VALUES (:t,:j,:w,:u,:k,:cycle,'READY') ON CONFLICT DO NOTHING RETURNING id'''),
            {'t': scope.tenant_id, 'j': job_id, 'w': work, 'u': actor,
             'k': body.idempotency_key, 'cycle': checkpoint['cycle']})
        if inserted is None:
            prior = await db.scalar(text('''SELECT id FROM fc_inbox.discovery_jobs
                WHERE tenant_id=:t AND work_item_id=:w AND idempotency_key=:k'''),
                {'t': scope.tenant_id, 'w': work, 'k': body.idempotency_key})
            if prior is None:
                raise HTTPException(409, 'An active discovery job already exists for this assignment.')
            return _public(await _job(db, scope, actor, work, prior), reused=True)
        row = await _job(db, scope, actor, work, job_id)
        await _event(db, row, actor, 'CREATED')
        return _public(row)


async def job_status(db, scope, actor, work, job_id):
    row = await _job(db, scope, actor, work, job_id)
    events = (await db.execute(text('''SELECT revision,action,state,code,recorded_at
        FROM fc_inbox.discovery_job_events WHERE tenant_id=:t AND job_id=:j
        ORDER BY revision DESC LIMIT 10'''), {'t': scope.tenant_id, 'j': job_id})).mappings().all()
    return {**_public(row), 'events': [dict(event) for event in reversed(events)]}


async def list_jobs(db, scope, actor, work, *, after=None, limit=50):
    """Bounded retained metadata for the current capturer, never stored leases."""
    await _base(db, scope, actor, work)
    rows = (await db.execute(text('''SELECT ''' + ','.join(PUBLIC) + ''' FROM fc_inbox.discovery_jobs
        WHERE tenant_id=:t AND work_item_id=:w AND requested_by=:u
          AND (CAST(:after AS uuid) IS NULL OR id>CAST(:after AS uuid))
        ORDER BY id LIMIT :n'''), {'t': scope.tenant_id, 'w': work, 'u': actor,
        'after': after, 'n': limit + 1})).mappings().all()
    return {'success': True, 'data': [_public(row) for row in rows[:limit]], 'has_more': len(rows) > limit}


async def cancel_job(db, scope, actor, work, job_id):
    row = await _job(db, scope, actor, work, job_id, lock=True)
    if row['state'] in TERMINAL:
        return _public(row, reused=True)
    return _public(await _write(db, row, actor, 'CANCELLED', state='CANCELLED', lease_token=None, lease_until=None))


async def claim_job(db, scope, actor, work, job_id):
    await _access(db, scope, actor, work)
    row = await _job(db, scope, actor, work, job_id, lock=True)
    now = await _now(db)
    if row['state'] in TERMINAL:
        return {**_public(row, reused=True), 'lease': None}
    if row['expires_at'] <= now:
        row = await _write(db, row, actor, 'EXPIRED', state='EXPIRED', lease_token=None, lease_until=None)
        return {**_public(row), 'lease': None}
    if row['state'] == 'RUNNING' and row['lease_until'] > now:
        raise HTTPException(409, 'The discovery job already has a live lease.')
    if row['state'] == 'RETRY' and row['next_attempt_at'] > now:
        raise HTTPException(409, 'The discovery retry is not due yet.')
    failures = row['failures'] + (1 if row['state'] == 'RUNNING' else 0)
    if failures >= 3 or row['claims'] >= 50:
        row = await _write(db, row, actor, 'PAUSED', state='PAUSED', failures=min(failures, 3),
            code='LEASE_EXPIRED' if failures >= 3 else 'STEP_LIMIT', lease_token=None, lease_until=None)
        return {**_public(row), 'lease': None}
    token = uuid4()
    until = min(now + timedelta(minutes=5), row['expires_at'])
    row = await _write(db, row, actor, 'CLAIMED', state='RUNNING', claims=row['claims'] + 1,
        failures=failures, lease_token=token, lease_until=until)
    return {**_public(row), 'lease': {'token': token, 'until': until}}


async def _fence(db, row, token):
    now = await _now(db)
    if (row['state'] != 'RUNNING' or row['lease_token'] != token
            or row['lease_until'] <= now or row['expires_at'] <= now):
        raise HTTPException(409, 'The discovery lease expired, changed or was cancelled; no local progress committed.')


async def _finish(db, scope, actor, work, job_id, token, *, result=None, error=None):
    row = await _job(db, scope, actor, work, job_id, lock=True)
    await _fence(db, row, token)
    steps = row['steps'] + 1
    changes = {'steps': steps, 'lease_token': None, 'lease_until': None}
    if error is not None or (result is not None and result.get('blocked_receipt')):
        code = 'SOURCE_UNAVAILABLE' if error == 503 else 'SCOPE_CHANGED' if error is not None else 'EVIDENCE_BLOCKED'
        failures = min(row['failures'] + 1, 3)
        state, seconds = retry_policy(failures) if error in (None, 503) else ('PAUSED', 0)
        changes.update(state=state, failures=failures, code=code,
                       next_attempt_at=await _now(db) + timedelta(seconds=seconds))
    else:
        finished = result['complete'] and result['cycle'] > row['start_cycle']
        changes.update(state='SUCCEEDED' if finished else 'READY', failures=0, code=None,
                       page_id=None if result['complete'] else result['id'], next_attempt_at=await _now(db))
    if steps >= 50 and changes['state'] not in TERMINAL:
        changes.update(state='PAUSED', code='STEP_LIMIT')
    return _public(await _write(db, row, actor, 'STEP', **changes))


async def step_job(db, scope, actor, work, job_id, body, runtime, inbox):
    row = await _job(db, scope, actor, work, job_id)
    await _fence(db, row, body.lease_token)
    try:
        async with db.begin_nested():
            item = await _access(db, scope, actor, work)
            checkpoint = await _checkpoint(db, item)
            if checkpoint['cycle'] > row['start_cycle']:
                # Another authorized request completed this finite cycle.
                result = {'id': None, 'complete': True, 'cycle': checkpoint['cycle']}
            elif row['page_id'] is None:
                result = await prepare_discovery(db, scope, actor, work,
                    DiscoveryRequest(checkpoint_version=checkpoint['version']), runtime)
            else:
                result = await apply_discovery(db, scope, actor, work, row['page_id'], runtime, inbox)
            return await _finish(db, scope, actor, work, job_id, body.lease_token, result=result)
    except HTTPException as exc:
        # The savepoint rolls back local associations/checkpoint before recording
        # a sanitized retry outcome. Independently committed raw evidence remains.
        async with db.begin_nested():
            return await _finish(db, scope, actor, work, job_id, body.lease_token, error=exc.status_code)
