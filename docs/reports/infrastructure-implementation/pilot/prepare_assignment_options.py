"""Capture bounded coordinator choices over the verified package source."""
import hashlib
import importlib.util
import json
from pathlib import Path
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[4]
MAIN=Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
REPORTS=ROOT/'docs/reports/infrastructure-implementation'
EVIDENCE=REPORTS/'evidence/IF-4B.23A'


def prepare():
    EVIDENCE.mkdir(exist_ok=True)
    assert not (EVIDENCE/'backend-source.json').exists(), 'Preserve existing captures.'
    previous=json.loads((REPORTS/'evidence/IF-4B.21/corrected-source.json').read_text())
    owned=['app/modules/field_collection/'+name for name in ('assignment_options.py','issuance.py','router.py')]
    for name in owned:
        destination=MAIN/'backend'/name
        if name in previous['files']:
            assert hashlib.sha256(destination.read_bytes()).hexdigest()==previous['files'][name],name
        else:
            assert not destination.exists(),name
    blobs={name:(Path(previous['host_snapshot_path'])/name).read_bytes() for name in previous['files']}
    assert {name:hashlib.sha256(value).hexdigest() for name,value in blobs.items()}==previous['files']
    for name in owned:
        blobs[name]=(ROOT/'backend'/name).read_bytes()
    label=uuid4().hex[:16]
    source=ROOT/'.if-tools/assignment-options'/label/'source'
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
        destination=MAIN/'backend'/name
        destination.write_bytes(blobs[name])
        copied['backend/'+name]=hashes[name]
    test=ROOT/'backend/tests/integration/test_field_collection_assignment_options_db.py'
    destination=MAIN/'backend/contract_tests/field_collection'/test.name
    assert not destination.exists()
    destination.write_bytes(test.read_bytes())
    copied[destination.relative_to(MAIN).as_posix()]=hashlib.sha256(destination.read_bytes()).hexdigest()
    meta={'files':hashes,'host_snapshot_path':str(source),'regression_database':database,
          'source_database':parent,'base_source_manifest':'../IF-4B.21/corrected-source.json',
          'owned_delta':owned,'schema_head':'0130','uncommitted_source':True,
          'schema_dependency_or_development_production_change':False}
    (EVIDENCE/'backend-source.json').write_text(json.dumps(meta,indent=2)+'\n')
    (EVIDENCE/'copied-files.json').write_text(json.dumps(copied,indent=2)+'\n')
    current=ROOT/'.if-tools/assignment-options/current.json'
    current.parent.mkdir(parents=True,exist_ok=True)
    current.write_text(json.dumps(meta,indent=2)+'\n')
    (ROOT/'.if-tools/assignment-options.env').write_text('IF_WORKSPACE_SOURCE='+source.as_posix()
        +'\nIF_WORKSPACE_ROOT='+ROOT.as_posix()+'\nIF_WORKSPACE_TOOLS='+(ROOT/'.if-tools').as_posix()
        +'\nIF_WORKSPACE_REPORTS='+REPORTS.as_posix()+'\n')
    print(json.dumps({'source_files':len(hashes),'copied_files':len(copied),'database':database,'prior_captures_preserved':True}))


if __name__=='__main__':
    prepare()
