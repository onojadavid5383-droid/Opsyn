"""Fresh browser clone, private synthetic accounts; never modify the source DB."""
import hashlib
import importlib.util
import json
from pathlib import Path
import socket
from uuid import UUID, uuid4

ROOT=Path(__file__).resolve().parents[4]
REPORTS=ROOT/'docs/reports/infrastructure-implementation'
EVIDENCE=REPORTS/'evidence/IF-4B.22'


def prepare():
    assert not (EVIDENCE/'browser-source.json').exists(), 'Preserve existing browser fixtures.'
    verified=json.loads((REPORTS/'evidence/IF-4B.21/corrected-source.json').read_text())
    counts=json.loads((REPORTS/'evidence/IF-4B.21/restored-counts.json').read_text())
    assert counts['tests_run']==7 and counts['failures']==counts['errors']==counts['skipped']==0
    for name,digest in verified['files'].items():
        assert hashlib.sha256((Path(verified['host_snapshot_path'])/name).read_bytes()).hexdigest()==digest
    for port in (18091,5178):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',port))
    previous=json.loads((ROOT/'.if-tools/discovery-ui/current.json').read_text())
    parent=previous['database']
    assert parent.startswith('if_discovery_') and len(parent)==len('if_discovery_')+16
    label=uuid4().hex[:16]
    database='if_brief_'+label
    private=ROOT/'.if-tools/brief-browser'/label/'browser'
    private.mkdir(parents=True,exist_ok=False)
    spec=importlib.util.spec_from_file_location('recovery',Path(__file__).with_name('rehearse_recovery.py'))
    recovery=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    recovery.sql('postgres','CREATE DATABASE '+recovery.ident(database)+' TEMPLATE '+recovery.ident(parent))
    previous_private=Path(previous['private'])
    for name in ('browser-credentials.json','provider.token','operator.json','provider-state.json'):
        (private/name).write_bytes((previous_private/name).read_bytes())
    (private/'raw.dsn').write_text((previous_private/'raw.dsn').read_text().replace('/'+parent,'/'+database))
    state=json.loads((private/'provider-state.json').read_text())
    entry=next(value for value in state['entries'] if value['case']=='rejection')
    work=str(UUID(entry['work_id']))
    connection=str(UUID(entry['connection_id']))
    ready=json.loads(recovery.sql(database,f"""SELECT json_build_object(
        'target_still_matches',a.updated_at=w.base_updated_at AND a.deployment_id=w.deployment_id,
        'package_open',d.status='IN_PROGRESS','active',w.active,
        'configured',EXISTS(SELECT 1 FROM fc_inbox.intake_bindings b WHERE b.work_item_id=w.id))
        FROM fc_inbox.work_items w JOIN net_assets a ON a.id=w.target_id
        JOIN deployments d ON d.id=w.deployment_id WHERE w.id='{work}'"""))
    assert all(ready.values()), 'Use an unchanged eligible assignment; never rewrite its baseline.'
    recovery.sql(database,f"UPDATE fc_inbox.connections SET active=true WHERE id='{connection}'")
    for value in state['entries']:
        value.update(provider_failure=False,form_granted=True)
    (private/'provider-state.json').write_text(json.dumps(state,indent=2)+'\n')
    metadata={**verified,'database':database,'private':str(private),'source_database':parent,
              'backend_source_manifest':'../IF-4B.21/corrected-source.json',
              'work_id':work,'connection_id':connection,'fixture_ready':ready,
              'browser_schema_head':'0130','development_or_production_changed':False}
    (EVIDENCE/'browser-source.json').write_text(json.dumps(metadata,indent=2)+'\n')
    current=ROOT/'.if-tools/brief-browser/current.json'
    current.parent.mkdir(parents=True,exist_ok=True)
    current.write_text(json.dumps(metadata,indent=2)+'\n')
    (ROOT/'.if-tools/brief-browser.env').write_text('IF_WORKSPACE_SOURCE='+Path(verified['host_snapshot_path']).as_posix()
        +'\nIF_WORKSPACE_ROOT='+ROOT.as_posix()+'\nIF_WORKSPACE_TOOLS='+(ROOT/'.if-tools').as_posix()
        +'\nIF_WORKSPACE_REPORTS='+REPORTS.as_posix()+'\nIF_WORKSPACE_BROWSER_PRIVATE='+private.as_posix()+'\n')
    print(json.dumps({'fresh_browser_database':database,'unchanged_target_verified':True,'private_accounts_reused':True,
                      'source_database_changed':False,'backend_files':len(verified['files'])}))


if __name__=='__main__':
    prepare()
