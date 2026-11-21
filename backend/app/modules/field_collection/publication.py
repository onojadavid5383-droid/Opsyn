"""Durable prepare, then authorized remote publish and local confirmation.

There is no distributed transaction. PREPARED survives an uncertain remote
result or failed local confirmation; retry reconciles Central's exact bytes.
"""
from __future__ import annotations

import hashlib
import json
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text

from .artifact import ArtifactError, PublicationArtifact, ValidatorError, build_artifact, verify_artifact
from .central import CentralError, PublicationConflict
from .compiler import CompileError, PublishedForm, publication_form_id
from .connections import require_active_connection
from .deployment_bridge import _actor, _snapshot_hash, _version
from .intake import require_intake_schema
from .receipts import InboxScope


async def _ready(db):
    await require_intake_schema(db)
    if not await db.scalar(text('''SELECT to_regclass('fc_inbox.publication_jobs') IS NOT NULL
        AND to_regclass('fc_inbox.publication_confirmations') IS NOT NULL''')):
        raise HTTPException(503, 'Collection publication schema must be installed first.')


async def _scope(db, tenant, connection):
    row = (await db.execute(text('SELECT project_id FROM fc_inbox.connections WHERE tenant_id=:t AND id=:c'),
                           {'t': tenant, 'c': connection})).mappings().first()
    if row is None:
        raise HTTPException(404, 'Collection connection not found.')
    return InboxScope(str(tenant), str(connection), row['project_id'])


async def _source(db, tenant, version_id, *, lock=False):
    if lock:
        # Existing form publication updates version before schema; retain that order.
        schema_id = await db.scalar(text('''SELECT schema_id FROM form_schema_versions
            WHERE tenant_id=:t AND id=:v FOR SHARE'''), {'t': tenant, 'v': version_id})
        await db.execute(text('SELECT id FROM form_schemas WHERE tenant_id=:t AND id=:s FOR SHARE'),
                         {'t': tenant, 's': schema_id})
    row = await _version(db, tenant, version_id)
    title = await db.scalar(text('SELECT name FROM form_schemas WHERE tenant_id=:t AND id=:s'),
                            {'t': tenant, 's': row['schema_id']})
    return PublishedForm(str(tenant), str(row['schema_id']), str(version_id), row['version_number'],
                         title, row['field_snapshot'])


async def _job(db, tenant, job_id):
    row = (await db.execute(text('SELECT * FROM fc_inbox.publication_jobs WHERE tenant_id=:t AND id=:i'),
                           {'t': tenant, 'i': job_id})).mappings().first()
    if row is None:
        raise HTTPException(404, 'Collection publication not found.')
    return row


async def _authority(db, scope, caller, job=None):
    from app.modules.approval.service import can
    actor = await _actor(db, scope, caller, 'forms.admin')
    if job is not None and job['prepared_by'] != caller and not await can(db, actor, 'settings.admin'):
        raise HTTPException(404, 'Collection publication not found.')


async def _result(db, job, reused):
    confirmed = await db.scalar(text('''SELECT confirmed_at FROM fc_inbox.publication_confirmations
        WHERE tenant_id=:t AND job_id=:i'''), {'t': job['tenant_id'], 'i': job['id']})
    return {key: job[key] for key in ('id', 'connection_id', 'schema_version_id', 'form_id', 'form_version', 'prepared_at')} | {
        'status': 'CONFIRMED' if confirmed else 'PREPARED', 'confirmed_at': confirmed, 'reused': reused}


async def _validate(runtime, artifact):
    try:
        result = await runtime.validate(artifact)
    except (ValidatorError, ArtifactError):
        raise HTTPException(503, 'Pinned collection validator is unavailable; no publication was authorized.') from None
    if (not result.valid or result.exit_code != 0
            or result.xml_sha256 != hashlib.sha256(artifact.xml).hexdigest()
            or result.jar_sha256 != runtime.validator.jar_sha256):
        raise HTTPException(422, 'The exact collection form did not pass pinned ODK validation.')
    return result


async def prepare_publication(db, tenant, caller, body, connections, runtime):
    await _ready(db)
    policy = runtime.policy(tenant, body.policy_id)
    scope = await _scope(db, tenant, policy.connection_id)
    await _authority(db, scope, caller)

    async def prior():
        row = (await db.execute(text('SELECT * FROM fc_inbox.publication_jobs WHERE tenant_id=:t AND idempotency_key=:k'),
                               {'t': tenant, 'k': body.idempotency_key})).mappings().first()
        if row is not None and (row['prepared_by'] != caller or row['policy_sha256'] != policy.fingerprint()):
            raise HTTPException(409, 'This publication key was already used for another issuer or export policy.')
        return row

    old = await prior()
    if old is not None:
        return await _result(db, old, True)
    async with await connections.adapter(db, tenant, policy.connection_id) as adapter:
        origin = adapter.config.base_url.rstrip('/')
    form = await _source(db, tenant, policy.schema_version_id)
    try:
        artifact = build_artifact(form, policy.context())
    except CompileError:
        raise HTTPException(422, 'The published snapshot/export policy is not supported by this collection mapping.') from None
    validation = await _validate(runtime, artifact)
    async with db.begin_nested():
        await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:k,0))'),
                         {'k': f'if-prepare:{tenant}:{body.idempotency_key}'})
        await _authority(db, scope, caller)
        old = await prior()
        if old is not None:
            return await _result(db, old, True)
        await require_active_connection(db, scope, origin)
        if await _source(db, tenant, policy.schema_version_id, lock=True) != form:
            raise HTTPException(409, 'Published source changed during validation; prepare again.')
        manifest = json.loads(artifact.manifest)
        job_id = await db.scalar(text('''INSERT INTO fc_inbox.publication_jobs
            (id,tenant_id,idempotency_key,connection_id,project_id,schema_version_id,policy_id,policy_sha256,
             form_id,form_version,snapshot_sha256,xml_sha256,artifact_xml,artifact_manifest,
             validator_sha256,validator_exit_code,prepared_by)
            VALUES (:i,:t,:k,:c,:p,:v,:policy,:policy_hash,:f,:fv,:snapshot,:xml_hash,:xml,:manifest,:jar,0,:u)
            ON CONFLICT DO NOTHING RETURNING id'''),
            {'i': uuid4(), 't': tenant, 'k': body.idempotency_key, 'c': policy.connection_id, 'p': scope.project_id,
             'v': policy.schema_version_id, 'policy': policy.policy_id, 'policy_hash': policy.fingerprint(),
             'f': publication_form_id(str(tenant), form.schema_id), 'fv': str(form.version_number),
             'snapshot': manifest['source_snapshot_sha256'], 'xml_hash': validation.xml_sha256,
             'xml': artifact.xml, 'manifest': artifact.manifest, 'jar': validation.jar_sha256, 'u': caller})
        if job_id is None:
            raise HTTPException(409, 'This connection/version already has a prepared publication; reconcile its existing intent.')
        return await _result(db, await _job(db, tenant, job_id), False)


async def publication_status(db, tenant, caller, job_id):
    await _ready(db)
    job = await _job(db, tenant, job_id)
    scope = InboxScope(str(tenant), str(job['connection_id']), job['project_id'])
    await _authority(db, scope, caller, job)
    return await _result(db, job, True)


async def _current(db, job, runtime, *, lock=False):
    policy = runtime.policy(job['tenant_id'], job['policy_id'])
    if (policy.fingerprint() != job['policy_sha256'] or runtime.validator.jar_sha256 != job['validator_sha256']):
        raise HTTPException(409, 'Export policy or validator changed; reconcile the prepared publication.')
    artifact = PublicationArtifact(bytes(job['artifact_xml']), bytes(job['artifact_manifest']))
    try:
        verify_artifact(artifact)
    except ArtifactError:
        raise HTTPException(409, 'Prepared artifact integrity check failed.') from None
    source = await _source(db, job['tenant_id'], job['schema_version_id'], lock=lock)
    manifest = json.loads(artifact.manifest)
    if (_snapshot_hash(source.field_snapshot) != job['snapshot_sha256']
            or hashlib.sha256(artifact.xml).hexdigest() != job['xml_sha256']
            or manifest['source_snapshot_sha256'] != job['snapshot_sha256']
            or manifest['policy_reference_sha256'] != hashlib.sha256(policy.policy_reference.encode()).hexdigest()
            or manifest['field_keys'] != sorted(policy.allowed_field_keys)
            or manifest['publication'] != {'tenant_id': str(source.tenant_id), 'schema_id': source.schema_id,
                'version_id': source.version_id, 'version_number': source.version_number}
            or job['form_id'] != publication_form_id(source.tenant_id, source.schema_id)
            or job['form_version'] != str(source.version_number)):
        raise HTTPException(409, 'Prepared publication source changed; reconcile before publishing.')
    return artifact


async def _register(db, job, artifact):
    key = {name: job[name] for name in ('tenant_id', 'connection_id', 'project_id', 'form_id', 'form_version')}
    where = ' AND '.join(f'{name}=:{name}' for name in key)
    await db.execute(text('''INSERT INTO fc_inbox.publications
        (tenant_id,connection_id,project_id,form_id,form_version,schema_version_id,xml_sha256)
        VALUES (:tenant_id,:connection_id,:project_id,:form_id,:form_version,:v,:hash) ON CONFLICT DO NOTHING'''),
        key | {'v': job['schema_version_id'], 'hash': job['xml_sha256']})
    row = (await db.execute(text('SELECT schema_version_id,xml_sha256 FROM fc_inbox.publications WHERE ' + where), key)).mappings().one()
    if row['schema_version_id'] != job['schema_version_id'] or row['xml_sha256'] != job['xml_sha256']:
        raise HTTPException(409, 'Existing publication mapping differs; reconcile without replacing it.')
    await db.execute(text('''INSERT INTO fc_inbox.publication_artifacts
        (tenant_id,connection_id,project_id,form_id,form_version,artifact_xml,artifact_manifest)
        VALUES (:tenant_id,:connection_id,:project_id,:form_id,:form_version,:xml,:manifest) ON CONFLICT DO NOTHING'''),
        key | {'xml': artifact.xml, 'manifest': artifact.manifest})
    stored = (await db.execute(text('SELECT artifact_xml,artifact_manifest FROM fc_inbox.publication_artifacts WHERE ' + where), key)).mappings().one()
    if bytes(stored['artifact_xml']) != artifact.xml or bytes(stored['artifact_manifest']) != artifact.manifest:
        raise HTTPException(409, 'Existing exact artifact differs; reconcile without replacing it.')


async def publish_prepared(db, tenant, caller, job_id, connections, runtime):
    await _ready(db)
    job = await _job(db, tenant, job_id)
    scope = InboxScope(str(tenant), str(job['connection_id']), job['project_id'])
    await _authority(db, scope, caller, job)
    if (await _result(db, job, True))['status'] == 'CONFIRMED':
        return await _result(db, job, True)
    artifact = await _current(db, job, runtime)
    validation = await _validate(runtime, artifact)
    await _authority(db, scope, caller, job)
    await _current(db, job, runtime)
    try:
        async with await connections.adapter(db, tenant, job['connection_id']) as adapter:
            receipt = await adapter.ensure_published(artifact, validation)
            origin = adapter.config.base_url.rstrip('/')
    except PublicationConflict:
        raise HTTPException(409, 'Central publication differs; the prepared intent remains for reconciliation.') from None
    except CentralError:
        raise HTTPException(503, 'Central outcome is unconfirmed; retry this prepared publication to reconcile.') from None
    async with db.begin_nested():
        # No provider/validator I/O under row locks. Serialize immutable intent
        # confirmation without granting UPDATE merely to use FOR UPDATE.
        await require_active_connection(db, scope, origin)
        await _current(db, job, runtime, lock=True)
        await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:k,0))'),
                         {'k': f'if-confirm:{tenant}:{job_id}'})
        job = await _job(db, tenant, job_id)
        await _authority(db, scope, caller, job)
        if (await _result(db, job, True))['status'] == 'CONFIRMED':
            return await _result(db, job, True)
        await _register(db, job, artifact)
        await db.execute(text('''INSERT INTO fc_inbox.publication_confirmations
            (tenant_id,job_id,confirmed_by,source_reused) VALUES (:t,:i,:u,:reused)'''),
            {'t': tenant, 'i': job_id, 'u': caller, 'reused': receipt.reused})
        return await _result(db, job, False)
