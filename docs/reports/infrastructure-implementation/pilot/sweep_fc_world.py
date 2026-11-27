"""U32 proposal: tenant-A field-collection records for the tenant sweep's record probe.

Plain SQL on the sweep's own (superuser, rolled-back) db_session, keyed by the field-collection
path parameter names. Call it from the sweep's `world` fixture after tenant A's design and FAT
exist, then merge `ids` and `markers` into world's.
"""
import uuid

from sqlalchemy import text

ZERO = '0' * 64


async def fc_world(db, tenant_id, design_id, asset_id, tag):
    """Return (ids, markers): one tenant-A connection, publication job, work item (with intake binding,
    discovery checkpoint/page/job), receipt (linked to the work item), observation and media."""
    q = lambda sql, **params: db.execute(text(sql), params)
    users = (await q('''SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id
        WHERE u.tenant_id=:t AND u.is_active ORDER BY r.level DESC, u.id LIMIT 2''', t=tenant_id)).scalars().all()
    assert len(users) == 2, 'tenant A needs two active users (capture and review must differ)'
    admin, other = users
    c, v, s, d, w = (uuid.uuid4() for _ in range(5))
    p, j, r, o, pj = (uuid.uuid4() for _ in range(5))
    form, profile, package = f'sweep_a_{tag.lower()}', f'sweep-a-{tag.lower()}', f'SWA-PKG-{tag}'
    await q('''INSERT INTO fc_inbox.connections(id,tenant_id,profile_id,base_url,project_id,created_by)
        VALUES(:c,:t,:p,'https://central.test',7,:u)''', c=c, t=tenant_id, p=profile, u=admin)
    await q('''INSERT INTO form_schemas(id,tenant_id,name,machine_name,module,status,current_version)
        VALUES(:s,:t,:n,:m,'field_ops','published',1)''', s=s, t=tenant_id, n=f'Sweep A form {tag}', m=form)
    await q('''INSERT INTO form_schema_versions(id,schema_id,tenant_id,version_number,published_at,is_current)
        VALUES(:v,:s,:t,1,clock_timestamp(),true)''', v=v, s=s, t=tenant_id)
    await q('''INSERT INTO fc_inbox.publications(tenant_id,connection_id,project_id,form_id,form_version,
        schema_version_id,xml_sha256) VALUES(:t,:c,7,:f,'1',:v,:z)''', t=tenant_id, c=c, f=form, v=v, z=ZERO)
    await q('''INSERT INTO fc_inbox.publication_jobs(id,tenant_id,idempotency_key,connection_id,project_id,
        schema_version_id,policy_id,policy_sha256,form_id,form_version,snapshot_sha256,xml_sha256,artifact_xml,
        artifact_manifest,validator_sha256,validator_exit_code,prepared_by)
        VALUES(:j,:t,:k,:c,7,:v,'sweep-policy',:z,:f,'1',:z,:z,'<h/>'::bytea,'{}'::bytea,:z,0,:u)''',
            j=pj, t=tenant_id, k=uuid.uuid4(), c=c, v=v, z=ZERO, f=form, u=admin)
    await q('''INSERT INTO deployments(id,tenant_id,design_id,status,package_number,package_seq,started_by)
        VALUES(:d,:t,:g,'IN_PROGRESS',:n,1,:u)''', d=d, t=tenant_id, g=design_id, n=package, u=admin)
    await q('''INSERT INTO fc_inbox.work_items(id,tenant_id,connection_id,project_id,form_id,form_version,
        schema_version_id,design_id,deployment_id,target_id,assigned_user_id,reviewer_user_id,central_origin,
        central_actor_id,position_field,code_field,max_accuracy_m,snapshot_sha256,base_updated_at)
        VALUES(:w,:t,:c,7,:f,'1',:v,:g,:d,:a,:cap,:rev,'https://central.test',123,'position','box_id',10,:z,
        clock_timestamp())''', w=w, t=tenant_id, c=c, f=form, v=v, g=design_id, d=d, a=asset_id,
            cap=other, rev=admin, z=ZERO)
    await q('''INSERT INTO fc_inbox.intake_bindings(tenant_id,work_item_id,reference_field,created_by)
        VALUES(:t,:w,'work_item_ref',:u)''', t=tenant_id, w=w, u=admin)
    await q('INSERT INTO fc_inbox.discovery_checkpoints(tenant_id,work_item_id) VALUES(:t,:w)', t=tenant_id, w=w)
    await q('''INSERT INTO fc_inbox.discovery_pages(tenant_id,id,work_item_id,checkpoint_version,cycle,candidates,
        scanned,created_by) VALUES(:t,:p,:w,0,0,'[]'::jsonb,0,:u)''', t=tenant_id, p=p, w=w, u=admin)
    await q('''INSERT INTO fc_inbox.discovery_jobs(tenant_id,id,work_item_id,requested_by,idempotency_key,
        start_cycle,state,page_id) VALUES(:t,:j,:w,:u,:k,0,'PAUSED',:p)''',
            t=tenant_id, j=j, w=w, u=admin, k=uuid.uuid4(), p=p)
    instance = f'uuid:{uuid.uuid4()}'
    await q('''INSERT INTO fc_inbox.receipts(id,tenant_id,connection_id,project_id,form_id,form_version,
        instance_id,revision_id,original_xml,expected_media,status)
        VALUES(:r,:t,:c,7,:f,'1',:i,:i,CAST(:x AS bytea),'{}','REVIEW_REQUIRED')''',
            r=r, t=tenant_id, c=c, f=form, i=instance, x=f'<data>{package}</data>'.encode())
    await q('''INSERT INTO fc_inbox.work_receipts(tenant_id,work_item_id,receipt_id,captured_by)
        VALUES(:t,:w,:r,:u)''', t=tenant_id, w=w, r=r, u=other)
    await q('''INSERT INTO fc_inbox.observations(id,tenant_id,receipt_id,fingerprint,raw_xml,source_metadata,
        reported_values,issues) VALUES(:o,:t,:r,:z,'<data/>'::bytea,'{}'::jsonb,'{}'::jsonb,'{}')''',
            o=o, t=tenant_id, r=r, z=ZERO)
    await q('''INSERT INTO fc_inbox.media(tenant_id,observation_id,name,media_type,content)
        VALUES(:t,:o,'sweep-a.jpg','image/jpeg','x'::bytea)''', t=tenant_id, o=o)
    ids = {'work_item_id': str(w), 'connection_id': str(c), 'publication_id': str(pj), 'job_id': str(j),
           'receipt_id': str(r), 'page_id': str(p), 'observation_id': str(o), 'name': 'sweep-a.jpg'}
    markers = {str(w), str(c), str(pj), str(j), str(r), str(p), str(o), form, profile, package, instance}
    # IF-4B.26 (if_collection_0003 and later): one tenant-A form-access intent for the {access_id} routes.
    if (await q("SELECT to_regclass('fc_inbox.collector_grants') IS NOT NULL")).scalar():
        a = uuid.uuid4()
        await q('''INSERT INTO fc_inbox.collector_grants (id,tenant_id,work_item_id,connection_id,project_id,form_id,form_version,
            central_actor_id,action,idempotency_key,request_sha256,requested_by)
            VALUES (:a,:t,:w,:c,7,:f,'1',123,'GRANT',:k,:z,:u)''', a=a, t=tenant_id, w=w, c=c, f=form, k=uuid.uuid4(), z=ZERO, u=admin)
        ids['access_id'] = str(a)
        markers.add(str(a))
    # IF-4B.26C (if_collection_0004 and later): one tenant-A collector identity for the {identity_id} routes.
    if (await q("SELECT to_regclass('fc_inbox.collector_identities') IS NOT NULL")).scalar():
        i = uuid.uuid4()
        await q('''INSERT INTO fc_inbox.collector_identities (id,tenant_id,connection_id,project_id,user_id,design_id,
            display_tag,central_actor_id,state,idempotency_key,request_sha256,created_by)
            VALUES (:i,:t,:c,7,:u,:g,:tag,321,'ACTIVE',:k,:z,:u)''',
            i=i, t=tenant_id, c=c, u=other, g=design_id, tag='opsyn-'+uuid.uuid4().hex, k=uuid.uuid4(), z=ZERO)
        ids['identity_id'] = str(i)
        markers.add(str(i))
    return ids, markers
