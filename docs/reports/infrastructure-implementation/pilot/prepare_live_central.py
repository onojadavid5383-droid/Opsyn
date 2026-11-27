"""IF-4B.26C-L live fixture: main's verified 26C source on a fresh clone of the browser lineage, wired to the user's REAL
ODK Central (user-approved 22-23 Nov: project 1 'Opsyn'; the existing form opsyn_infrastructure_capture is never touched).

- One connection for profile 'live-central' (origin + project 1), inserted as the API would, so the publication policy
  can name it. The Central session token stays in a git-ignored private file; it is never printed or logged.
- A new form schema 'Opsyn live test' (copy of the fixture field snapshot) with a reviewed-for-test publication policy
  and the pinned ODK validator.
- The coordinator account owns the fixture project and gets forms.admin + settings.admin; collector and reviewer are the
  fixture's synthetic accounts. Never writes main; the template DB must stay unchanged.
Usage: python prepare_live_central.py <https-origin>
"""
import copy
import hashlib
import importlib.util
import json
import re
import socket
import sys
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[4]
REPORTS = ROOT/'docs/reports/infrastructure-implementation'
EVIDENCE = REPORTS/'evidence/IF-4B.26C-L'
TOKEN = ROOT/'.if-tools/live-central/central.token'
PROJECT = 1


def sha(value):
    return hashlib.sha256(value).hexdigest()


def tools():
    spec = importlib.util.spec_from_file_location('recovery', Path(__file__).with_name('rehearse_recovery.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prepare(origin):
    url = urlsplit(origin)
    assert url.scheme == 'https' and url.hostname and url.path in ('', '/') and not url.query, 'origin only, https'
    origin = f'https://{url.hostname}'
    assert TOKEN.exists(), 'Save the Central token file first.'
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    assert not (EVIDENCE/'live-source.json').exists(), 'Preserve previous live fixtures.'
    for port in (18095, 5182):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', port))
    verified = json.loads((REPORTS/'evidence/IF-4B.26C-A/backend-source.json').read_text())
    snapshot = Path(verified['host_snapshot_path'])
    assert {n: sha((snapshot/n).read_bytes()) for n in verified['files']} == verified['files'], 'Verified 26C source changed.'
    t = tools()
    previous = json.loads((ROOT/'.if-tools/brief-browser/current.json').read_text())
    parent = previous['database']
    before = t.fingerprint(parent)
    label = uuid4().hex[:16]
    database = 'if_assignment_'+label
    t.sql('postgres', 'CREATE DATABASE '+t.ident(database)+' TEMPLATE '+t.ident(parent))
    assert t.fingerprint(parent) == before
    sql = lambda statement: t.sql(database, statement)  # noqa: E731
    private = ROOT/'.if-tools/live-central'/label/'browser'
    private.mkdir(parents=True)
    old = Path(previous['private'])
    (private/'raw.dsn').write_text((old/'raw.dsn').read_text().replace('/'+parent, '/'+database))
    (private/'central.token').write_bytes(TOKEN.read_bytes())
    accounts = json.loads((old/'browser-credentials.json').read_text())
    roles = copy.deepcopy(accounts['accounts'])
    accounts['accounts'] = {'coordinator': roles['reviewer'], 'collector': roles['collector'], 'reviewer': roles['observer']}
    (private/'browser-credentials.json').write_text(json.dumps(accounts, indent=2)+'\n')
    old_config = json.loads((old/'operator.json').read_text())
    state = json.loads((old/'provider-state.json').read_text())
    entry = next(row for row in state['entries'] if row['case'] == 'rejection')
    work = str(UUID(entry['work_id']))
    fixture = json.loads(sql(f"""SELECT json_build_object('tenant',w.tenant_id,'fields',v.field_snapshot,'design',w.design_id,
        'target',w.target_id,'project',d.project_id,'design_name',d.name,'target_code',a.asset_code)
        FROM fc_inbox.work_items w JOIN form_schema_versions v ON v.tenant_id=w.tenant_id AND v.id=w.schema_version_id
        JOIN designs d ON d.tenant_id=w.tenant_id AND d.id=w.design_id JOIN net_assets a ON a.tenant_id=w.tenant_id AND a.id=w.target_id
        WHERE w.id='{work}'"""))
    tenant = str(UUID(fixture['tenant']))
    coordinator = str(UUID(accounts['accounts']['coordinator']['id']))
    sql(f"UPDATE projects SET owner_id='{coordinator}' WHERE id='{UUID(fixture['project'])}'")
    sql(f"""INSERT INTO role_feature_overrides(tenant_id,role_id,feature_key,is_granted)
        SELECT tenant_id,role_id,f,true FROM users, unnest(ARRAY['forms.admin','settings.admin','deployment.update']) f
        WHERE id='{coordinator}' ON CONFLICT(tenant_id,role_id,feature_key) DO UPDATE SET is_granted=true""")
    connection = str(uuid4())
    sql(f"""INSERT INTO fc_inbox.connections(id,tenant_id,profile_id,base_url,project_id,created_by)
        VALUES('{connection}','{tenant}','live-central','{origin}',{PROJECT},'{coordinator}');
        INSERT INTO fc_inbox.connection_events(id,tenant_id,connection_id,actor_id,action)
        VALUES(gen_random_uuid(),'{tenant}','{connection}','{coordinator}','CREATED')""")
    schema, version = str(uuid4()), str(uuid4())
    fields = copy.deepcopy(fixture['fields'])
    for item in fields:
        if 'schema_id' in item:
            item['schema_id'] = schema
    literal = json.dumps(fields).replace("'", "''")
    sql(f"""INSERT INTO form_schemas(id,tenant_id,name,machine_name,module,status,current_version)
        VALUES('{schema}','{tenant}','Opsyn live test','opsyn_live_test_{label[:8]}','field_ops','published',1);
        INSERT INTO form_schema_versions(id,schema_id,tenant_id,version_number,published_at,field_snapshot,is_current)
        VALUES('{version}','{schema}','{tenant}',1,clock_timestamp(),'{literal}'::jsonb,true)""")
    config = {'format': 1, 'inbox_dsn_ref': old_config['inbox_dsn_ref'],
              'profiles': [{'profile_id': 'live-central', 'label': 'Live ODK Central (project 1)', 'tenant_id': tenant,
                            'origin': origin, 'project_id': PROJECT, 'token_ref': 'central.live', 'allowed_origins': [origin]}],
              'secrets': {old_config['inbox_dsn_ref']: old_config['secrets'][old_config['inbox_dsn_ref']],
                          'central.live': {'file': '/workspace-private/central.token'}},
              'policies': [{'policy_id': 'live-central-test', 'tenant_id': tenant, 'connection_id': connection,
                            'schema_version_id': version, 'allowed_field_keys': sorted(item['field_key'] for item in fields),
                            'policy_reference': 'User-approved live ODK Central test (26C-L); test project data only.'}],
              'validator': {'java_path': '/if_work/.if-tools/linux-validator/jdk4py/java-runtime/bin/java',
                            'jar_path': '/if_work/.if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar',
                            'jar_sha256': '92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3'}}
    (private/'operator.json').write_text(json.dumps(config, indent=2)+'\n')
    meta = {'files': verified['files'], 'host_snapshot_path': str(snapshot), 'database': database, 'source_database': parent,
            'private': str(private), 'origin': origin, 'central_project': PROJECT, 'tenant_id': tenant,
            'connection_id': connection, 'schema_id': schema, 'schema_version_id': version, 'design_id': fixture['design'],
            'design_name': fixture['design_name'], 'target_id': fixture['target'], 'target_code': fixture['target_code'],
            'project_id': fixture['project'], 'coordinator_id': coordinator, 'collector_id': accounts['accounts']['collector']['id'],
            'reviewer_id': accounts['accounts']['reviewer']['id'], 'target_schema_head': 'if_collection_0004', 'main_written': False,
            'token_in_metadata': False}
    (ROOT/'.if-tools/live-central/current.json').write_text(json.dumps(meta, indent=2)+'\n')
    (EVIDENCE/'live-source.json').write_text(json.dumps({k: v for k, v in meta.items() if k != 'files'}, indent=2)+'\n')
    (ROOT/'.if-tools/live-central.env').write_text('IF_LC_SOURCE='+snapshot.as_posix()+'\nIF_LC_ROOT='+ROOT.as_posix()
        + '\nIF_LC_TOOLS='+(ROOT/'.if-tools').as_posix()+'\nIF_LC_REPORTS='+REPORTS.as_posix()
        + '\nIF_LC_PRIVATE='+private.as_posix()+'\n')
    print(json.dumps({'database': database, 'connection_id': connection, 'schema_version_id': version, 'origin': origin}))


if __name__ == '__main__':
    assert re.fullmatch(r'https://[a-z0-9.-]+/?', sys.argv[1])
    prepare(sys.argv[1])
