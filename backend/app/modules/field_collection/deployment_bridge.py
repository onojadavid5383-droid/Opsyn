"""Assigned position receipts -> existing submission/evidence/review services.

No routes or DDL registration. Caller owns the outer database transaction;
savepoints keep a failed dispatch atomic without committing unrelated work.
"""
from __future__ import annotations

import hashlib
import json
import math
from types import SimpleNamespace
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import text

from .artifact import PublicationArtifact, verify_artifact
from .central import CentralAdapter, CentralError
from .compiler import publication_form_id
from .position import geopoint
from .media_guard import inspect, neutral_name
from .receipts import InboxScope


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def _snapshot_hash(fields: list) -> str:
    return hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()


async def _actor(db, scope: InboxScope, actor_id, feature: str):
    from app.modules.approval.service import can
    scope.validate()
    current = await db.scalar(text("SELECT NULLIF(current_setting('app.tenant_id',true),'')"))
    if current != scope.tenant_id:
        raise _error(403, 'A matching authenticated tenant context is required.')
    row = (await db.execute(text('''
        SELECT u.id,u.username,u.role_id,u.is_active,r.level,r.name,sp.department_id
        FROM users u JOIN roles r ON r.id=u.role_id LEFT JOIN staff_profiles sp ON sp.user_id=u.id
        WHERE u.id=:u AND u.tenant_id=:t AND NOT u.is_deleted
    '''), {'u': actor_id, 't': UUID(scope.tenant_id)})).mappings().first()
    if row is None or not row['is_active']:
        raise _error(403, 'An active staff account in this tenant is required.')
    caller = SimpleNamespace(id=row['id'], username=row['username'], role_id=row['role_id'],
                             tenant_id=UUID(scope.tenant_id), role=SimpleNamespace(level=row['level'], name=row['name']),
                             staff_profile=SimpleNamespace(department_id=row['department_id']) if row['department_id'] else None)
    if not await can(db, caller, feature):
        raise _error(403, 'The required deployment capability is not granted.')
    return caller


async def _version(db, tenant, version_id):
    row = (await db.execute(text('''
        SELECT v.field_snapshot,v.schema_id,v.version_number,v.published_at,s.status,s.is_deleted
        FROM form_schema_versions v JOIN form_schemas s ON s.id=v.schema_id AND s.tenant_id=v.tenant_id
        WHERE v.id=:v AND v.tenant_id=:t
    '''), {'v': version_id, 't': tenant})).mappings().first()
    if row is None or row['published_at'] is None or row['is_deleted'] or row['status'] != 'published':
        raise _error(409, 'An available published form version is required.')
    return row


def _central_scope(central: CentralAdapter, scope: InboxScope, origin: str | None = None):
    cfg = central.config
    if (cfg.tenant_id != scope.tenant_id or cfg.project_id != scope.project_id
            or cfg.connection_id != scope.connection_id
            or (origin is not None and cfg.base_url.rstrip('/') != origin)):
        raise _error(403, 'The source client must match the registered tenant connection/project.')


async def register_position_work_item(db, scope: InboxScope, caller_id, artifact: PublicationArtifact,
                                      central: CentralAdapter, *, design_id, target_id, assigned_user_id,
                                      reviewer_user_id, central_actor_id: int, max_accuracy_m: float,
                                      position_field='position', code_field='box_id') -> str:
    from app.modules.design.service import load_design
    from app.modules.deployment.service import item_package
    verify_artifact(artifact)
    _central_scope(central, scope)
    await _actor(db, scope, caller_id, 'deployment.update')
    await _actor(db, scope, assigned_user_id, 'asbuilt.capture')
    await _actor(db, scope, reviewer_user_id, 'deployment.update')
    if assigned_user_id == reviewer_user_id:
        raise _error(422, 'Capture and receipt review must be assigned to different staff.')
    if (type(central_actor_id) is not int or central_actor_id < 1 or type(max_accuracy_m) not in (int, float)
            or not math.isfinite(max_accuracy_m) or max_accuracy_m <= 0):
        raise _error(422, 'Explicit collector and GPS accuracy policies are required.')
    manifest = json.loads(artifact.manifest)
    pub = manifest['publication']
    if pub['tenant_id'] != scope.tenant_id:
        raise _error(403, 'Form tenant does not match the assignment.')
    version = await _version(db, UUID(scope.tenant_id), UUID(pub['version_id']))
    snapshot_hash = _snapshot_hash(version['field_snapshot'])
    if (snapshot_hash != manifest['source_snapshot_sha256'] or str(version['schema_id']) != pub['schema_id']
            or version['version_number'] != pub['version_number']):
        raise _error(409, 'Published form provenance does not match the export.')
    kinds = {f['field_key']: f['field_type'] for f in version['field_snapshot']}
    if kinds.get(position_field) != 'coordinates' or kinds.get(code_field) not in ('string', 'text'):
        raise _error(422, 'Position mapping requires coordinate and asset-code fields.')
    design = await load_design(db, UUID(scope.tenant_id), str(design_id))
    # GIS lifecycle chunk 4.5 (DC-8): a design can be built as several packages (0130). The work item belongs to the
    # package the assigned asset was released in, which must be in construction. Design row first (the lock order
    # of every field mutation), then the asset.
    await db.execute(text('SELECT id FROM designs WHERE tenant_id=:t AND id=:d FOR UPDATE'),
                     {'t': UUID(scope.tenant_id), 'd': design.id})
    asset = (await db.execute(text('''SELECT updated_at, deployment_id, asset_code FROM net_assets
        WHERE id=:a AND tenant_id=:t AND design_id=:d AND deleted_at IS NULL FOR UPDATE'''),
        {'a': target_id, 't': UUID(scope.tenant_id), 'd': design.id})).first()
    if asset is None:
        raise _error(404, 'The assigned asset is not in this deployment.')
    package = await item_package(db, design, asset.deployment_id, asset.asset_code)
    item_id = uuid4()
    await db.execute(text('''INSERT INTO fc_inbox.work_items
        (id,tenant_id,connection_id,project_id,form_id,form_version,schema_version_id,design_id,deployment_id,
         target_id,assigned_user_id,reviewer_user_id,central_origin,central_actor_id,position_field,code_field,
         max_accuracy_m,snapshot_sha256,base_updated_at)
        VALUES (:i,:t,:c,:p,:f,:v,:s,:d,:dep,:target,:assigned,:reviewer,:origin,:actor,:position,:code,:accuracy,:hash,:base)
    '''), {'i': item_id, 't': UUID(scope.tenant_id), 'c': UUID(scope.connection_id), 'p': scope.project_id,
           'f': publication_form_id(pub['tenant_id'], pub['schema_id']), 'v': str(pub['version_number']),
           's': UUID(pub['version_id']), 'd': design.id, 'dep': package.id, 'target': target_id,
           'assigned': assigned_user_id, 'reviewer': reviewer_user_id, 'origin': central.config.base_url.rstrip('/'),
           'actor': central_actor_id, 'position': position_field, 'code': code_field, 'accuracy': max_accuracy_m,
           'hash': snapshot_hash, 'base': asset.updated_at})
    return str(item_id)


async def _bound(db, scope, work_item_id, receipt_id, *, lock=False, require_ready=True):
    item = (await db.execute(text('''SELECT * FROM fc_inbox.work_items WHERE tenant_id=:t AND id=:i
        AND connection_id=:c AND project_id=:p''' + (' FOR UPDATE' if lock else '')),
        {'t': UUID(scope.tenant_id), 'i': UUID(str(work_item_id)), 'c': UUID(scope.connection_id), 'p': scope.project_id})).mappings().first()
    receipt = (await db.execute(text('''SELECT * FROM fc_inbox.receipts WHERE tenant_id=:t AND id=:r
        AND connection_id=:c AND project_id=:p''' + (' FOR UPDATE' if lock else '')),
        {'t': UUID(scope.tenant_id), 'r': UUID(str(receipt_id)), 'c': UUID(scope.connection_id), 'p': scope.project_id})).mappings().first()
    if item is None or receipt is None:
        raise _error(404, 'Work item or receipt not found in this source scope.')
    if (not item['active'] or (require_ready and (receipt['status'] != 'RECEIVED' or receipt['issues']))
            or item['form_id'] != receipt['form_id'] or item['form_version'] != receipt['form_version']):
        raise _error(409, 'An active work item and complete, conflict-free matching receipt are required.')
    return item, receipt


async def forward_position(db, scope: InboxScope, caller_id, work_item_id, receipt_id, central: CentralAdapter) -> dict:
    from app.modules.design.service import load_design
    from app.modules.deployment import submissions, quality
    from app.modules.deployment.service import _require_open
    from app.modules.form_builder.validation_engine import validate, ValidationContext
    actor = await _actor(db, scope, caller_id, 'asbuilt.capture')
    item, _ = await _bound(db, scope, work_item_id, receipt_id)
    _central_scope(central, scope, item['central_origin'])
    if item['assigned_user_id'] != actor.id:
        raise _error(403, 'This capture work item is assigned to another staff member.')
    try:
        if not await central.collector_active(item['central_actor_id']):
            raise _error(403, 'The bound source collector is no longer active.')
    except CentralError:
        raise _error(503, 'Current source authority could not be verified; retry without forwarding.') from None
    async with db.begin_nested():
        # _require_open serializes all field mutations on the design. Take that
        # same lock before work-item/receipt locks, including duplicate replay.
        # Do not require an open package until after resolving an existing link.
        await db.execute(text('SELECT id FROM designs WHERE tenant_id=:t AND id=:d FOR UPDATE'),
                         {'t': UUID(scope.tenant_id), 'd': item['design_id']})
        if await db.scalar(text("SELECT to_regclass('fc_inbox.connections') IS NOT NULL")):
            from .connections import require_active_connection
            await require_active_connection(db, scope, item['central_origin'])
        item, receipt = await _bound(db, scope, work_item_id, receipt_id, lock=True)
        from .intake import require_receipt_assignment
        await require_receipt_assignment(db, item, receipt['id'])
        actor = await _actor(db, scope, caller_id, 'asbuilt.capture')
        if item['assigned_user_id'] != actor.id:
            raise _error(403, 'The capture assignment changed.')
        identity = f'{scope.tenant_id}:{scope.connection_id}:{scope.project_id}:{receipt["form_id"]}:{receipt["instance_id"]}'
        await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'), {'key': identity})
        prior = (await db.execute(text('''SELECT * FROM fc_inbox.dispatches WHERE tenant_id=:t AND receipt_id=:r'''),
            {'t': UUID(scope.tenant_id), 'r': receipt['id']})).mappings().first()
        if prior:
            if prior['work_item_id'] != item['id']:
                raise _error(409, 'This receipt was already assigned to a different work item.')
            return {'submission_id': str(prior['submission_id']), 'duplicate': True}
        design = await load_design(db, UUID(scope.tenant_id), str(item['design_id']))
        # the work item's own package, which must still be in construction (several per design since 0130)
        package = await _require_open(db, design, package_id=item['deployment_id'])
        if package.id != item['deployment_id']:
            raise _error(409, 'The construction package changed.')
        active = await db.scalar(text('''SELECT 1 FROM fc_inbox.dispatches d
            JOIN fc_inbox.receipts r ON r.tenant_id=d.tenant_id AND r.id=d.receipt_id
            JOIN field_submissions s ON s.tenant_id=d.tenant_id AND s.id=d.submission_id
            WHERE r.tenant_id=:t AND r.connection_id=:c AND r.project_id=:p AND r.form_id=:f
              AND r.instance_id=:instance AND s.status <> 'REJECTED' LIMIT 1'''),
            {'t': UUID(scope.tenant_id), 'c': UUID(scope.connection_id), 'p': scope.project_id,
             'f': receipt['form_id'], 'instance': receipt['instance_id']})
        if active:
            raise _error(409, 'A prior revision is pending or accepted; use the existing correction/review process.')
        asset = (await db.execute(text('''SELECT asset_code,updated_at,deployment_id FROM net_assets
            WHERE id=:a AND tenant_id=:t AND design_id=:d AND deleted_at IS NULL FOR UPDATE'''),
            {'a': item['target_id'], 't': UUID(scope.tenant_id), 'd': design.id})).mappings().first()
        if (asset is None or asset['updated_at'] != item['base_updated_at']
                or asset['deployment_id'] != item['deployment_id']):
            raise _error(409, 'The target changed since this work item was issued; reconcile before forwarding.')
        observed = (await db.execute(text('''SELECT reported_values,source_metadata FROM fc_inbox.observations
            WHERE tenant_id=:t AND receipt_id=:r AND xml_sha256=:hash ORDER BY created_at DESC,id DESC LIMIT 1'''),
            {'t': UUID(scope.tenant_id), 'r': receipt['id'], 'hash': receipt['original_xml_sha256']})).mappings().one()
        metadata = observed['source_metadata']
        submitter = metadata.get('currentVersion', {}).get('submitterId', metadata.get('submitterId'))
        if type(submitter) is not int or submitter != item['central_actor_id']:
            raise _error(403, 'Source submitter does not match the assigned collector.')
        fields = await _version(db, UUID(scope.tenant_id), item['schema_version_id'])
        if _snapshot_hash(fields['field_snapshot']) != item['snapshot_sha256']:
            raise _error(409, 'The published snapshot changed.')
        values = dict(observed['reported_values'])
        if values.get(item['code_field']) != asset['asset_code']:
            raise _error(422, 'The reported box code does not match the assigned asset.')
        try:
            geometry = geopoint(values.get(item['position_field']), item['max_accuracy_m'])
        except ValueError as error:
            raise _error(422, str(error)) from None
        values[item['position_field']] = {'lat': geometry['coordinates'][1], 'lng': geometry['coordinates'][0]}
        for field in fields['field_snapshot']:
            if field['field_type'] == 'multiselect' and isinstance(values.get(field['field_key']), str):
                values[field['field_key']] = values[field['field_key']].split()
        validated = validate(fields['field_snapshot'], values,
                             ValidationContext(scope.tenant_id, actor.role.name.lower()))
        if not validated.is_valid:
            raise _error(422, 'Published form validation failed: ' + ', '.join(e.error_code for e in validated.errors))
        op_id = 'if:' + hashlib.sha256(f'{scope.tenant_id}:{receipt["id"]}'.encode()).hexdigest()
        submission = await submissions.submit(db, UUID(scope.tenant_id), actor, design, 'ASSET_POSITION',
                                               item['target_id'], {'geometry': geometry}, op_id,
                                               note=f'Field receipt {receipt["id"]}')
        media = (await db.execute(text('''SELECT DISTINCT ON (m.name) m.name,m.media_type,m.content,m.content_sha256
            FROM fc_inbox.media m JOIN fc_inbox.observations o ON o.tenant_id=m.tenant_id AND o.id=m.observation_id
            WHERE o.tenant_id=:t AND o.receipt_id=:r AND o.xml_sha256=:hash AND m.content IS NOT NULL
            ORDER BY m.name,o.created_at DESC'''),
            {'t': UUID(scope.tenant_id), 'r': receipt['id'], 'hash': receipt['original_xml_sha256']})).mappings().all()
        if {m['name'] for m in media} != set(receipt['expected_media']):
            raise _error(409, 'Receipt evidence is incomplete or inconsistent.')
        for media_item in media:
            # Defence in depth (the receipt guard already blocks these): the bytes decide the type, and the collector's
            # filename/content type are never handed to the deployment evidence store or a reviewer's download.
            content = bytes(media_item['content'])
            verdict = inspect(content, image_only=False)
            if not verdict.allowed:
                raise _error(422, 'Evidence attachment was quarantined: ' + verdict.reason + '.')
            evidence = await quality.declare_evidence(db, UUID(scope.tenant_id), actor, design, 'asset', item['target_id'],
                neutral_name(content, verdict.mime), verdict.mime, len(content), media_item['content_sha256'])
            await quality.upload_evidence(db, UUID(scope.tenant_id), design, evidence['id'], bytes(media_item['content']))
        await db.execute(text('''INSERT INTO fc_inbox.dispatches
            (tenant_id,receipt_id,work_item_id,submission_id,forwarded_by) VALUES (:t,:r,:w,:s,:u)'''),
            {'t': UUID(scope.tenant_id), 'r': receipt['id'], 'w': item['id'], 's': UUID(submission['id']), 'u': actor.id})
        return {'submission_id': submission['id'], 'duplicate': False}


async def review_position(db, scope: InboxScope, caller_id, work_item_id, receipt_id, decision: str, note: str | None = None):
    """Apply receipt/assignment guard, then delegate to the existing review engine."""
    from app.modules.design.service import load_design
    from app.modules.deployment import submissions
    from app.modules.design.audit import set_actor
    if decision not in ('ACCEPT', 'REJECT'):
        raise _error(422, 'Decision must be ACCEPT or REJECT.')
    actor = await _actor(db, scope, caller_id, 'deployment.update')
    async with db.begin_nested():
        link = (await db.execute(text('SELECT * FROM fc_inbox.dispatches WHERE tenant_id=:t AND receipt_id=:r AND work_item_id=:w'),
            {'t': UUID(scope.tenant_id), 'r': UUID(str(receipt_id)), 'w': UUID(str(work_item_id))})).mappings().first()
        if link is None:
            raise _error(409, 'The receipt has not been forwarded.')
        item, _ = await _bound(db, scope, work_item_id, receipt_id, require_ready=decision == 'ACCEPT')
        # The generic accept service first locks the design in _require_open,
        # then the submission. Match both locks before work-item/receipt locks.
        await db.execute(text('SELECT id FROM designs WHERE tenant_id=:t AND id=:d FOR UPDATE'),
                         {'t': UUID(scope.tenant_id), 'd': item['design_id']})
        await db.execute(text('SELECT id FROM field_submissions WHERE tenant_id=:t AND id=:s FOR UPDATE'),
                         {'t': UUID(scope.tenant_id), 's': link['submission_id']})
        item, receipt = await _bound(db, scope, work_item_id, receipt_id, lock=True, require_ready=decision == 'ACCEPT')
        if item['reviewer_user_id'] != actor.id or item['assigned_user_id'] == actor.id:
            raise _error(403, 'This review requires its separately assigned reviewer.')
        await set_actor(db, actor)
        design = await load_design(db, UUID(scope.tenant_id), str(item['design_id']))
        method = submissions.accept if decision == 'ACCEPT' else submissions.reject
        return await method(db, UUID(scope.tenant_id), actor, design, str(link['submission_id']), note)
