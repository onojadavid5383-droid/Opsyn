#!/usr/bin/env python3
"""Capture approved-policy read APIs and clone only the disposable test database."""
import hashlib
import importlib.util
import json
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
REPORTS = ROOT / 'docs/reports/infrastructure-implementation'
EVIDENCE = REPORTS / 'evidence/IF-4B.20A'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    EVIDENCE.mkdir(exist_ok=True)
    if (EVIDENCE/'backend-source.json').exists():
        raise RuntimeError('Preserve the existing source capture; create another explicit capture for changes.')
    previous = json.loads((REPORTS/'evidence/IF-4B.19/backend-source.json').read_text())
    owned = ['app/modules/field_collection/'+name for name in (
        'publication_workspace.py','publication_runtime.py','startup.py','router.py')]
    blobs = {}
    for name in sorted(set(previous['files'])|set(owned)):
        if name in owned:
            target = MAIN/'backend'/name
            expected = previous['files'].get(name)
            if target.exists() and sha(target)!=expected:
                raise RuntimeError('Owned destination changed outside this phase: '+name)
        original = ROOT/'backend'/name if name in owned else Path(previous['host_snapshot_path'])/name
        blobs[name] = original.read_bytes()
    test = ROOT/'backend/tests/integration/test_field_collection_publication_workspace_db.py'
    destination = MAIN/'backend/contract_tests/field_collection'/test.name
    assert not destination.exists(), 'Preserve any existing native-test destination.'
    label = uuid4().hex[:16]
    folder = ROOT/'.if-tools/publication-ui'/label
    source = folder/'source'
    hashes = {}
    for name,value in blobs.items():
        target = source/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(value)
        hashes[name] = sha(target)
    spec = importlib.util.spec_from_file_location('recovery_sql',Path(__file__).with_name('rehearse_recovery.py'))
    recovery = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    parent = previous['database']
    assert parent.startswith('if_discovery_') and len(parent)==len('if_discovery_')+16
    database = 'if_bridge_'+label
    recovery.sql('postgres','CREATE DATABASE '+recovery.ident(database)+' TEMPLATE '+recovery.ident(parent))
    copied = {}
    for name in owned:
        target = MAIN/'backend'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(blobs[name])
        copied['backend/'+name] = sha(target)
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_bytes(test.read_bytes())
    copied[destination.relative_to(MAIN).as_posix()] = sha(destination)
    meta = {'files':hashes,'host_snapshot_path':str(source),'regression_database':database,
        'source_database':parent,'owned_delta':owned,'schema_head':'0130',
        'source_base':'IF-4B.19 preserved backend plus approved-publication read APIs',
        'uncommitted_source':True,'development_or_production_changed':False}
    (EVIDENCE/'backend-source.json').write_text(json.dumps(meta,indent=2)+'\n')
    (EVIDENCE/'copied-files.json').write_text(json.dumps(copied,indent=2)+'\n')
    current = ROOT/'.if-tools/publication-ui/current.json'
    current.parent.mkdir(parents=True,exist_ok=True)
    current.write_text(json.dumps(meta,indent=2)+'\n')
    (ROOT/'.if-tools/publication-ui.env').write_text('IF_WORKSPACE_SOURCE='+source.as_posix()
        +'\nIF_WORKSPACE_ROOT='+ROOT.as_posix()+'\nIF_WORKSPACE_TOOLS='+(ROOT/'.if-tools').as_posix()
        +'\nIF_WORKSPACE_REPORTS='+REPORTS.as_posix()+'\n')
    print(json.dumps({'captured_source_files':len(hashes),'copied_files':len(copied),'regression_database':database,
        'prior_captures_preserved':True,'frontend_changed':False}))


if __name__=='__main__':
    prepare()
