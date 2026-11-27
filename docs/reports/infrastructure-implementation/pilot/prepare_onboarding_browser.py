"""IF-4B.26C-B browser fixture: the verified IF-4B.26C-A source (main at 0138 + owned delta) (main + owned delta), a fresh
clone of the 23B browser lineage (0130, upgraded to if_collection_0004 in-container), and a private copy of its
synthetic accounts/provider state. Never writes main; the template DB must stay unchanged."""
import copy
import hashlib
import importlib.util
import json
import socket
from pathlib import Path
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[4]
REPORTS = ROOT/'docs/reports/infrastructure-implementation'
EVIDENCE = REPORTS/'evidence/IF-4B.26C-B/browser'


def sha(value):
    return hashlib.sha256(value).hexdigest()


def recovery():
    spec = importlib.util.spec_from_file_location('recovery', Path(__file__).with_name('rehearse_recovery.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prepare():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    assert not (EVIDENCE/'browser-source.json').exists(), 'Preserve previous browser fixtures.'
    for port in (18094, 5181):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', port))
    verified = json.loads((REPORTS/'evidence/IF-4B.26C-A/backend-source.json').read_text())
    snapshot = Path(verified['host_snapshot_path'])
    blobs = {name: (snapshot/name).read_bytes() for name in verified['files']}
    assert {n: sha(v) for n, v in blobs.items()} == verified['files'], 'Verified 26C-A source changed.'
    label = uuid4().hex[:16]
    source = snapshot
    tools = recovery()
    previous = json.loads((ROOT/'.if-tools/brief-browser/current.json').read_text())
    parent = previous['database']
    assert parent.startswith('if_brief_') and len(parent) == len('if_brief_')+16
    before = tools.fingerprint(parent)
    database = 'if_assignment_'+label
    tools.sql('postgres', 'CREATE DATABASE '+tools.ident(database)+' TEMPLATE '+tools.ident(parent))
    assert tools.fingerprint(parent) == before and tools.fingerprint(database) == before
    private = ROOT/'.if-tools/onboarding-browser'/label/'browser'
    private.mkdir(parents=True)
    old = Path(previous['private'])
    for name in ('operator.json', 'provider.token', 'provider-state.json'):
        (private/name).write_bytes((old/name).read_bytes())
    (private/'raw.dsn').write_text((old/'raw.dsn').read_text().replace('/'+parent, '/'+database))
    accounts = json.loads((old/'browser-credentials.json').read_text())
    roles = copy.deepcopy(accounts['accounts'])
    accounts['accounts'] = {'coordinator': roles['reviewer'], 'collector': roles['collector'], 'reviewer': roles['observer']}
    (private/'browser-credentials.json').write_text(json.dumps(accounts, indent=2)+'\n')
    state = json.loads((private/'provider-state.json').read_text())
    entry = next(row for row in state['entries'] if row['case'] == 'rejection')
    work = str(UUID(entry['work_id']))
    ready = json.loads(tools.sql(database, f"""SELECT json_build_object('project_id',d.project_id,'owner_id',p.owner_id,
        'design_name',d.name,'open',x.status='IN_PROGRESS')
        FROM fc_inbox.work_items w JOIN designs d ON d.id=w.design_id AND d.tenant_id=w.tenant_id
        JOIN projects p ON p.id=d.project_id AND p.tenant_id=d.tenant_id
        JOIN deployments x ON x.id=w.deployment_id AND x.tenant_id=w.tenant_id WHERE w.id='{work}'"""))
    assert ready['open']
    project = str(UUID(ready['project_id']))
    coordinator = str(UUID(accounts['accounts']['coordinator']['id']))
    tools.sql(database, f"UPDATE projects SET owner_id='{coordinator}' WHERE id='{project}'")
    for row in state['entries']:
        row.update(provider_failure=False, form_granted=True)
    (private/'provider-state.json').write_text(json.dumps(state, indent=2)+'\n')
    meta = {'files': {n: sha(v) for n, v in blobs.items()}, 'host_snapshot_path': str(source), 'database': database,
            'source_database': parent, 'source_fingerprint_unchanged': True, 'private': str(private),
            'design_id': entry['design_id'], 'design_name': ready['design_name'], 'project_id': project,
            'coordinator_id': coordinator, 'fixture_original_owner': ready['owner_id'], 'target_id': entry['target_id'],
            'target_code': entry['target_code'], 'connection_id': entry['connection_id'], 'schema_head_before': '0130',
            'target_schema_head': 'if_collection_0004',
            'collector_id': accounts['accounts']['collector']['id'], 'main_written': False}
    (EVIDENCE/'browser-source.json').write_text(json.dumps(meta, indent=2)+'\n')
    (ROOT/'.if-tools/onboarding-browser/current.json').write_text(json.dumps(meta, indent=2)+'\n')
    (ROOT/'.if-tools/onboarding-browser.env').write_text('IF_OB_SOURCE='+source.as_posix()+'\nIF_OB_ROOT='+ROOT.as_posix()
        + '\nIF_OB_TOOLS='+(ROOT/'.if-tools').as_posix()+'\nIF_OB_REPORTS='+REPORTS.as_posix()
        + '\nIF_OB_PRIVATE='+private.as_posix()+'\n')
    print(json.dumps({'database': database, 'backend_files': len(blobs), 'main_written': False}))


if __name__ == '__main__':
    prepare()
