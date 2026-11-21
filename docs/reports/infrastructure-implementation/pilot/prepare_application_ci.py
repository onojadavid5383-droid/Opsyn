#!/usr/bin/env python3
"""Fresh clean backend copy and generated CI databases in the owned test cluster."""
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')


def prepare():
    label = uuid4().hex[:16]
    private = ROOT / '.if-tools/application-ci' / label
    backend = private / 'backend'
    backend.mkdir(parents=True)
    source = MAIN / 'backend'
    roots = {'app', 'alembic', 'scripts', 'tests', 'contract_tests'}
    root_files = {'main.py', 'pyproject.toml', 'alembic.ini', '__init__.py', 'requirements.in',
                  'requirements.txt', 'requirements-dev.in', 'requirements-dev.txt', '.env.example'}
    hashes = {}
    for folder, directories, files in os.walk(source):
        relative = Path(folder).relative_to(source)
        directories[:] = [name for name in directories if not name.startswith('.')
            and name not in {'__pycache__', 'node_modules', 'logs'}
            and (relative.parts or name in roots)]
        for name in files:
            path = Path(folder) / name
            if (not relative.parts and name not in root_files
                    or name.startswith('.env') and not name.endswith('.example')
                    or path.suffix in {'.pyc', '.pyo'}):
                continue
            target = backend / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            hashes[path.relative_to(source).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    if (backend / '.env').exists():
        raise RuntimeError('Private dotenv input must never be loaded by CI.')
    credentials = json.loads((ROOT / '.if-tools/inbox-test/credentials.json').read_text())
    database, gis = 'if_application_' + label + '_test', 'if_application_' + label + '_gis_test'
    for name in (database, gis):
        if not re.fullmatch(r'if_application_[0-9a-f]{16}_(?:gis_)?test', name):
            raise RuntimeError('Refusing an unexpected CI database name.')
        for target, sql in (('postgres', 'CREATE DATABASE "' + name + '"'),
                            (name, 'CREATE EXTENSION postgis')):
            result = subprocess.run(['docker', 'exec', 'opsyn-if-inbox-test-db-1', 'psql', '-U', 'postgres',
                                     '-d', target, '-v', 'ON_ERROR_STOP=1', '-c', sql], check=False, capture_output=True, text=True)
            if result.returncode:
                raise RuntimeError('Disposable CI database preparation failed; no existing database was modified.')
    base = 'postgresql+asyncpg://postgres:' + quote(credentials['admin_password'], safe='') + '@if-db:5432/'
    app = 'postgresql+asyncpg://opsyn_app:' + quote(credentials['app_password'], safe='') + '@if-db:5432/'
    values = {'IF_CI_BACKEND': backend.as_posix(), 'IF_CI_PRIVATE': private.as_posix(),
              'IF_CI_TOOLS': (ROOT / '.if-tools').as_posix(),
              'IF_CI_REPORTS': (ROOT / 'docs/reports/infrastructure-implementation').as_posix(),
              'IF_CI_DATABASE_URL': base + database, 'IF_CI_GIS_URL': base + gis,
              'IF_CI_APP_URL': app + database, 'IF_CI_APP_PASSWORD': credentials['app_password']}
    env = ''.join(name + '=' + value + '\n' for name, value in values.items())
    (ROOT / '.if-tools/application-ci.env').write_text(env, encoding='utf-8')
    evidence = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-4B.14'
    (evidence / 'ci-source.json').write_text(json.dumps({'capture_id': label, 'backend': str(backend),
        'source_is_uncommitted_main': True, 'private_dotenv_excluded': True,
        'database': database, 'network_gis_database': gis, 'files': hashes}, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'ci_source_files': len(hashes), 'capture_id': label,
                      'generated_test_databases': 2, 'private_dotenv_excluded': True}))


if __name__ == '__main__':
    prepare()
