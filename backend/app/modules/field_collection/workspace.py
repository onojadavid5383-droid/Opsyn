"""Descriptive, assignment-scoped UI data; mutation services remain authoritative."""
from fastapi import HTTPException
from sqlalchemy import text

from app.modules.approval.service import can

from .api_contracts import PUBLIC_WORK


async def workspace_items(db, caller, items, *, capture=None, review=None):
    if not items:
        return []
    if capture is None:
        capture = await can(db, caller, 'asbuilt.capture')
    if review is None:
        review = await can(db, caller, 'deployment.update')
    labels = (await db.execute(text('''SELECT w.id,d.name AS design_name,a.asset_code AS target_code,
        c.active AS transfer_active,
        EXISTS(SELECT 1 FROM fc_inbox.intake_bindings b
            WHERE b.tenant_id=w.tenant_id AND b.work_item_id=w.id) AS intake_configured
        FROM fc_inbox.work_items w
        JOIN designs d ON d.tenant_id=w.tenant_id AND d.id=w.design_id
        JOIN net_assets a ON a.tenant_id=w.tenant_id AND a.id=w.target_id
        JOIN fc_inbox.connections c ON c.tenant_id=w.tenant_id AND c.id=w.connection_id
        WHERE w.tenant_id=:t AND w.id=ANY(CAST(:ids AS uuid[]))'''),
        {'t': caller.tenant_id, 'ids': [item['id'] for item in items]})).mappings().all()
    by_id = {row['id']: row for row in labels}
    result = []
    for item in items:
        label = by_id.get(item['id'])
        # Never return a partial label from a different/missing tenant domain.
        if label is None:
            continue
        assigned = item['assigned_user_id'] == caller.id
        reviewer = item['reviewer_user_id'] == caller.id and not assigned
        actions = []
        if capture and assigned and item['active'] and label['transfer_active']:
            if label['intake_configured']:
                actions.append('capture')
            actions.append('forward')
        if review and reviewer:
            actions.append('review')
        result.append({**{key: item[key] for key in PUBLIC_WORK.split(',')},
            'design_name': label['design_name'], 'target_code': label['target_code'],
            'transfer_active': label['transfer_active'], 'intake_configured': label['intake_configured'],
            'available_actions': actions})
    return result


async def workspace_receipt(db, item, receipt_id):
    row = (await db.execute(text('''SELECT r.id,r.instance_id,r.revision_id,r.status,r.issues,
        r.expected_media,r.created_at,d.submission_id,s.status AS review_status,
        s.payload->'geometry' AS reported_position,ST_AsGeoJSON(a.geom)::json AS current_position,
        (SELECT o.reported_values->>b.reference_field FROM fc_inbox.observations o
            JOIN fc_inbox.intake_bindings b ON b.tenant_id=o.tenant_id AND b.work_item_id=:w
            WHERE o.tenant_id=r.tenant_id AND o.receipt_id=r.id AND o.xml_sha256=r.original_xml_sha256
            ORDER BY o.created_at DESC,o.id DESC LIMIT 1) AS reported_reference
        FROM fc_inbox.receipts r
        JOIN net_assets a ON a.tenant_id=r.tenant_id AND a.id=:target
        LEFT JOIN fc_inbox.dispatches d ON d.tenant_id=r.tenant_id AND d.receipt_id=r.id AND d.work_item_id=:w
        LEFT JOIN field_submissions s ON s.tenant_id=d.tenant_id AND s.id=d.submission_id
        WHERE r.tenant_id=:t AND r.id=:r AND (
            EXISTS(SELECT 1 FROM fc_inbox.work_receipts l WHERE l.tenant_id=r.tenant_id AND l.receipt_id=r.id AND l.work_item_id=:w)
            OR d.work_item_id=:w)'''), {'t': item['tenant_id'], 'w': item['id'],
        'r': receipt_id, 'target': item['target_id']})).mappings().first()
    if row is None:
        raise HTTPException(404, 'Assigned field receipt not found.')
    media = (await db.execute(text('''SELECT DISTINCT ON (m.name) m.observation_id,m.name,
        octet_length(m.content) AS bytes,m.content_sha256
        FROM fc_inbox.receipts r JOIN fc_inbox.observations o ON o.tenant_id=r.tenant_id AND o.receipt_id=r.id
        JOIN fc_inbox.media m ON m.tenant_id=o.tenant_id AND m.observation_id=o.id
        WHERE r.tenant_id=:t AND r.id=:r AND o.xml_sha256=r.original_xml_sha256
          AND m.name=ANY(r.expected_media) AND m.content IS NOT NULL
        ORDER BY m.name,o.created_at DESC,o.id DESC'''), {'t': item['tenant_id'], 'r': receipt_id})).mappings().all()
    detail = dict(row)
    reported = detail.pop('reported_reference')
    # Filled before the collector's App User was replaced (reissue.py): the reviewer sees which assignment it named.
    detail['previous_assignment'] = reported if reported not in (None, str(item['id'])) else None
    return {**detail, 'media': [dict(value) for value in media]}


async def workspace_media(db, item, receipt_id, observation_id, name):
    # Verify receipt association even when a caller already knows an observation
    # UUID/name from another work item in the same tenant.
    await workspace_receipt(db, item, receipt_id)
    row = (await db.execute(text('''SELECT m.content FROM fc_inbox.media m
        JOIN fc_inbox.observations o ON o.tenant_id=m.tenant_id AND o.id=m.observation_id
        JOIN fc_inbox.receipts r ON r.tenant_id=o.tenant_id AND r.id=o.receipt_id
        WHERE m.tenant_id=:t AND r.id=:r AND m.observation_id=:o AND m.name=:name
          AND o.xml_sha256=r.original_xml_sha256 AND m.name=ANY(r.expected_media) AND m.content IS NOT NULL'''),
        {'t': item['tenant_id'], 'r': receipt_id, 'o': observation_id, 'name': name})).mappings().first()
    if row is None:
        raise HTTPException(404, 'Retained field attachment not found.')
    return bytes(row['content'])
