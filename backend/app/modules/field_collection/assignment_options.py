"""Bounded issuance choices using the existing capability and owner rules."""
import json
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import text

from app.modules.approval.service import can

from .issuance import _design_authority, _publication
from .compiler import publication_form_id
from .receipts import InboxScope


async def _coordinator(db, caller, design_id=None):
    if not await can(db, caller, 'deployment.update'):
        raise HTTPException(403, 'Collection coordination capability is not granted.')
    if design_id is not None:
        await _design_authority(db, caller.tenant_id, caller, design_id)


def _page(rows, limit, data=None):
    scanned=rows[:limit]
    return {'success':True,'data':list(scanned if data is None else data),
            'has_more':len(rows)>limit,
            'next_cursor':str(scanned[-1]['id']) if len(rows)>limit and scanned else None}


SCAN_CAP = 1000


async def _filled(fetch, accept, after, limit):
    """Keyset page of accepted rows when acceptance can only be decided in Python (U31).

    Reads on until `limit` rows are accepted or the source is exhausted, so a page is never
    short or empty while more acceptable rows follow. The cursor is the last row consumed, so
    rejected rows are never revisited. Only after SCAN_CAP scanned rows may a page be short,
    and it then still says `has_more` with a cursor that makes progress."""
    data, cursor, scanned = [], after, 0
    while True:
        rows = await fetch(cursor, limit)
        for row in rows:
            scanned += 1
            cursor = row['id']
            item = await accept(row)
            if item is not None:
                data.append(item)
            if len(data) == limit or scanned >= SCAN_CAP:
                more = bool(await fetch(cursor, 1))
                return {'success':True,'data':data,'has_more':more,'next_cursor':str(cursor) if more else None}
        if len(rows) < limit:
            return {'success':True,'data':data,'has_more':False,'next_cursor':None}


async def design_choices(db, caller, after, limit):
    await _coordinator(db, caller)
    admin=await can(db, caller, 'settings.admin')
    rows=(await db.execute(text('''SELECT d.id,d.name FROM designs d
        JOIN projects p ON p.tenant_id=d.tenant_id AND p.id=d.project_id
        WHERE d.tenant_id=:t AND d.deleted_at IS NULL AND (:admin OR p.owner_id=:u)
          AND (CAST(:after AS uuid) IS NULL OR d.id>CAST(:after AS uuid))
          AND EXISTS(SELECT 1 FROM deployments x WHERE x.tenant_id=d.tenant_id AND x.design_id=d.id AND x.status='IN_PROGRESS')
        ORDER BY d.id LIMIT :n'''), {'t':caller.tenant_id,'u':caller.id,'admin':admin,'after':after,'n':limit+1})).mappings().all()
    return _page(rows,limit,[dict(row) for row in rows[:limit]])


def _profile(runtime, tenant, row):
    try:
        profile=runtime.profile(tenant,row['profile_id'])
    except HTTPException as error:
        if error.status_code==404:
            return None
        raise
    if profile.config.base_url.rstrip('/')!=row['base_url'] or profile.config.project_id!=row['project_id']:
        return None
    return profile


async def connection_choices(db, caller, design_id, runtime, after, limit):
    await _coordinator(db,caller,design_id)
    async def fetch(cursor, n):
        return (await db.execute(text('''SELECT id,profile_id,base_url,project_id,active FROM fc_inbox.connections
            WHERE tenant_id=:t AND (CAST(:after AS uuid) IS NULL OR id>CAST(:after AS uuid)) ORDER BY id LIMIT :n'''),
            {'t':caller.tenant_id,'after':cursor,'n':n})).mappings().all()
    async def accept(row):
        profile=_profile(runtime,caller.tenant_id,row)
        if profile is not None:
            return {'id':row['id'],'label':profile.label,'transfer_active':row['active']}
    return await _filled(fetch,accept,after,limit)


async def target_choices(db, caller, design_id, after, limit):
    await _coordinator(db,caller,design_id)
    rows=(await db.execute(text('''SELECT a.id,a.asset_code,a.asset_type,a.deployment_id,d.package_number
        FROM net_assets a JOIN deployments d ON d.tenant_id=a.tenant_id AND d.id=a.deployment_id AND d.design_id=a.design_id
        WHERE a.tenant_id=:t AND a.design_id=:d AND a.deleted_at IS NULL AND d.status='IN_PROGRESS'
          AND (CAST(:after AS uuid) IS NULL OR a.id>CAST(:after AS uuid)) ORDER BY a.id LIMIT :n'''),
        {'t':caller.tenant_id,'d':design_id,'after':after,'n':limit+1})).mappings().all()
    return _page(rows,limit,[dict(row) for row in rows[:limit]])


async def staff_choices(db, caller, design_id, after, limit):
    await _coordinator(db,caller,design_id)
    async def fetch(cursor, n):
        return (await db.execute(text('''SELECT u.id,u.username,u.role_id,r.level,r.name,sp.department_id
            FROM users u JOIN roles r ON r.id=u.role_id
            LEFT JOIN staff_profiles sp ON sp.user_id=u.id AND sp.tenant_id=u.tenant_id
            WHERE u.tenant_id=:t AND u.is_active AND NOT u.is_deleted
              AND (CAST(:after AS uuid) IS NULL OR u.id>CAST(:after AS uuid)) ORDER BY u.id LIMIT :n'''),
            {'t':caller.tenant_id,'after':cursor,'n':n})).mappings().all()
    async def accept(row):
        actor=SimpleNamespace(id=row['id'],tenant_id=caller.tenant_id,role_id=row['role_id'],
            role=SimpleNamespace(level=row['level'],name=row['name']),
            staff_profile=SimpleNamespace(department_id=row['department_id']) if row['department_id'] else None)
        capture=await can(db,actor,'asbuilt.capture')
        review=await can(db,actor,'deployment.update')
        if capture or review:
            return {'id':row['id'],'username':row['username'],'can_capture':capture,'can_review':review}
    return await _filled(fetch,accept,after,limit)


async def publication_choices(db, caller, design_id, connection_id, runtime, after, limit):
    await _coordinator(db,caller,design_id)
    connection=(await db.execute(text('SELECT * FROM fc_inbox.connections WHERE tenant_id=:t AND id=:c'),
        {'t':caller.tenant_id,'c':connection_id})).mappings().first()
    if connection is None:
        raise HTTPException(404,'Approved collection connection not found.')
    profile=_profile(runtime,caller.tenant_id,connection)
    if profile is None:
        raise HTTPException(409,'Approved collection profile changed; reconcile before assignment.')
    scope=InboxScope(str(caller.tenant_id),str(connection_id),connection['project_id'])
    async def fetch(cursor, n):
        return (await db.execute(text('''SELECT DISTINCT schema_version_id AS id FROM fc_inbox.publications
            WHERE tenant_id=:t AND connection_id=:c
              AND (CAST(:after AS uuid) IS NULL OR schema_version_id>CAST(:after AS uuid)) ORDER BY id LIMIT :n'''),
            {'t':caller.tenant_id,'c':connection_id,'after':cursor,'n':n})).mappings().all()
    async def accept(row):
        try:
            artifact,fields=await _publication(db,scope,row['id'])
        except HTTPException as error:
            if error.status_code==409:
                return None
            raise
        manifest=json.loads(artifact.manifest)
        exported=set(manifest['field_keys'])
        mappings=[{'key':field['field_key'],'label':field.get('label',field['field_key']),
                   'type':field['field_type'],'required':bool(field.get('is_required'))}
                  for field in fields if field['field_key'] in exported
                  and field['field_type'] in ('coordinates','string','text')]
        text_fields=[field for field in mappings if field['type'] in ('string','text')]
        if (not any(field['type']=='coordinates' for field in mappings) or len(text_fields)<2
                or not any(field['required'] for field in text_fields)):
            return None
        title=await db.scalar(text('SELECT s.name FROM form_schemas s JOIN form_schema_versions v ON v.schema_id=s.id AND v.tenant_id=s.tenant_id WHERE v.id=:v AND v.tenant_id=:t'),
                              {'v':row['id'],'t':caller.tenant_id})
        return {'id':row['id'],'form_id':publication_form_id(scope.tenant_id,manifest['publication']['schema_id']),
                'form_version':str(manifest['publication']['version_number']),
                'title':title,'fields':mappings,'transfer_active':connection['active']}
    return await _filled(fetch,accept,after,limit)
