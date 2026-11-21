"""Preserve verified choice APIs; add retained coordinator issuance reads."""
import hashlib
import importlib.util
import json
from pathlib import Path
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[4]
MAIN=Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
REPORTS=ROOT/'docs/reports/infrastructure-implementation'
EVIDENCE=REPORTS/'evidence/IF-4B.23B'


def prepare():
    EVIDENCE.mkdir(exist_ok=True)
    assert not (EVIDENCE/'backend-source.json').exists()
    previous=json.loads((REPORTS/'evidence/IF-4B.23A/backend-source.json').read_text())
    assert json.loads((REPORTS/'evidence/IF-4B.23A/static-checks.json').read_text())['coordinator_cases_passed']==4
    owned=['app/modules/field_collection/'+name for name in ('issuance_workspace.py','router.py')]
    for name in owned:
        target=MAIN/'backend'/name
        if name in previous['files']:
            assert hashlib.sha256(target.read_bytes()).hexdigest()==previous['files'][name],name
        else:
            assert not target.exists(),name
    blobs={name:(Path(previous['host_snapshot_path'])/name).read_bytes() for name in previous['files']}
    assert {name:hashlib.sha256(value).hexdigest() for name,value in blobs.items()}==previous['files']
    for name in owned:
        blobs[name]=(ROOT/'backend'/name).read_bytes()
    label=uuid4().hex[:16]
    source=ROOT/'.if-tools/issuance-workspace'/label/'source'
    hashes={}
    for name,value in blobs.items():
        path=source/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(value)
        hashes[name]=hashlib.sha256(value).hexdigest()
    spec=importlib.util.spec_from_file_location('recovery',Path(__file__).with_name('rehearse_recovery.py'))
    recovery=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    parent=previous['source_database']
    assert parent.startswith('if_discovery_') and len(parent)==len('if_discovery_')+16
    database='if_bridge_'+label
    recovery.sql('postgres','CREATE DATABASE '+recovery.ident(database)+' TEMPLATE '+recovery.ident(parent))
    copied={}
    for name in owned:
        target=MAIN/'backend'/name
        target.write_bytes(blobs[name])
        copied['backend/'+name]=hashes[name]
    test=ROOT/'backend/tests/integration/test_field_collection_issuance_workspace_db.py'
    target=MAIN/'backend/contract_tests/field_collection'/test.name
    assert not target.exists()
    target.write_bytes(test.read_bytes())
    copied[target.relative_to(MAIN).as_posix()]=hashlib.sha256(target.read_bytes()).hexdigest()
    meta={'files':hashes,'host_snapshot_path':str(source),'regression_database':database,'source_database':parent,
          'base_source_manifest':'../IF-4B.23A/backend-source.json','owned_delta':owned,'schema_head':'0130',
          'uncommitted_source':True,'schema_dependency_or_development_production_change':False}
    (EVIDENCE/'backend-source.json').write_text(json.dumps(meta,indent=2)+'\n')
    (EVIDENCE/'backend-copied-files.json').write_text(json.dumps(copied,indent=2)+'\n')
    current=ROOT/'.if-tools/issuance-workspace/current.json'
    current.parent.mkdir(parents=True,exist_ok=True)
    current.write_text(json.dumps(meta,indent=2)+'\n')
    (ROOT/'.if-tools/issuance-workspace.env').write_text('IF_WORKSPACE_SOURCE='+source.as_posix()
        +'\nIF_WORKSPACE_ROOT='+ROOT.as_posix()+'\nIF_WORKSPACE_TOOLS='+(ROOT/'.if-tools').as_posix()
        +'\nIF_WORKSPACE_REPORTS='+REPORTS.as_posix()+'\n')
    print(json.dumps({'source_files':len(hashes),'copied_files':len(copied),'database':database,'prior_captures_preserved':True}))


if __name__=='__main__':
    prepare()
