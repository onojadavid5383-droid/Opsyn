"""Stale-reference fix (25 Nov): same capture as prepare_security.py plus the reissue delta; one fresh 0130 clone per stage.

`capture`: every other field_collection file must already equal main (the 25A copy is in main).
`clone <label>`: clone the verified 0130 template; the verifier upgrades it in-container.
"""
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/backend')
REPORTS = ROOT/'docs/reports/infrastructure-implementation'
TEMPLATE_EVIDENCE = REPORTS/'evidence/IF-4B.24/head-0134'
EVIDENCE = REPORTS/'evidence/IF-reissue-references'
FC = 'app/modules/field_collection/'
OWNED = [FC+n for n in ('central.py', 'readiness.py', 'router.py', 'api_contracts.py', 'issuance.py',
                        'collector_identity.py', 'setup_qr.py', 'installation_v0004.py',
                        'migrations/versions/if_collection_0004.py',
                        # security review + live-test fixes
                        'media_guard.py', 'receipts.py', 'deployment_bridge.py', 'discovery_page.py',
                        # stale-reference fix (forms filled before an App User replacement)
                        'reissue.py', 'intake_values.py', 'intake.py', 'discovery.py', 'workspace.py')]
TESTS = ['tests/unit/test_field_collection_ingestion_attacks.py', 'tests/unit/test_field_collection_receipts.py',
         'tests/unit/test_field_collection_intake.py', 'tests/unit/test_field_collection_discovery.py',
         'tests/unit/test_field_collection_onboarding.py', 'tests/unit/test_field_collection_central.py',
         'tests/integration/test_field_collection_onboarding_db.py', 'tests/integration/test_field_collection_intake_db.py',
         'tests/integration/test_field_collection_inbox_db.py', 'tests/integration/test_field_collection_discovery_db.py',
         'tests/integration/test_field_collection_workspace_db.py', 'tests/integration/test_field_collection_delivery_db.py',
         'tests/integration/test_field_collection_issuance_db.py', 'tests/integration/test_field_collection_api_db.py',
         'tests/integration/test_field_collection_bridge_db.py']
TOP = ('main.py', 'alembic.ini')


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
    paths = {MAIN/n for n in TOP}
    for folder in ('app', 'alembic', 'scripts'):
        paths.update(p for p in (MAIN/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts
                     and p.suffix in ('.py', '.sql', '.json', '.ini'))
    blobs = {p.relative_to(MAIN).as_posix(): p.read_bytes() for p in sorted(paths)}
    live = {n: sha(v) for n, v in blobs.items()}
    drift = []
    for path in sorted((ROOT/'backend'/FC).rglob('*.py')):
        name = path.relative_to(ROOT/'backend').as_posix()
        if '__pycache__' not in path.parts and name not in OWNED and live.get(name) != sha(path.read_bytes()):
            drift.append(name)
    assert not drift, ('Unreviewed field_collection drift between worktree and main', drift)
    # if_collection_0004 is already in main (after 0139); later main revisions (0140, 0141, ...) follow it.
    assert FC+'migrations/versions/if_collection_0004.py' in blobs, 'if_collection_0004 must already be in main'
    assert FC+'migrations/versions/if_collection_0003.py' in blobs
    for name in OWNED:
        blobs[name] = (ROOT/'backend'/name).read_bytes()
    source = ROOT/'.if-tools/reissue'/uuid4().hex[:16]/'source'
    for name, value in blobs.items():
        (source/name).parent.mkdir(parents=True, exist_ok=True)
        (source/name).write_bytes(value)
    assert live == {n: sha((MAIN/n).read_bytes()) for n in live}, 'Main changed during capture.'
    meta = {'files': {n: sha(v) for n, v in blobs.items()}, 'host_snapshot_path': str(source), 'owned_delta': OWNED,
            'owned_delta_sha256': {n: sha(blobs[n]) for n in OWNED}, 'main_written': False, 'target_head': 'if_collection_0004',
            'template_database': json.loads((TEMPLATE_EVIDENCE/'backend-source.json').read_text())['source_database']}
    (EVIDENCE/'backend-source.json').write_text(json.dumps(meta, indent=2)+'\n')
    (EVIDENCE/'test-source.json').write_text(json.dumps({n: sha((ROOT/'backend'/n).read_bytes()) for n in TESTS}, indent=2)+'\n')
    (ROOT/'.if-tools/reissue.env').write_text('IF_ONB_SOURCE='+source.as_posix()+'\nIF_ONB_ROOT='+ROOT.as_posix()
        + '\nIF_ONB_TOOLS='+(ROOT/'.if-tools').as_posix()+'\nIF_ONB_REPORTS='+REPORTS.as_posix()+'\n')
    print(json.dumps({'staged_files': len(blobs), 'owned_delta': len(OWNED), 'main_written': False}))


def clone(label):
    assert re.fullmatch(r'[a-z0-9-]{1,40}', label)
    meta = json.loads((EVIDENCE/'backend-source.json').read_text())
    before = json.loads((TEMPLATE_EVIDENCE/'source-database-before.json').read_text())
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
