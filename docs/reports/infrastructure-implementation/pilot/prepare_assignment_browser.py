"""Fresh current-owner coordinator fixture; no source database changes."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import socket
from uuid import UUID, uuid4

ROOT=Path(__file__).resolve().parents[4]
REPORTS=ROOT/'docs/reports/infrastructure-implementation'
EVIDENCE=REPORTS/'evidence/IF-4B.23B'


def prepare():
    assert not (EVIDENCE/'browser-source.json').exists()
    backend=json.loads((EVIDENCE/'backend-source.json').read_text())
    counts=json.loads((EVIDENCE/'restored-counts.json').read_text())
    assert counts['tests_run']==3 and counts['failures']==counts['errors']==counts['skipped']==0
    for name,digest in backend['files'].items():
        assert hashlib.sha256((Path(backend['host_snapshot_path'])/name).read_bytes()).hexdigest()==digest
    for port in (18091,5178):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',port))
    previous=json.loads((ROOT/'.if-tools/brief-browser/current.json').read_text())
    parent=previous['database']
    assert parent.startswith('if_brief_') and len(parent)==len('if_brief_')+16
    label=uuid4().hex[:16]
    database='if_assignment_'+label
    private=ROOT/'.if-tools/assignment-browser'/label/'browser'
    private.mkdir(parents=True,exist_ok=False)
    spec=importlib.util.spec_from_file_location('recovery',Path(__file__).with_name('rehearse_recovery.py'))
    recovery=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    recovery.sql('postgres','CREATE DATABASE '+recovery.ident(database)+' TEMPLATE '+recovery.ident(parent))
    old_private=Path(previous['private'])
    for name in ('operator.json','provider.token','provider-state.json'):
        (private/name).write_bytes((old_private/name).read_bytes())
    (private/'raw.dsn').write_text((old_private/'raw.dsn').read_text().replace('/'+parent,'/'+database))
    accounts=json.loads((old_private/'browser-credentials.json').read_text())
    old=copy.deepcopy(accounts['accounts'])
    accounts['accounts']={'coordinator':old['reviewer'],'collector':old['collector'],'reviewer':old['observer']}
    (private/'browser-credentials.json').write_text(json.dumps(accounts,indent=2)+'\n')
    state=json.loads((private/'provider-state.json').read_text())
    entry=next(row for row in state['entries'] if row['case']=='rejection')
    design=str(UUID(entry['design_id']))
    work=str(UUID(entry['work_id']))
    ready=json.loads(recovery.sql(database,f"""SELECT json_build_object('project_id',d.project_id,'owner_id',p.owner_id,
        'target_matches',a.updated_at=w.base_updated_at AND a.deployment_id=w.deployment_id,
        'open',x.status='IN_PROGRESS','design_name',d.name)
        FROM fc_inbox.work_items w JOIN designs d ON d.id=w.design_id AND d.tenant_id=w.tenant_id
        JOIN projects p ON p.id=d.project_id AND p.tenant_id=d.tenant_id
        JOIN net_assets a ON a.id=w.target_id AND a.tenant_id=w.tenant_id
        JOIN deployments x ON x.id=w.deployment_id AND x.tenant_id=w.tenant_id WHERE w.id='{work}'"""))
    assert ready['target_matches'] and ready['open']
    project=str(UUID(ready['project_id']))
    coordinator=str(UUID(accounts['accounts']['coordinator']['id']))
    recovery.sql(database,f"UPDATE projects SET owner_id='{coordinator}' WHERE id='{project}'")
    for row in state['entries']:
        row.update(provider_failure=False,form_granted=True)
    (private/'provider-state.json').write_text(json.dumps(state,indent=2)+'\n')
    meta={**backend,'database':database,'source_database':parent,'private':str(private),
          'backend_source_manifest':'backend-source.json','design_id':design,'design_name':ready['design_name'],
          'project_id':project,'coordinator_id':coordinator,'fixture_original_owner':ready['owner_id'],
          'target_id':entry['target_id'],'target_code':entry['target_code'],'connection_id':entry['connection_id'],
          'coordinator_role_level':4,'collector_role_level':1,'separate_reviewer_role_level':5,
          'coordinator_assigned_capture_or_review':False,'schema_head':'0130','source_database_changed':False}
    (EVIDENCE/'browser-source.json').write_text(json.dumps(meta,indent=2)+'\n')
    current=ROOT/'.if-tools/assignment-browser/current.json'
    current.parent.mkdir(parents=True,exist_ok=True)
    current.write_text(json.dumps(meta,indent=2)+'\n')
    (ROOT/'.if-tools/assignment-browser.env').write_text('IF_WORKSPACE_SOURCE='+Path(backend['host_snapshot_path']).as_posix()
        +'\nIF_WORKSPACE_ROOT='+ROOT.as_posix()+'\nIF_WORKSPACE_TOOLS='+(ROOT/'.if-tools').as_posix()
        +'\nIF_WORKSPACE_REPORTS='+REPORTS.as_posix()+'\nIF_WORKSPACE_BROWSER_PRIVATE='+private.as_posix()+'\n')
    print(json.dumps({'browser_database':database,'backend_files':len(backend['files']),
        'coordinator_current_owner':True,'coordinator_role_level':4,'source_database_changed':False}))


if __name__=='__main__':
    prepare()
