"""U32: tenant B's admin cannot reach tenant A's field-collection records through any parameterized route.

Main's app registers the field-collection router only when collection is configured, which the test stack is not,
so test_tenant_sweep_api cannot see these routes. This module builds its own app around the same router (same
JWT, tenant middleware, error handlers and database session as the sweep) and applies the sweep's rule: a record
route must answer 403 or 404 to another tenant's admin sending a valid request. Central is a recording transport;
tenant B must cause no provider call at all. The evidence inbox and publication runtime are refusing stand-ins: if
tenant B ever reached them the route would crash, which this test reports.
"""
import uuid

import httpx
import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.database import get_db, get_system_db
from app.core.infrastructure import register_exception_handlers
from app.middleware.tenant_middleware import TenantMiddleware
from app.modules.field_collection.central import CentralAdapter, CentralConfig
from app.modules.field_collection.connections import CollectionRuntime, ServerProfile
from app.modules.field_collection.router import register_collection_api
from tests.integration.test_tenant_sweep_api import _fill, _sample, world  # noqa: F401 -- world is a fixture

TENANT_A = '00000000-0000-0000-0000-000000000001'
FC = '/api/v1/field-collection/'
ZERO = '0' * 64
# Contracts whose validity lives in a Python validator, not the OpenAPI schema, so _sample cannot build them.
# CaptureRequest.instance_id must be 'uuid:' + a canonical UUID.
BODY_OVERRIDES = {('POST', FC+'work-items/{work_item_id}/capture'): lambda: {'instance_id': f'uuid:{uuid.uuid4()}'}}


class _Refuse:
    """Stands in for the evidence inbox / publication runtime: any use by tenant B is a failure."""
    def __init__(self, name):
        self._name = name

    def __getattr__(self, attribute):
        raise AssertionError(f'tenant B reached the {self._name} ({attribute})')


async def _records(db, design_id, asset_id):
    """One tenant-A record behind every field-collection path parameter (plain SQL on the sweep's rolled-back session)."""
    q = lambda sql, **params: db.execute(text(sql), params)  # noqa: E731
    users = (await q('''SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id
        WHERE u.tenant_id=:t AND u.is_active ORDER BY r.level DESC, u.id LIMIT 2''', t=TENANT_A)).scalars().all()
    assert len(users) == 2, 'tenant A needs two active users (capture and review must differ)'
    admin, other = users
    c, v, s, d, w, p, j, r, o, pj, a, i = (uuid.uuid4() for _ in range(12))
    tag = uuid.uuid4().hex[:8]
    form, package, instance = f'sweep_fc_{tag}', f'SWFC-{tag}', f'uuid:{uuid.uuid4()}'
    await q('''INSERT INTO fc_inbox.connections(id,tenant_id,profile_id,base_url,project_id,created_by)
        VALUES(:c,:t,:p,'https://central.test',7,:u)''', c=c, t=TENANT_A, p=f'sweep-fc-{tag}', u=admin)
    await q('''INSERT INTO form_schemas(id,tenant_id,name,machine_name,module,status,current_version)
        VALUES(:s,:t,:n,:m,'field_ops','published',1)''', s=s, t=TENANT_A, n=f'Sweep FC {tag}', m=form)
    await q('''INSERT INTO form_schema_versions(id,schema_id,tenant_id,version_number,published_at,is_current)
        VALUES(:v,:s,:t,1,clock_timestamp(),true)''', v=v, s=s, t=TENANT_A)
    await q('''INSERT INTO fc_inbox.publications(tenant_id,connection_id,project_id,form_id,form_version,schema_version_id,
        xml_sha256) VALUES(:t,:c,7,:f,'1',:v,:z)''', t=TENANT_A, c=c, f=form, v=v, z=ZERO)
    await q('''INSERT INTO fc_inbox.publication_jobs(id,tenant_id,idempotency_key,connection_id,project_id,schema_version_id,
        policy_id,policy_sha256,form_id,form_version,snapshot_sha256,xml_sha256,artifact_xml,artifact_manifest,
        validator_sha256,validator_exit_code,prepared_by) VALUES(:j,:t,:k,:c,7,:v,'sweep-policy',:z,:f,'1',:z,:z,
        '<h/>'::bytea,'{}'::bytea,:z,0,:u)''', j=pj, t=TENANT_A, k=uuid.uuid4(), c=c, v=v, z=ZERO, f=form, u=admin)
    await q('''INSERT INTO deployments(id,tenant_id,design_id,status,package_number,package_seq,started_by)
        VALUES(:d,:t,:g,'IN_PROGRESS',:n,1,:u)''', d=d, t=TENANT_A, g=design_id, n=package, u=admin)
    await q('''INSERT INTO fc_inbox.work_items(id,tenant_id,connection_id,project_id,form_id,form_version,schema_version_id,
        design_id,deployment_id,target_id,assigned_user_id,reviewer_user_id,central_origin,central_actor_id,position_field,
        code_field,max_accuracy_m,snapshot_sha256,base_updated_at) VALUES(:w,:t,:c,7,:f,'1',:v,:g,:d,:a,:cap,:rev,
        'https://central.test',123,'position','box_id',10,:z,clock_timestamp())''',
            w=w, t=TENANT_A, c=c, f=form, v=v, g=design_id, d=d, a=asset_id, cap=other, rev=admin, z=ZERO)
    await q('''INSERT INTO fc_inbox.intake_bindings(tenant_id,work_item_id,reference_field,created_by)
        VALUES(:t,:w,'work_item_ref',:u)''', t=TENANT_A, w=w, u=admin)
    await q('INSERT INTO fc_inbox.discovery_checkpoints(tenant_id,work_item_id) VALUES(:t,:w)', t=TENANT_A, w=w)
    await q('''INSERT INTO fc_inbox.discovery_pages(tenant_id,id,work_item_id,checkpoint_version,cycle,candidates,scanned,
        created_by) VALUES(:t,:p,:w,0,0,'[]'::jsonb,0,:u)''', t=TENANT_A, p=p, w=w, u=admin)
    await q('''INSERT INTO fc_inbox.discovery_jobs(tenant_id,id,work_item_id,requested_by,idempotency_key,start_cycle,state,
        page_id) VALUES(:t,:j,:w,:u,:k,0,'PAUSED',:p)''', t=TENANT_A, j=j, w=w, u=admin, k=uuid.uuid4(), p=p)
    await q('''INSERT INTO fc_inbox.receipts(id,tenant_id,connection_id,project_id,form_id,form_version,instance_id,revision_id,
        original_xml,expected_media,status) VALUES(:r,:t,:c,7,:f,'1',:i,:i,CAST(:x AS bytea),'{}','REVIEW_REQUIRED')''',
            r=r, t=TENANT_A, c=c, f=form, i=instance, x=f'<data>{package}</data>'.encode())
    await q('''INSERT INTO fc_inbox.work_receipts(tenant_id,work_item_id,receipt_id,captured_by) VALUES(:t,:w,:r,:u)''',
            t=TENANT_A, w=w, r=r, u=other)
    await q('''INSERT INTO fc_inbox.observations(id,tenant_id,receipt_id,fingerprint,raw_xml,source_metadata,reported_values,
        issues) VALUES(:o,:t,:r,:z,'<data/>'::bytea,'{}'::jsonb,'{}'::jsonb,'{}')''', o=o, t=TENANT_A, r=r, z=ZERO)
    await q('''INSERT INTO fc_inbox.media(tenant_id,observation_id,name,media_type,content)
        VALUES(:t,:o,'sweep-fc.jpg','image/jpeg','x'::bytea)''', t=TENANT_A, o=o)
    await q('''INSERT INTO fc_inbox.collector_grants(id,tenant_id,work_item_id,connection_id,project_id,form_id,form_version,
        central_actor_id,action,idempotency_key,request_sha256,requested_by) VALUES(:a,:t,:w,:c,7,:f,'1',123,'GRANT',:k,:z,:u)''',
            a=a, t=TENANT_A, w=w, c=c, f=form, k=uuid.uuid4(), z=ZERO, u=admin)
    await q('''INSERT INTO fc_inbox.collector_identities(id,tenant_id,connection_id,project_id,user_id,design_id,display_tag,
        central_actor_id,state,idempotency_key,request_sha256,created_by) VALUES(:i,:t,:c,7,:u,:g,:tag,321,'ACTIVE',:k,:z,:u)''',
            i=i, t=TENANT_A, c=c, u=other, g=design_id, tag='opsyn-'+uuid.uuid4().hex, k=uuid.uuid4(), z=ZERO)
    # field collection & as-built (0144): a package assignment behind /package-assignments/{assignment_id}; the
    # package (deployment_id) behind /packages/{deployment_id}/...
    pa = (await q('''INSERT INTO package_assignments(tenant_id,deployment_id,user_id,assigned_by)
        VALUES(:t,:d,:u,:a) RETURNING id''', t=TENANT_A, d=d, u=other, a=admin)).scalar_one()
    await db.flush()
    ids = {'work_item_id': w, 'connection_id': c, 'publication_id': pj, 'job_id': j, 'receipt_id': r, 'page_id': p,
           'observation_id': o, 'access_id': a, 'identity_id': i, 'deployment_id': d, 'assignment_id': pa}
    markers = {str(value) for value in ids.values()} | {form, package, instance}
    return {**{k: str(v) for k, v in ids.items()}, 'name': 'sweep-fc.jpg'}, markers


@pytest.fixture
async def fc_client(db_session):
    """An app around the field-collection router, on the sweep's (rolled-back) database session."""
    calls = []

    async def central(request):
        calls.append(f'{request.method} {request.url.path}')
        return httpx.Response(503)
    profile = ServerProfile('sweep-fc', 'Sweep field collection', CentralConfig(
        'https://central.test', 7, TENANT_A, 'synthetic-sweep-token-never-sent', frozenset({'https://central.test'})))
    runtime = CollectionRuntime((profile,), adapter_factory=lambda config: CentralAdapter(config, transport=httpx.MockTransport(central)))
    app = FastAPI()
    app.add_middleware(TenantMiddleware)
    register_exception_handlers(app)
    register_collection_api(app, runtime, inbox=_Refuse('evidence inbox'), publication_runtime=_Refuse('publication runtime'))

    async def override_db():
        yield db_session
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_system_db] = override_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://testserver') as http:
        yield http, app, calls


def _requests(app):
    spec, comps = app.openapi(), app.openapi().get('components', {}).get('schemas', {})
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith(FC) or '{' not in route.path:
            continue
        for method in sorted(route.methods - {'HEAD', 'OPTIONS'}):
            op = spec['paths'][route.path][method.lower()]
            content = op.get('requestBody', {}).get('content', {})
            body = (BODY_OVERRIDES[(method, route.path)]() if (method, route.path) in BODY_OVERRIDES
                    else _sample(content['application/json'].get('schema', {}), comps) if 'application/json' in content else None)
            params = {p['name']: _sample(p.get('schema', {}), comps) for p in op.get('parameters', [])
                      if p.get('in') == 'query' and p.get('required')} or None
            yield method, route.path, body, params


async def test_tenant_b_admin_cannot_reach_tenant_a_field_collection_records(fc_client, world, db_session):  # noqa: F811
    http, app, calls = fc_client
    ids, markers = await _records(db_session, world['ids']['design_id'], world['ids']['asset_id'])
    seen = await http.get(f"{FC}work-items/{ids['work_item_id']}", headers=world['a'])
    assert seen.status_code == 200 and ids['work_item_id'] in seen.text, ('the records must be reachable by tenant A', seen.text[:300])
    leaks, crashes, probed = [], [], []
    for method, path, body, params in _requests(app):
        url = _fill(path, ids)
        assert url is not None, f'no tenant-A record for {path}; extend _records'
        try:
            async with db_session.begin_nested():  # one probe can't poison the next
                resp = await http.request(method, url, headers=world['b'], json=body, params=params)
        except Exception as error:  # the app raised instead of answering (e.g. reached a refusing stand-in)
            crashes.append(f'{method} {path}: {type(error).__name__}: {str(error)[:120]}')
            continue
        probed.append(f'{resp.status_code} {method} {path}')
        if resp.status_code >= 500:
            crashes.append(f'{method} {path}: {resp.status_code} {resp.text[:120]}')
        elif resp.status_code < 300:
            leaks.append(f'{method} {path}: {resp.status_code} shows {sorted(m for m in markers if m in resp.text)}')
        elif resp.status_code not in (403, 404):
            leaks.append(f'{method} {path}: {resp.status_code} -- not refused as a tenant-A record: {resp.text[:160]}')
    assert len(probed) >= 30, f'only {len(probed)} field-collection record routes were probed'
    assert leaks == [], '\n'.join(leaks)
    assert crashes == [], '\n'.join(crashes)
    assert calls == [], f'tenant B caused provider calls: {calls}'
