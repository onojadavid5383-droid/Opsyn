"""Stage reviewed external 0131 over verified 23B; never copy to main here."""
import hashlib
import importlib.util
import json
from pathlib import Path
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[4]
MAIN=Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
REPORTS=ROOT/'docs/reports/infrastructure-implementation'
EVIDENCE=REPORTS/'evidence/IF-4B.24'


def prepare():
    EVIDENCE.mkdir(exist_ok=True)
    assert not (EVIDENCE/'backend-source.json').exists()
    previous=json.loads((REPORTS/'evidence/IF-4B.23B/backend-source.json').read_text())
    assert json.loads((REPORTS/'evidence/IF-4B.23B/static-checks.json').read_text())['browser_journeys_passed']==4
    blobs={name:(Path(previous['host_snapshot_path'])/name).read_bytes() for name in previous['files']}
    assert {name:hashlib.sha256(value).hexdigest() for name,value in blobs.items()}==previous['files']
    readiness='app/modules/field_collection/readiness.py'
    original=blobs[readiness]
    current=(MAIN/'backend'/readiness).read_bytes().replace(b'\r\n',b'\n')
    assert current==original.replace(b"REVISION, 'if_collection_0002', '0130'",b"REVISION, 'if_collection_0002', '0130', '0131'")
    blobs[readiness]=current
    migration='alembic/versions/0131_containment.py'
    assert migration not in blobs
    blobs[migration]=(MAIN/'backend'/migration).read_bytes()
    label=uuid4().hex[:16]
    source=ROOT/'.if-tools/schema-compatibility'/label/'source'
    for name,value in blobs.items():
        path=source/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(value)
    recovery_path=Path(__file__).with_name('rehearse_recovery.py')
    spec=importlib.util.spec_from_file_location('recovery',recovery_path)
    recovery=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    parent=previous['source_database']
    assert parent.startswith('if_discovery_') and len(parent)==len('if_discovery_')+16
    before=recovery.fingerprint(parent)
    assert before['head']==['0130']
    database='if_bridge_'+label
    recovery.sql('postgres','CREATE DATABASE '+recovery.ident(database)+' TEMPLATE '+recovery.ident(parent))
    assert recovery.fingerprint(parent)==before
    assert recovery.fingerprint(database)==before
    meta={'files':{name:hashlib.sha256(value).hexdigest() for name,value in blobs.items()},
        'host_snapshot_path':str(source),'regression_database':database,'source_database':parent,
        'base_source_manifest':'../IF-4B.23B/backend-source.json','owned_delta':[readiness,migration],
        'schema_head_before':'0130','target_schema_head':'0131','main_code_copied_before_gates':False}
    (EVIDENCE/'backend-source.json').write_text(json.dumps(meta,indent=2)+'\n')
    (EVIDENCE/'source-database-before.json').write_text(json.dumps(before,indent=2)+'\n')
    pointer=ROOT/'.if-tools/schema-compatibility/current.json'
    pointer.parent.mkdir(parents=True,exist_ok=True)
    pointer.write_text(json.dumps(meta,indent=2)+'\n')
    (ROOT/'.if-tools/schema-compatibility.env').write_text('IF_SCHEMA_SOURCE='+source.as_posix()
        +'\nIF_SCHEMA_ROOT='+ROOT.as_posix()+'\nIF_SCHEMA_TOOLS='+(ROOT/'.if-tools').as_posix()
        +'\nIF_SCHEMA_REPORTS='+REPORTS.as_posix()+'\n')
    print(json.dumps({'staged_files':len(blobs),'database':database,'main_code_modified':False,'source_preserved':True}))


if __name__=='__main__':
    prepare()
