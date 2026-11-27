"""Assigned, on-demand Central intake. No polling or automatic approval."""
from __future__ import annotations

import hashlib
import json
from uuid import UUID

import asyncpg
from fastapi import HTTPException
from sqlalchemy import text

from .artifact import ArtifactError, PublicationArtifact, verify_artifact
from .central import CentralError
from .connections import require_active_connection
from .deployment_bridge import _actor, _snapshot_hash, _version
from .intake_values import matches_assignment
from .reissue import previous_references
from .receipts import ReceiptError, prepare_receipt, source_id


async def require_intake_schema(db):
    ready = await db.scalar(text('''SELECT to_regclass('fc_inbox.publication_artifacts') IS NOT NULL
        AND to_regclass('fc_inbox.intake_bindings') IS NOT NULL AND to_regclass('fc_inbox.work_receipts') IS NOT NULL'''))
    if not ready:
        raise HTTPException(503, 'Assigned intake schema must be installed first.')


async def _item(db, scope, work_id, *, lock=False):
    row = (await db.execute(text('''SELECT * FROM fc_inbox.work_items WHERE tenant_id=:t AND id=:w
        AND connection_id=:c AND project_id=:p''' + (' FOR UPDATE' if lock else '')),
        {'t': UUID(scope.tenant_id), 'w': UUID(str(work_id)), 'c': UUID(scope.connection_id), 'p': scope.project_id})).mappings().first()
    if row is None:
        raise HTTPException(404, 'Assigned collection work item not found.')
    if not row['active']:
        raise HTTPException(409, 'This collection work item is inactive.')
    return row


async def _artifact(db, item):
    row = (await db.execute(text('''SELECT a.artifact_xml,a.artifact_manifest,p.xml_sha256,p.schema_version_id
        FROM fc_inbox.publication_artifacts a JOIN fc_inbox.publications p USING
            (tenant_id,connection_id,project_id,form_id,form_version)
        WHERE a.tenant_id=:t AND a.connection_id=:c AND a.project_id=:p AND a.form_id=:f AND a.form_version=:v'''),
        {'t': item['tenant_id'], 'c': item['connection_id'], 'p': item['project_id'],
         'f': item['form_id'], 'v': item['form_version']})).mappings().first()
    if row is None:
        raise HTTPException(409, 'The exact published collection artifact must be registered first.')
    artifact = PublicationArtifact(bytes(row['artifact_xml']), bytes(row['artifact_manifest']))
    try:
        verify_artifact(artifact)
    except ArtifactError:
        raise HTTPException(409, 'Stored collection artifact integrity check failed.') from None
    manifest = json.loads(artifact.manifest)
    version = await _version(db, item['tenant_id'], item['schema_version_id'])
    if (hashlib.sha256(artifact.xml).hexdigest() != row['xml_sha256']
            or row['schema_version_id'] != item['schema_version_id']
            or manifest['publication']['version_id'] != str(item['schema_version_id'])
            or manifest['source_snapshot_sha256'] != item['snapshot_sha256']
            or _snapshot_hash(version['field_snapshot']) != item['snapshot_sha256']):
        raise HTTPException(409, 'Published collection provenance changed; reconcile before intake.')
    return artifact, version['field_snapshot']


async def bind_intake(db, scope, caller_id, work_id, reference_field):
    await _actor(db, scope, caller_id, 'deployment.update')
    await require_intake_schema(db)
    item = await _item(db, scope, work_id)
    if item['reviewer_user_id'] != caller_id:
        raise HTTPException(403, 'Only the assigned reviewer may configure intake for this work item.')
    async with db.begin_nested():
        await db.execute(text('SELECT id FROM designs WHERE tenant_id=:t AND id=:d FOR UPDATE'),
                         {'t': item['tenant_id'], 'd': item['design_id']})
        item = await _item(db, scope, work_id, lock=True)
        _, fields = await _artifact(db, item)
        return await _store_binding(db, item, fields, reference_field, caller_id)


async def _store_binding(db, item, fields, reference_field, caller_id):
    """Internal primitive: caller must authorize configuration and own the design lock."""
    field = next((field for field in fields if field['field_key'] == reference_field), None)
    if (field is None or field['field_type'] not in ('string', 'text') or field.get('is_required') is not True
            or reference_field in (item['code_field'], item['position_field'])):
        raise HTTPException(422, 'Intake requires a distinct required text field containing the work-item UUID.')
    await db.execute(text('''INSERT INTO fc_inbox.intake_bindings (tenant_id,work_item_id,reference_field,created_by)
        VALUES (:t,:w,:f,:u) ON CONFLICT DO NOTHING'''),
        {'t': item['tenant_id'], 'w': item['id'], 'f': reference_field, 'u': caller_id})
    row = (await db.execute(text('''SELECT work_item_id,reference_field,created_at FROM fc_inbox.intake_bindings
        WHERE tenant_id=:t AND work_item_id=:w'''), {'t': item['tenant_id'], 'w': item['id']})).mappings().one()
    if row['reference_field'] != reference_field:
        raise HTTPException(409, 'The intake binding is immutable; issue new work to change it.')
    return dict(row)


async def _binding(db, item):
    field = await db.scalar(text('''SELECT reference_field FROM fc_inbox.intake_bindings
        WHERE tenant_id=:t AND work_item_id=:w'''), {'t': item['tenant_id'], 'w': item['id']})
    if field is None:
        raise HTTPException(409, 'Configure the published work-item reference before intake.')
    return field


async def link_receipt(db, item, receipt_id, caller_id):
    await db.execute(text('SELECT id FROM fc_inbox.receipts WHERE tenant_id=:t AND id=:r FOR UPDATE'),
                     {'t': item['tenant_id'], 'r': UUID(receipt_id)})
    dispatched = await db.scalar(text('SELECT work_item_id FROM fc_inbox.dispatches WHERE tenant_id=:t AND receipt_id=:r'),
                                 {'t': item['tenant_id'], 'r': UUID(receipt_id)})
    if dispatched is not None and dispatched != item['id']:
        raise HTTPException(409, 'This receipt was already dispatched to different work; reconcile its history.')
    await db.execute(text('''INSERT INTO fc_inbox.work_receipts (tenant_id,work_item_id,receipt_id,captured_by)
        VALUES (:t,:w,:r,:u) ON CONFLICT DO NOTHING'''),
        {'t': item['tenant_id'], 'w': item['id'], 'r': UUID(receipt_id), 'u': caller_id})
    bound = await db.scalar(text('SELECT work_item_id FROM fc_inbox.work_receipts WHERE tenant_id=:t AND receipt_id=:r'),
                            {'t': item['tenant_id'], 'r': UUID(receipt_id)})
    if bound != item['id']:
        raise HTTPException(409, 'This receipt is already bound to different work.')


async def capture_assigned(db, scope, caller_id, work_id, instance_id, runtime, inbox):
    from app.modules.design.service import load_design
    from app.modules.deployment.service import _require_open
    source_id(instance_id)
    await _actor(db, scope, caller_id, 'asbuilt.capture')
    await require_intake_schema(db)
    item = await _item(db, scope, work_id)
    if item['assigned_user_id'] != caller_id:
        raise HTTPException(403, 'This intake work is assigned to another capturer.')
    reference_field = await _binding(db, item)
    artifact, _ = await _artifact(db, item)
    try:
        await inbox.require_restricted_pool()
    except ReceiptError:
        raise HTTPException(503, 'Evidence inbox requires a restricted database connection.') from None
    try:
        async with await runtime.adapter(db, item['tenant_id'], item['connection_id']) as adapter:
            snapshot = await adapter.capture_submission(artifact, instance_id)
            if not await adapter.collector_active(item['central_actor_id']):
                raise HTTPException(403, 'The assigned source collector is no longer active.')
    except CentralError:
        raise HTTPException(503, 'Collection source could not be captured; no intake acknowledgement was issued.') from None
    try:
        prepared = prepare_receipt(artifact, scope, snapshot)
    except ReceiptError:
        raise HTTPException(422, 'Source evidence does not meet the bounded intake contract.') from None
    async with db.begin_nested():
        # No provider I/O after taking the existing field-mutation serializer.
        design = await load_design(db, item['tenant_id'], str(item['design_id']))
        package = await _require_open(db, design, package_id=item['deployment_id'])  # its own package (0130)
        await require_active_connection(db, scope, item['central_origin'])
        item = await _item(db, scope, work_id, lock=True)
        await _actor(db, scope, caller_id, 'asbuilt.capture')
        if item['assigned_user_id'] != caller_id or item['deployment_id'] != package.id:
            raise HTTPException(409, 'Collection assignment or construction package changed.')
        current_artifact, _ = await _artifact(db, item)
        if current_artifact != artifact or await _binding(db, item) != reference_field:
            raise HTTPException(409, 'Collection provenance changed during transfer.')
        asset = (await db.execute(text('''SELECT asset_code,deployment_id FROM net_assets WHERE tenant_id=:t AND id=:a
            AND design_id=:d AND deleted_at IS NULL FOR SHARE'''),
            {'t': item['tenant_id'], 'a': item['target_id'], 'd': item['design_id']})).mappings().first()
        if asset is None or asset['deployment_id'] != item['deployment_id']:
            raise HTTPException(409, 'The assigned target moved from its collection package; reconcile before intake.')
        if not matches_assignment(prepared, actor_id=item['central_actor_id'], reference_field=reference_field,
                                  work_item_id=str(item['id']), code_field=item['code_field'], asset_code=asset['asset_code'],
                                  previous_references=await previous_references(db, item)):
            raise HTTPException(403, 'Source evidence does not match this work-item reference, collector and box.')
        try:
            result = await inbox.capture(scope, artifact, snapshot)
        except (ReceiptError, asyncpg.PostgresError):
            raise HTTPException(503, 'Evidence could not be retained; retry without acknowledging intake.') from None
        # Raw evidence is independently durable before linking. A later request
        # failure leaves recoverable raw evidence, not a successful API response.
        await link_receipt(db, item, result.receipt_id, caller_id)
        return {'receipt_id': result.receipt_id, 'revision_id': snapshot.revision_id,
                'status': result.status, 'duplicate': result.duplicate}


async def require_receipt_assignment(db, item, receipt_id):
    if not await db.scalar(text("SELECT to_regclass('fc_inbox.work_receipts') IS NOT NULL")):
        return
    bound = await db.scalar(text('SELECT work_item_id FROM fc_inbox.work_receipts WHERE tenant_id=:t AND receipt_id=:r'),
                            {'t': item['tenant_id'], 'r': receipt_id})
    configured = await db.scalar(text('SELECT 1 FROM fc_inbox.intake_bindings WHERE tenant_id=:t AND work_item_id=:w'),
                                 {'t': item['tenant_id'], 'w': item['id']})
    if (bound is not None and bound != item['id']) or (configured and bound is None):
        raise HTTPException(409, 'This receipt must be captured and bound to the configured work item before forwarding.')


async def receipt_status(db, tenant_id, work_id, after, limit):
    sources = 'SELECT receipt_id FROM fc_inbox.dispatches WHERE tenant_id=:t AND work_item_id=:w'
    if await db.scalar(text("SELECT to_regclass('fc_inbox.work_receipts') IS NOT NULL")):
        sources += ' UNION SELECT receipt_id FROM fc_inbox.work_receipts WHERE tenant_id=:t AND work_item_id=:w'
    rows = (await db.execute(text(f'''SELECT r.id,r.instance_id,r.revision_id,r.created_at,r.status,r.issues,d.submission_id,s.status AS review_status
        FROM ({sources}) assigned JOIN fc_inbox.receipts r ON r.id=assigned.receipt_id AND r.tenant_id=:t
        LEFT JOIN fc_inbox.dispatches d ON d.tenant_id=r.tenant_id AND d.receipt_id=r.id AND d.work_item_id=:w
        LEFT JOIN field_submissions s ON s.tenant_id=d.tenant_id AND s.id=d.submission_id
        WHERE CAST(:after AS uuid) IS NULL OR r.id>CAST(:after AS uuid) ORDER BY r.id LIMIT :n'''),
        {'t': tenant_id, 'w': work_id, 'after': after, 'n': limit + 1})).mappings().all()
    return {'success': True, 'data': [dict(row) for row in rows[:limit]], 'has_more': len(rows) > limit}
