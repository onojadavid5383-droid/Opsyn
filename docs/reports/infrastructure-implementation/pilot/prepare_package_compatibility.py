"""Adopt reviewed package adapters; capture live inputs and clone a disposable DB."""
import hashlib
import importlib.util
import json
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
REPORTS = ROOT / 'docs/reports/infrastructure-implementation'
EVIDENCE = REPORTS / 'evidence/IF-4B.21'


def sha(value):
    return hashlib.sha256(value).hexdigest()


def prepare():
    EVIDENCE.mkdir(exist_ok=True)
    assert not (EVIDENCE/'backend-source.json').exists(), 'Preserve previous captures.'
    previous = json.loads((REPORTS/'evidence/IF-4B.20A/backend-source.json').read_text())
    observed = json.loads((REPORTS/'evidence/IF-4B.20B/live-backend-observations.json').read_text())
    adopted = {}
    for short in ('deployment_bridge.py', 'delivery.py', 'discovery.py', 'intake.py'):
        name = 'app/modules/field_collection/'+short
        canonical, master = ROOT/'backend'/name, MAIN/'backend'/name
        assert sha(canonical.read_bytes()) == previous['files'][name]
        value = master.read_bytes()
        assert sha(value) == observed['external_changes_preserved'][name]['live_sha256']
        canonical.write_bytes(value)
        adopted[name] = sha(value)
    assert (ROOT/'backend/app/modules/field_collection/readiness.py').read_bytes() == (MAIN/'backend/app/modules/field_collection/readiness.py').read_bytes()
    backend = MAIN/'backend'
    files = {backend/name for name in previous['files']}
    for folder in ('app', 'alembic', 'scripts'):
        files.update((backend/folder).rglob('*.py'))
    blobs = {path.relative_to(backend).as_posix():path.read_bytes() for path in sorted(files)}
    hashes = {name:sha(value) for name,value in blobs.items()}
    label = uuid4().hex[:16]
    source = ROOT/'.if-tools/package-compatibility'/label/'source'
    for name,value in blobs.items():
        path = source/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(value)
    assert hashes == {name:sha((backend/name).read_bytes()) for name in hashes}, 'Live input changed during capture.'
    spec = importlib.util.spec_from_file_location('recovery', Path(__file__).with_name('rehearse_recovery.py'))
    recovery = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    parent = previous['source_database']
    assert parent.startswith('if_discovery_') and len(parent)==len('if_discovery_')+16
    database = 'if_bridge_'+label
    assert recovery.sql(parent, 'SELECT version_num FROM alembic_version') == '0130'
    recovery.sql('postgres', 'CREATE DATABASE '+recovery.ident(database)+' TEMPLATE '+recovery.ident(parent))
    test = ROOT/'backend/tests/integration/test_field_collection_packages_db.py'
    destination = MAIN/'backend/contract_tests/field_collection'/test.name
    assert not destination.exists()
    destination.write_bytes(test.read_bytes())
    metadata = {'files':hashes,'host_snapshot_path':str(source),'regression_database':database,'source_database':parent,
                'adopted_master_files':adopted,'schema_head':'0130','uncommitted_source':True,
                'external_inputs_preserved':sorted(name for name in hashes if hashes[name]!=previous['files'].get(name) and name not in adopted),
                'migration_or_development_production_change':False}
    (EVIDENCE/'backend-source.json').write_text(json.dumps(metadata,indent=2)+'\n')
    current=ROOT/'.if-tools/package-compatibility/current.json'
    current.parent.mkdir(parents=True,exist_ok=True)
    current.write_text(json.dumps(metadata,indent=2)+'\n')
    (ROOT/'.if-tools/package-compatibility.env').write_text('IF_WORKSPACE_SOURCE='+source.as_posix()
        +'\nIF_WORKSPACE_ROOT='+ROOT.as_posix()+'\nIF_WORKSPACE_TOOLS='+(ROOT/'.if-tools').as_posix()
        +'\nIF_WORKSPACE_REPORTS='+REPORTS.as_posix()+'\n')
    print(json.dumps({'captured':len(hashes),'adopted':list(adopted),'database':database,'main_patch_preserved':True}))


if __name__=='__main__':
    prepare()
