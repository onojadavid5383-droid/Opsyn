"""IF-4B.25A at 0134: verified IF-4B.24 main capture + the owned worktree delta; never writes main.

`capture` stages source once. `clone <label>` makes one fresh disposable 0130 clone per run
(upgraded to 0134 by verify_collectors_0134.py upgrade); the template DB must stay unchanged.
"""
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
REPORTS = ROOT/'docs/reports/infrastructure-implementation'
BASE = REPORTS/'evidence/IF-4B.24/head-0134'
EVIDENCE = REPORTS/'evidence/IF-4B.25A/head-0134'
FC = 'app/modules/field_collection/'
OWNED = [FC+name for name in ('assignment_options.py', 'central.py', 'collector_choices.py', 'router.py')]
TESTS = ['tests/unit/test_field_collection_collectors.py', 'tests/unit/test_field_collection_assignment_paging.py',
         'tests/integration/test_field_collection_collectors_db.py',
         'tests/integration/test_field_collection_assignment_options_db.py',
         'tests/integration/test_field_collection_issuance_workspace_db.py']


def sha(value):
    return hashlib.sha256(value).hexdigest()


def recovery():
    spec = importlib.util.spec_from_file_location('recovery', Path(__file__).with_name('rehearse_recovery.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def capture():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    assert not (EVIDENCE/'backend-source.json').exists(), 'Preserve previous captures.'
    base = json.loads((BASE/'backend-source.json').read_text())
    snapshot = Path(base['host_snapshot_path'])
    blobs = {name: (snapshot/name).read_bytes() for name in base['files']}
    assert {name: sha(value) for name, value in blobs.items()} == base['files'], 'Verified 0134 capture changed.'
    # Only the reviewed owned files may differ from verified main-at-0134 field_collection.
    for path in sorted((ROOT/'backend'/FC).rglob('*.py')):
        name = path.relative_to(ROOT/'backend').as_posix()
        if '__pycache__' not in path.parts and base['files'].get(name) != sha(path.read_bytes()):
            assert name in OWNED, 'Unreviewed field_collection drift: '+name
    for name in OWNED:
        blobs[name] = (ROOT/'backend'/name).read_bytes()
    source = ROOT/'.if-tools/collectors-0134'/uuid4().hex[:16]/'source'
    for name, value in blobs.items():
        target = source/name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(value)
    meta = {'files': {name: sha(value) for name, value in blobs.items()}, 'host_snapshot_path': str(source),
            'owned_delta': OWNED, 'owned_delta_sha256': {name: sha(blobs[name]) for name in OWNED},
            'base_source_manifest': '../../IF-4B.24/head-0134/backend-source.json',
            'template_database': base['source_database'], 'schema_head': '0134', 'main_written': False,
            'test_image': 'opsyn-if-tests:pinned'}
    (EVIDENCE/'backend-source.json').write_text(json.dumps(meta, indent=2)+'\n')
    tests = {name: sha((ROOT/'backend'/name).read_bytes()) for name in TESTS}
    (EVIDENCE/'test-source.json').write_text(json.dumps(tests, indent=2)+'\n')
    (ROOT/'.if-tools/collectors-0134.env').write_text('IF_COLLECTORS_SOURCE='+source.as_posix()
        + '\nIF_COLLECTORS_ROOT='+ROOT.as_posix()+'\nIF_COLLECTORS_TOOLS='+(ROOT/'.if-tools').as_posix()
        + '\nIF_COLLECTORS_REPORTS='+REPORTS.as_posix()+'\n')
    print(json.dumps({'staged_files': len(blobs), 'owned_delta': len(OWNED), 'main_written': False}))


def clone(label):
    assert re.fullmatch(r'[a-z0-9-]{1,40}', label)
    meta = json.loads((EVIDENCE/'backend-source.json').read_text())
    before = json.loads((BASE/'source-database-before.json').read_text())
    tools = recovery()
    parent = meta['template_database']
    assert tools.fingerprint(parent) == before, 'Template database changed.'
    database = 'if_bridge_'+uuid4().hex[:16]
    tools.sql('postgres', 'CREATE DATABASE '+tools.ident(database)+' TEMPLATE '+tools.ident(parent))
    assert tools.fingerprint(database) == before and tools.fingerprint(parent) == before
    (EVIDENCE/(label+'-clone.json')).write_text(json.dumps({'database': database, 'template': parent,
        'fingerprint_equals_0130_template': True}, indent=2)+'\n')
    print(database)


if __name__ == '__main__':
    capture() if sys.argv[1] == 'capture' else clone(sys.argv[2])
