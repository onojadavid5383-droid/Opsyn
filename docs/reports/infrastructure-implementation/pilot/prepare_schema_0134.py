"""IF-4B.24 retarget: capture main's full backend at 0134 read-only; clone a disposable 0130 DB.

Never writes to main. Field-collection source must equal verified 23B except the
reviewed readiness revision list, which must also equal the canonical worktree.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
REPORTS = ROOT/'docs/reports/infrastructure-implementation'
EVIDENCE = REPORTS/'evidence/IF-4B.24/head-0134'
CHAIN = ['0130', '0131', '0132', '0133', '0134']
READINESS = 'app/modules/field_collection/readiness.py'


def sha(value):
    return hashlib.sha256(value).hexdigest()


def prepare():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    assert not (EVIDENCE/'backend-source.json').exists(), 'Preserve previous captures.'
    previous = json.loads((REPORTS/'evidence/IF-4B.23B/backend-source.json').read_text())
    backend = MAIN/'backend'
    fc = [name for name in previous['files'] if name.startswith('app/modules/field_collection/')]
    drift = [name for name in fc if name != READINESS and sha((backend/name).read_bytes()) != previous['files'][name]]
    assert not drift, drift
    assert (backend/READINESS).read_bytes() == (ROOT/'backend'/READINESS).read_bytes(), 'Readiness parity lost.'
    files = {backend/name for name in previous['files']}
    for folder in ('app', 'alembic', 'scripts'):
        files.update(path for path in (backend/folder).rglob('*.py') if '__pycache__' not in path.parts)
    blobs = {path.relative_to(backend).as_posix(): path.read_bytes() for path in sorted(files)}
    for revision in CHAIN[1:]:
        assert any(name.startswith('alembic/versions/'+revision+'_') for name in blobs), revision
    hashes = {name: sha(value) for name, value in blobs.items()}
    label = uuid4().hex[:16]
    source = ROOT/'.if-tools/schema-0134'/label/'source'
    for name, value in blobs.items():
        path = source/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
    assert hashes == {name: sha((backend/name).read_bytes()) for name in hashes}, 'Live input changed during capture.'
    spec = importlib.util.spec_from_file_location('recovery', Path(__file__).with_name('rehearse_recovery.py'))
    recovery = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    parent = previous['source_database']
    assert parent.startswith('if_discovery_') and len(parent) == len('if_discovery_')+16
    before = recovery.fingerprint(parent)
    assert before['head'] == ['0130']
    database = 'if_bridge_'+label
    recovery.sql('postgres', 'CREATE DATABASE '+recovery.ident(database)+' TEMPLATE '+recovery.ident(parent))
    assert recovery.fingerprint(parent) == before
    assert recovery.fingerprint(database) == before
    meta = {'files': hashes, 'host_snapshot_path': str(source), 'regression_database': database,
            'source_database': parent, 'base_source_manifest': '../../IF-4B.23B/backend-source.json',
            'external_inputs': sorted(name for name in hashes if hashes[name] != previous['files'].get(name)),
            'schema_head_before': '0130', 'target_schema_head': '0134', 'chain': CHAIN,
            'test_image': 'opsyn-if-tests:pinned', 'main_written': False}
    (EVIDENCE/'backend-source.json').write_text(json.dumps(meta, indent=2)+'\n')
    (EVIDENCE/'source-database-before.json').write_text(json.dumps(before, indent=2)+'\n')
    (ROOT/'.if-tools/schema-0134.env').write_text('IF_SCHEMA_SOURCE='+source.as_posix()
        + '\nIF_SCHEMA_ROOT='+ROOT.as_posix()+'\nIF_SCHEMA_TOOLS='+(ROOT/'.if-tools').as_posix()
        + '\nIF_SCHEMA_REPORTS='+REPORTS.as_posix()+'\n')
    print(json.dumps({'captured': len(hashes), 'external_inputs': len(meta['external_inputs']),
                      'database': database, 'main_written': False}))


if __name__ == '__main__':
    prepare()
