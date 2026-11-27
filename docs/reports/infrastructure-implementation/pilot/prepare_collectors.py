"""Stage source first; clone only after preceding compatibility gates close."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[4]
REPORTS=ROOT/'docs/reports/infrastructure-implementation'
EVIDENCE=REPORTS/'evidence/IF-4B.25A'


def prepare(mode):
    EVIDENCE.mkdir(exist_ok=True)
    prior=json.loads((REPORTS/'evidence/IF-4B.24/backend-source.json').read_text())
    if mode=='capture':
        assert not (EVIDENCE/'backend-source.json').exists()
        blobs={name:(Path(prior['host_snapshot_path'])/name).read_bytes() for name in prior['files']}
        assert {name:hashlib.sha256(value).hexdigest() for name,value in blobs.items()}==prior['files']
        owned=['app/modules/field_collection/'+name for name in ('central.py','router.py','collector_choices.py')]
        for name in owned:
            blobs[name]=(ROOT/'backend'/name).read_bytes()
        source=ROOT/'.if-tools/collectors'/uuid4().hex[:16]/'source'
        for name,value in blobs.items():
            target=source/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(value)
        meta={'files':{name:hashlib.sha256(value).hexdigest() for name,value in blobs.items()},
            'host_snapshot_path':str(source),'owned_delta':owned,'schema_head':'0131',
            'base_source_manifest':'../IF-4B.24/backend-source.json','main_code_copied':False}
        (EVIDENCE/'backend-source.json').write_text(json.dumps(meta,indent=2)+'\n')
        (ROOT/'.if-tools/collectors.env').write_text('IF_COLLECTORS_SOURCE='+source.as_posix()
            +'\nIF_COLLECTORS_ROOT='+ROOT.as_posix()+'\nIF_COLLECTORS_TOOLS='+(ROOT/'.if-tools').as_posix()
            +'\nIF_COLLECTORS_REPORTS='+REPORTS.as_posix()+'\n')
        tests={name:hashlib.sha256((ROOT/'backend'/name).read_bytes()).hexdigest() for name in (
            'tests/unit/test_field_collection_collectors.py','tests/integration/test_field_collection_collectors_db.py')}
        (EVIDENCE/'test-source.json').write_text(json.dumps(tests,indent=2)+'\n')
        print(json.dumps({'staged_files':len(blobs),'main_backend_writes':0,'database_created':False}))
        return
    assert mode=='database'
    assert json.loads((REPORTS/'evidence/IF-4B.24/static-checks.json').read_text())['native_cases_passed']==18
    assert not (EVIDENCE/'database.json').exists()
    spec=importlib.util.spec_from_file_location('recovery',Path(__file__).with_name('rehearse_recovery.py'))
    recovery=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    parent=prior['regression_database']
    assert parent.startswith('if_bridge_') and len(parent)==len('if_bridge_')+16
    before=recovery.fingerprint(parent)
    assert before['head']==['0131']
    database='if_bridge_'+uuid4().hex[:16]
    recovery.sql('postgres','CREATE DATABASE '+recovery.ident(database)+' TEMPLATE '+recovery.ident(parent))
    assert recovery.fingerprint(parent)==before
    assert recovery.fingerprint(database)==before
    (EVIDENCE/'database.json').write_text(json.dumps({'database':database,'source_database':parent,
        'head':'0131','source_preserved':True},indent=2)+'\n')
    print(json.dumps({'database':database,'source_preserved':True,'main_backend_writes':0}))


if __name__=='__main__':
    prepare(sys.argv[1])
