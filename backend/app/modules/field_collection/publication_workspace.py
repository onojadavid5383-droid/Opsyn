"""Safe approved-policy and retained-intent reads; no provider or validator I/O."""
import json

from fastapi import HTTPException
from sqlalchemy import text

from app.modules.approval.service import can

from .publication import _ready


async def policy_options(db, caller, runtime, connections, *, after=None, limit=50):
    await _ready(db)
    policies = [policy for policy in runtime.policies(caller.tenant_id)
                if after is None or policy.policy_id > after]
    selected = policies[:limit]
    if not selected:
        return {'success': True, 'data': [], 'has_more': False}
    params = [{'policy_id':policy.policy_id,'connection_id':str(policy.connection_id),
               'schema_version_id':str(policy.schema_version_id)} for policy in selected]
    rows = (await db.execute(text('''SELECT p.policy_id,s.name,s.status,s.is_deleted,v.published_at,
        v.version_number,c.active,c.profile_id,c.base_url,c.project_id
        FROM jsonb_to_recordset(CAST(:policies AS jsonb)) AS p
            (policy_id text,connection_id uuid,schema_version_id uuid)
        LEFT JOIN form_schema_versions v ON v.tenant_id=:t AND v.id=p.schema_version_id
        LEFT JOIN form_schemas s ON s.tenant_id=v.tenant_id AND s.id=v.schema_id
        LEFT JOIN fc_inbox.connections c ON c.tenant_id=:t AND c.id=p.connection_id'''),
        {'t':caller.tenant_id,'policies':json.dumps(params)})).mappings().all()
    by_id = {row['policy_id']:row for row in rows}
    values = []
    for policy in selected:
        row = by_id[policy.policy_id]
        approved = False
        label = None
        if row['profile_id']:
            try:
                profile = connections.profile(caller.tenant_id,row['profile_id'])
            except HTTPException as error:
                if error.status_code != 404:
                    raise
            else:
                approved = profile.config.base_url.rstrip('/') == row['base_url'] and profile.config.project_id == row['project_id']
                label = profile.label
        published = bool(row['published_at'] and row['status']=='published' and not row['is_deleted'])
        values.append({'policy_id':policy.policy_id,'connection_id':policy.connection_id,
            'schema_version_id':policy.schema_version_id,'allowed_field_keys':sorted(policy.allowed_field_keys),
            'form_name':row['name'] if published else None,'form_version':row['version_number'],
            'source_published':published,'transfer_active':bool(row['active']),
            'approved_connection':approved,'connection_label':label})
    return {'success':True,'data':values,'has_more':len(policies)>limit}


async def publication_list(db, caller, *, after=None, limit=50):
    await _ready(db)
    administrative = await can(db, caller, 'settings.admin')
    rows = (await db.execute(text('''SELECT j.id,j.policy_id,j.connection_id,j.schema_version_id,
        j.form_id,j.form_version,j.prepared_at,c.confirmed_at,
        CASE WHEN c.job_id IS NULL THEN 'PREPARED' ELSE 'CONFIRMED' END AS status
        FROM fc_inbox.publication_jobs j
        LEFT JOIN fc_inbox.publication_confirmations c ON c.tenant_id=j.tenant_id AND c.job_id=j.id
        WHERE j.tenant_id=:t AND (:administrative OR j.prepared_by=:u)
          AND (CAST(:after AS uuid) IS NULL OR j.id>CAST(:after AS uuid))
        ORDER BY j.id LIMIT :n'''), {'t':caller.tenant_id,'u':caller.id,'administrative':administrative,
        'after':after,'n':limit+1})).mappings().all()
    return {'success':True,'data':[dict(row) for row in rows[:limit]],'has_more':len(rows)>limit}
