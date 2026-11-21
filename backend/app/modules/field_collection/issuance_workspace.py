"""Retained issuance metadata for current project coordinators; no evidence access."""
from fastapi import HTTPException
from sqlalchemy import text

from app.modules.approval.service import can

from .assignment_options import _coordinator
from .intake import require_intake_schema

SELECT_ISSUED='''SELECT w.id,w.connection_id,w.design_id,w.target_id,w.form_id,w.form_version,
    w.assigned_user_id,w.reviewer_user_id,w.active,i.issued_at,
    d.name AS design_name,a.asset_code AS target_code,x.package_number,x.status AS package_status,
    c.active AS transfer_active,collector.username AS collector_name,reviewer.username AS reviewer_name,
    (a.deployment_id IS DISTINCT FROM w.deployment_id OR a.updated_at IS DISTINCT FROM w.base_updated_at
        OR a.deleted_at IS NOT NULL) AS target_changed
    FROM fc_inbox.work_issuances i
    JOIN fc_inbox.work_items w ON w.tenant_id=i.tenant_id AND w.id=i.work_item_id
    JOIN designs d ON d.tenant_id=w.tenant_id AND d.id=w.design_id
    JOIN projects p ON p.tenant_id=d.tenant_id AND p.id=d.project_id
    JOIN net_assets a ON a.tenant_id=w.tenant_id AND a.id=w.target_id
    JOIN deployments x ON x.tenant_id=w.tenant_id AND x.id=w.deployment_id
    JOIN fc_inbox.connections c ON c.tenant_id=w.tenant_id AND c.id=w.connection_id
    JOIN users collector ON collector.tenant_id=w.tenant_id AND collector.id=w.assigned_user_id
    JOIN users reviewer ON reviewer.tenant_id=w.tenant_id AND reviewer.id=w.reviewer_user_id
'''


async def _decorate(db,caller,rows):
    capture=await can(db,caller,'asbuilt.capture')
    review=await can(db,caller,'deployment.update')
    return [{**dict(row),'can_open_work':(row['assigned_user_id']==caller.id and capture)
             or (row['reviewer_user_id']==caller.id and review)} for row in rows]


async def _ready(db,caller):
    await require_intake_schema(db)
    if not await db.scalar(text("SELECT to_regclass('fc_inbox.work_issuances') IS NOT NULL")):
        raise HTTPException(503,'Collection issuance schema must be installed first.')
    await _coordinator(db,caller)


async def issued_assignments(db,caller,after,limit):
    await _ready(db,caller)
    admin=await can(db,caller,'settings.admin')
    rows=(await db.execute(text(SELECT_ISSUED+'''WHERE w.tenant_id=:t AND d.deleted_at IS NULL AND (:admin OR p.owner_id=:u)
        AND (CAST(:after AS uuid) IS NULL OR w.id>CAST(:after AS uuid)) ORDER BY w.id LIMIT :n'''),
        {'t':caller.tenant_id,'u':caller.id,'admin':admin,'after':after,'n':limit+1})).mappings().all()
    return {'success':True,'data':await _decorate(db,caller,rows[:limit]),'has_more':len(rows)>limit,
            'next_cursor':str(rows[limit-1]['id']) if len(rows)>limit else None}


async def issued_assignment(db,caller,work_id):
    await _ready(db,caller)
    row=(await db.execute(text(SELECT_ISSUED+'WHERE w.tenant_id=:t AND w.id=:w'),
        {'t':caller.tenant_id,'w':work_id})).mappings().first()
    if row is None:
        raise HTTPException(404,'Issued collection assignment not found.')
    await _coordinator(db,caller,row['design_id'])
    return (await _decorate(db,caller,[row]))[0]
