"""U32 into main's suite: `capture` (host) stages main's current backend read-only + the new test file; `clone <label>`
(host) makes one fresh 0130-template clone; in-container `upgrade <label>` upgrades it to main's head and `run <label>`
runs pytest exactly as main's gate does (field collection NOT configured), on the new file and main's own sweep."""
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

NEW = 'tests/integration/test_tenant_sweep_field_collection.py'
SWEEP = 'tests/integration/test_tenant_sweep_api.py'


def sha(value):
    return hashlib.sha256(value).hexdigest()


def host_paths():
    root = Path(__file__).resolve().parents[4]
    return root, Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/backend'), \
        root/'docs/reports/infrastructure-implementation/evidence/U32'


def capture():
    root, main, evidence = host_paths()
    evidence.mkdir(parents=True, exist_ok=True)
    assert not (evidence/'backend-source.json').exists(), 'Preserve previous captures.'
    paths = {main/n for n in ('main.py', 'alembic.ini', 'pytest.ini', 'pyproject.toml') if (main/n).exists()}
    for folder in ('app', 'alembic', 'scripts', 'tests'):
        paths.update(p for p in (main/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts
                     and p.suffix in ('.py', '.sql', '.json', '.ini', '.csv', '.geojson'))
    blobs = {p.relative_to(main).as_posix(): p.read_bytes() for p in sorted(paths)}
    live = {n: sha(v) for n, v in blobs.items()}
    assert NEW not in blobs, 'The U32 test is already in main.'
    blobs[NEW] = (root/'backend'/NEW).read_bytes()
    source = root/'.if-tools/u32'/uuid4().hex[:16]/'source'
    for name, value in blobs.items():
        (source/name).parent.mkdir(parents=True, exist_ok=True)
        (source/name).write_bytes(value)
    assert live == {n: sha((main/n).read_bytes()) for n in live}, 'Main changed during capture.'
    meta = {'files': {n: sha(v) for n, v in blobs.items()}, 'host_snapshot_path': str(source), 'owned_delta': [NEW],
            'owned_delta_sha256': {NEW: sha(blobs[NEW])}, 'main_written': False,
            'template_database': json.loads((root/'docs/reports/infrastructure-implementation/evidence/IF-4B.24/head-0134/'
                                             'backend-source.json').read_text())['source_database']}
    (evidence/'backend-source.json').write_text(json.dumps(meta, indent=2)+'\n')
    (root/'.if-tools/u32.env').write_text('IF_SWEEP_SOURCE='+source.as_posix()+'\nIF_SWEEP_ROOT='+root.as_posix()
        + '\nIF_SWEEP_TOOLS='+(root/'.if-tools').as_posix()+'\nIF_SWEEP_REPORTS='
        + (root/'docs/reports/infrastructure-implementation').as_posix()+'\n')
    print(json.dumps({'staged_files': len(blobs), 'main_written': False}))


def clone(label):
    root, _, evidence = host_paths()
    spec = importlib.util.spec_from_file_location('recovery', Path(__file__).with_name('rehearse_recovery.py'))
    tools = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tools)
    base = root/'docs/reports/infrastructure-implementation/evidence/IF-4B.24/head-0134'
    before = json.loads((base/'source-database-before.json').read_text())
    parent = json.loads((evidence/'backend-source.json').read_text())['template_database']
    assert tools.fingerprint(parent) == before, 'Template database changed.'
    database = 'if_bridge_'+uuid4().hex[:16]
    tools.sql('postgres', 'CREATE DATABASE '+tools.ident(database)+' TEMPLATE '+tools.ident(parent))
    (evidence/(label+'-clone.json')).write_text(json.dumps({'database': database, 'template': parent}, indent=2)+'\n')
    print(database)


def container(mode, label):
    source, evidence = Path('/workspace-source'), Path('/if-reports/evidence/U32')
    meta = json.loads((evidence/'backend-source.json').read_text())
    assert all(sha((source/n).read_bytes()) == d for n, d in meta['files'].items())
    database = os.environ['IF_SWEEP_DATABASE']
    assert re.fullmatch(r'if_bridge_[0-9a-f]{16}', database)
    credentials = json.loads(Path('/field-tools/inbox-test/credentials.json').read_text())
    admin = 'postgresql+asyncpg://postgres:'+quote(credentials['admin_password'], safe='')+'@if-db:5432/'+database
    env = {**os.environ, 'DATABASE_URL': admin, 'SYSTEM_DATABASE_URL': admin, 'ENVIRONMENT': 'testing',
           'SECRET_KEY': 'ci-test-secret-key-minimum-32-characters-long', 'FIELD_COLLECTION_CONFIG_FILE': '',
           'PYTHONPATH': str(source), 'PYTHONDONTWRITEBYTECODE': '1'}
    if mode == 'upgrade':
        code = ("from alembic import command\nfrom alembic.config import Config\nimport sys\nsys.path.insert(0, '/workspace-source')\n"
                "cfg = Config('/workspace-source/alembic.ini')\ncfg.set_main_option('script_location', '/workspace-source/alembic')\n"
                "cfg.attributes['field_collection_application_role'] = 'opsyn_app'\ncommand.upgrade(cfg, 'heads')\n")
        result = subprocess.run([sys.executable, '-c', code], cwd='/tmp', env={**env, 'PYTHONPATH': ''}, capture_output=True, text=True)
        print(result.stdout[-500:], result.stderr[-1500:])
        return result.returncode
    targets = [NEW, SWEEP]
    if mode == 'negative':
        # Negative control: the same probe sent with tenant A's own token must be reported as leaks (test fails).
        copy = Path('/tmp/negative/test_u32_negative.py')
        copy.parent.mkdir(parents=True, exist_ok=True)
        text = (source/NEW).read_text()
        assert text.count("headers=world['b']") == 1
        copy.write_text(text.replace("headers=world['b']", "headers=world['a']"))
        targets = [str(copy), '-p', 'tests.conftest', '--rootdir', str(source), '-c', str(source/'pytest.ini')]
    result = subprocess.run([sys.executable, '-m', 'pytest', *targets, '-p', 'no:cacheprovider', '-v', '-rA', '--tb=short',
                             '--color=no'], cwd=source, env=env, capture_output=True, text=True, check=False)
    value = result.stdout + result.stderr
    for secret in credentials.values():
        value = value.replace(secret, '[REDACTED]')
    (evidence/(label+'-pytest.txt')).write_text(value)
    print(json.dumps({'mode': mode, 'database': database, 'pytest_exit': result.returncode}))
    print(value[-2500:])
    return result.returncode


if __name__ == '__main__':
    if sys.argv[1] == 'capture':
        capture()
    elif sys.argv[1] == 'clone':
        clone(sys.argv[2])
    else:
        raise SystemExit(container(sys.argv[1], sys.argv[2]))
