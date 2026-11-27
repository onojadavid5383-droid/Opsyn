"""Tenant-sweep gate for IF-4B.25A: capture main's CURRENT backend (post chunk 6.1) read-only,
overlay the four owned field_collection files, and make one fresh disposable clone per run.

`capture` never writes main. Main's field_collection must still equal the verified IF-4B.24
0134 capture apart from the owned delta. `clone <label>` clones the 0130 template; the
verifier upgrades it to 0134.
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
BASE = REPORTS/'evidence/IF-4B.24/head-0134'
EVIDENCE = REPORTS/'evidence/IF-4B.25A/tenant-sweep'
FC = 'app/modules/field_collection/'
OWNED = [FC+name for name in ('assignment_options.py', 'central.py', 'collector_choices.py', 'router.py')]
SWEEP = 'tests/integration/test_tenant_sweep_api.py'
TOP = ('main.py', 'alembic.ini', 'pytest.ini', 'pyproject.toml')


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
    paths = {MAIN/name for name in TOP}
    for folder in ('app', 'alembic', 'scripts', 'tests'):
        paths.update(p for p in (MAIN/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts
                     and p.suffix in ('.py', '.sql', '.json', '.ini'))
    blobs = {p.relative_to(MAIN).as_posix(): p.read_bytes() for p in sorted(paths)}
    assert SWEEP in blobs, 'Sweep test missing from main.'
    # Like-for-like with the 0134 capture, which took field_collection *.py only.
    fc_main = {n: sha(v) for n, v in blobs.items() if n.startswith(FC) and n.endswith('.py')}
    fc_base = {n: d for n, d in base['files'].items() if n.startswith(FC) and n.endswith('.py')}
    assert fc_main == fc_base, 'Main field_collection drifted since the verified 0134 capture.'
    heads = sorted(n for n in blobs if re.match(r'alembic/versions/0\d{3}_', n))
    assert heads[-1].startswith('alembic/versions/0134_'), heads[-1]
    live = {n: sha(v) for n, v in blobs.items()}
    for name in OWNED:
        blobs[name] = (ROOT/'backend'/name).read_bytes()
    source = ROOT/'.if-tools/tenant-sweep'/uuid4().hex[:16]/'source'
    for name, value in blobs.items():
        target = source/name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(value)
    assert live == {n: sha((MAIN/n).read_bytes()) for n in live}, 'Live input changed during capture.'
    changed = sorted(n for n in live if n in base['files'] and live[n] != base['files'][n])
    meta = {'files': {n: sha(v) for n, v in blobs.items()}, 'host_snapshot_path': str(source),
            'owned_delta': OWNED, 'owned_delta_sha256': {n: sha(blobs[n]) for n in OWNED},
            'sweep_test_sha256': live[SWEEP], 'changed_since_0134_capture': changed,
            'new_since_0134_capture': sorted(n for n in live if n not in base['files'] and not n.startswith('tests/')),
            'template_database': base['source_database'], 'schema_head': '0134', 'main_written': False}
    (EVIDENCE/'backend-source.json').write_text(json.dumps(meta, indent=2)+'\n')
    (ROOT/'.if-tools/tenant-sweep.env').write_text('IF_SWEEP_SOURCE='+source.as_posix()
        + '\nIF_SWEEP_ROOT='+ROOT.as_posix()+'\nIF_SWEEP_TOOLS='+(ROOT/'.if-tools').as_posix()
        + '\nIF_SWEEP_REPORTS='+REPORTS.as_posix()+'\n')
    print(json.dumps({'staged_files': len(blobs), 'changed_since_0134': len(changed),
                      'new_since_0134': len(meta['new_since_0134_capture']), 'main_written': False}))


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
