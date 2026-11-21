#!/usr/bin/env python3
"""Current workspace API journeys, actual JWT/RBAC/PostGIS and retained media."""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from urllib.parse import quote

ROOT = Path('/if_work')
SOURCE = Path('/workspace-source')
EVIDENCE = Path('/if-reports/evidence/IF-4B.17')
TOOLS = Path('/field-tools')


def run():
    metadata = json.loads((EVIDENCE / 'backend-source.json').read_text())
    database = metadata['database']
    if not re.fullmatch(r'if_workspace_[0-9a-f]{16}', database):
        raise RuntimeError('Only the generated workspace clone may be tested.')
    credentials = json.loads((TOOLS / 'inbox-test/credentials.json').read_text())
    if sys.argv[1:] == ['--migrate']:
        owner = 'postgresql+asyncpg://postgres:' + quote(credentials['admin_password'], safe='') + '@if-db:5432/' + database
        os.environ.update(DATABASE_URL=owner, SYSTEM_DATABASE_URL=owner,
            ENVIRONMENT='testing', SECRET_KEY='ci-test-secret-key-minimum-32-characters-long')
        from alembic import command
        from alembic.config import Config
        from alembic.script import ScriptDirectory
        sys.path.insert(0, str(SOURCE))
        config = Config(str(SOURCE / 'alembic.ini'))
        config.set_main_option('script_location', str(SOURCE / 'alembic'))
        assert ScriptDirectory.from_config(config).get_heads() == ['0130']
        command.upgrade(config, '0130')
        return 0
    migration = subprocess.run([sys.executable, str(Path(__file__)), '--migrate'],
        capture_output=True, text=True, timeout=180, check=False)
    migration_output = migration.stdout + migration.stderr
    for password in credentials.values():
        migration_output = migration_output.replace(password, '[REDACTED]')
    (EVIDENCE / 'migration.txt').write_text(migration_output)
    (EVIDENCE / 'migration.json').write_text(json.dumps({'exit_code': migration.returncode,
        'target': '0130', 'database': database, 'development_or_production_database_modified': False}, indent=2) + '\n')
    if migration.returncode:
        raise RuntimeError('Disposable workspace migration failed; preserve its redacted diagnostic.')
    app = 'postgresql+asyncpg://opsyn_app:' + quote(credentials['app_password'], safe='') + '@if-db:5432/' + database
    raw = 'postgresql://if_inbox_raw:' + quote(credentials['raw_password'], safe='') + '@if-db:5432/' + database
    os.environ.update(DATABASE_URL=app, SYSTEM_DATABASE_URL=app, IF_RAW_DATABASE_URL=raw,
        ENVIRONMENT='testing', SECRET_KEY='ci-test-secret-key-minimum-32-characters-long', FIELD_COLLECTION_CONFIG_FILE='')
    before = {name: hashlib.sha256((SOURCE / name).read_bytes()).hexdigest() for name in metadata['files']}
    assert before == metadata['files']
    sys.path.insert(0, str(SOURCE))
    import main  # noqa: F401 -- loads existing ORM models without running lifespan
    sys.path.insert(1, str(ROOT / 'backend'))
    sys.path.insert(0, str(ROOT / 'backend/tests/unit'))
    sys.path.insert(0, str(ROOT / 'backend/tests/integration'))
    test_name = 'test_field_collection_workspace_db.WorkspaceJourney'
    label = 'api'
    if len(sys.argv) == 3 and sys.argv[1] == '--test':
        if not re.fullmatch(r'test_[a-z0-9_]+', sys.argv[2]):
            raise RuntimeError('Unexpected workspace test name.')
        test_name += '.' + sys.argv[2]
        label = 'api-target'
    suite = unittest.defaultTestLoader.loadTestsFromName(test_name)
    output = io.StringIO()
    with redirect_stdout(output), redirect_stderr(output):
        result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    value = output.getvalue()
    for password in credentials.values():
        value = value.replace(password, '[REDACTED]')
    (EVIDENCE / (label + '-tests.txt')).write_text(value)
    counts = {'tests_run': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors), 'skipped': len(result.skipped)}
    (EVIDENCE / (label + '-counts.json')).write_text(json.dumps(counts, indent=2) + '\n')
    assert before == {name: hashlib.sha256((SOURCE / name).read_bytes()).hexdigest() for name in metadata['files']}
    print(json.dumps(counts), flush=True)
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == '__main__':
    raise SystemExit(run())
