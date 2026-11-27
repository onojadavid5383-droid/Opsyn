"""0135 readiness fix: the existing readiness-touching suites, on one fresh clone upgraded to 0135, staged source
(main's current backend + the worktree's readiness.py) and the worktree's tests (read-only).

Unit: test_field_collection_startup. DB: StartupJourney (drift -> refusal codes) and SchemaCompatibilityJourney
with IF_REVIEWED_HEAD=0135.
"""
import io
import json
import os
import re
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from urllib.parse import quote

ROOT = Path('/if_work')
SOURCE = Path('/workspace-source')
EVIDENCE = Path('/if-reports/evidence/IF-4B.26-0135/fix')
HEAD = '0135'
NAMES = ['test_field_collection_startup',
         'test_field_collection_startup_db.StartupJourney',
         'test_field_collection_schema_compatibility_db.SchemaCompatibilityJourney']


def main():
    label = sys.argv[1]
    assert re.fullmatch(r'[a-z0-9-]{1,40}', label)
    database = os.environ['IF_R135_DATABASE']
    assert re.fullmatch(r'if_bridge_[0-9a-f]{16}', database)
    c = json.loads(Path('/field-tools/inbox-test/credentials.json').read_text())
    owner = 'postgresql+asyncpg://postgres:'+quote(c['admin_password'], safe='')+'@if-db:5432/'+database
    app = 'postgresql+asyncpg://opsyn_app:'+quote(c['app_password'], safe='')+'@if-db:5432/'+database
    raw = 'postgresql://if_inbox_raw:'+quote(c['raw_password'], safe='')+'@if-db:5432/'+database
    os.environ.update(ENVIRONMENT='testing', SECRET_KEY='ci-test-secret-key-minimum-32-characters-long',
                      FIELD_COLLECTION_CONFIG_FILE='', IF_DB_HOST='if-db', IF_DB_PORT='5432', IF_REVIEWED_HEAD=HEAD,
                      DATABASE_URL=owner, SYSTEM_DATABASE_URL=owner)
    from alembic import command  # before the staged source, whose alembic/ folder would shadow the package
    from alembic.config import Config
    sys.path.insert(0, str(SOURCE))
    cfg = Config(str(SOURCE/'alembic.ini'))
    cfg.set_main_option('script_location', str(SOURCE/'alembic'))
    cfg.attributes['field_collection_application_role'] = 'opsyn_app'
    if sys.argv[2:] == ['upgrade']:
        # Its own process, like verify_access.py: upgrading here binds the app's settings to the superuser
        # URL, and startup then (correctly) refuses with runtime_role (schema-run1, suite-run1).
        command.upgrade(cfg, HEAD)
        print(json.dumps({'upgraded': HEAD, 'database': database}))
        return 0
    # Settings are read at import: the environment must be complete before `main` loads.
    os.environ.update(DATABASE_URL=app, SYSTEM_DATABASE_URL=app, IF_RAW_DATABASE_URL=raw)
    import main as _main  # noqa: F401 -- real ORM/application registration
    from app.modules.field_collection import readiness
    assert Path(readiness.__file__).is_relative_to(SOURCE), 'readiness must come from the staged source.'
    assert hasattr(readiness, 'PRE_GRANTS_REVISIONS'), 'staged readiness is not the fix.'
    sys.path.insert(1, str(ROOT/'backend'))
    sys.path.insert(0, str(ROOT/'backend/tests/unit'))
    sys.path.insert(0, str(ROOT/'backend/tests/integration'))
    # `schema`: only the compatibility journey. StartupJourney belongs to verify_bridge.py's harness (application role
    # if_inbox_app, its own test order); under opsyn_app two of its cases cannot hold (suite-run1).
    names = [NAMES[2]] if sys.argv[2:] == ['schema'] else NAMES
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(n) for n in names)
    output = io.StringIO()
    with redirect_stdout(output), redirect_stderr(output):
        result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    value = output.getvalue()
    for secret in c.values():
        value = value.replace(secret, '[REDACTED]')
    (EVIDENCE/(label+'-tests.txt')).write_text(value)
    counts = {'tests_run': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
              'skipped': len(result.skipped), 'database': database, 'schema_head': HEAD}
    (EVIDENCE/(label+'-counts.json')).write_text(json.dumps(counts, indent=2)+'\n')
    print(json.dumps(counts))
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == '__main__':
    raise SystemExit(main())
