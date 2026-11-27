"""IF-4B.25A at 0134: frozen source + owned delta; real JWT/restricted-role/PostGIS; never export tokens.

Modes: unit (no DB), upgrade (owner role, 0130 -> 0134 on the run's own clone), negative
(post-I/O recheck removed in memory; the owner-loss case must fail), regressions.
"""
import hashlib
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
EVIDENCE = Path('/if-reports/evidence/IF-4B.25A/head-0134')
HEAD = '0134'
OWNER_LOSS = ('test_field_collection_collectors_db.CollectorChoicesJourney.'
              'test_owner_loss_during_source_wait_refuses_already_fetched_choices')
UNIT = ['test_field_collection_collectors.CollectorDirectoryContract',
        'test_field_collection_assignment_paging.FilledPaging']
SUITE = ['test_field_collection_collectors_db.CollectorChoicesJourney',
         'test_field_collection_assignment_options_db.AssignmentOptionsJourney',
         'test_field_collection_issuance_workspace_db.IssuanceWorkspaceJourney']


def digests_hold(meta, tests):
    return (all(hashlib.sha256((SOURCE/n).read_bytes()).hexdigest() == d for n, d in meta['files'].items())
            and all(hashlib.sha256((ROOT/'backend'/n).read_bytes()).hexdigest() == d for n, d in tests.items()))


def run():
    mode = sys.argv[1]
    label = sys.argv[2] if len(sys.argv) > 2 else mode
    assert mode in ('unit', 'upgrade', 'negative', 'regressions')
    assert re.fullmatch(r'[a-z0-9-]{1,40}', label)
    meta = json.loads((EVIDENCE/'backend-source.json').read_text())
    tests = json.loads((EVIDENCE/'test-source.json').read_text())
    credentials = json.loads(Path('/field-tools/inbox-test/credentials.json').read_text())
    database = None
    app, raw = 'postgresql+asyncpg://unit:unit@127.0.0.1:9/unit', ''
    if mode != 'unit':
        database = os.environ['IF_COLLECTORS_DATABASE']
        assert re.fullmatch(r'if_bridge_[0-9a-f]{16}', database)
        user = 'postgres' if mode == 'upgrade' else 'opsyn_app'
        password = credentials['admin_password' if mode == 'upgrade' else 'app_password']
        app = 'postgresql+asyncpg://'+user+':'+quote(password, safe='')+'@if-db:5432/'+database
        raw = 'postgresql://if_inbox_raw:'+quote(credentials['raw_password'], safe='')+'@if-db:5432/'+database
    os.environ.update(DATABASE_URL=app, SYSTEM_DATABASE_URL=app, IF_RAW_DATABASE_URL=raw, ENVIRONMENT='testing',
                      SECRET_KEY='ci-test-secret-key-minimum-32-characters-long', FIELD_COLLECTION_CONFIG_FILE='',
                      IF_DB_HOST='if-db', IF_DB_PORT='5432')
    assert digests_hold(meta, tests)
    # Import the alembic library before the source tree (which has its own alembic/ folder) joins sys.path.
    from alembic import command
    from alembic.config import Config
    sys.path.insert(0, str(SOURCE))
    if mode == 'upgrade':
        cfg = Config(str(SOURCE/'alembic.ini'))
        cfg.set_main_option('script_location', str(SOURCE/'alembic'))
        cfg.attributes['field_collection_application_role'] = 'opsyn_app'
        command.upgrade(cfg, HEAD)
        print(json.dumps({'mode': mode, 'database': database, 'head': HEAD}))
        return 0
    if mode != 'unit':
        import main  # noqa: F401 -- real ORM/application registration
    sys.path.insert(1, str(ROOT/'backend'))
    sys.path.insert(0, str(ROOT/'backend/tests/unit'))
    sys.path.insert(0, str(ROOT/'backend/tests/integration'))
    from app.modules.field_collection import collector_choices
    assert Path(collector_choices.__file__).is_relative_to(SOURCE), 'Owned code must come from the staged source.'
    original = collector_choices._recheck
    names = {'unit': UNIT, 'negative': [OWNER_LOSS], 'regressions': SUITE}[mode]
    if mode == 'negative':
        async def omit(*args, **kwargs):
            return None
        collector_choices._recheck = omit
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in names)
    output = io.StringIO()
    try:
        with redirect_stdout(output), redirect_stderr(output):
            result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    finally:
        collector_choices._recheck = original
    value = output.getvalue()
    for secret in credentials.values():
        value = value.replace(secret, '[REDACTED]')
    (EVIDENCE/(label+'-tests.txt')).write_text(value)
    counts = {'mode': mode, 'tests_run': result.testsRun, 'failures': len(result.failures),
              'errors': len(result.errors), 'skipped': len(result.skipped), 'database': database,
              'source_files': len(meta['files']), 'schema_head': HEAD, 'test_image': 'opsyn-if-tests:pinned'}
    (EVIDENCE/(label+'-counts.json')).write_text(json.dumps(counts, indent=2)+'\n')
    assert digests_hold(meta, tests)
    print(json.dumps(counts))
    if mode == 'negative':
        assert result.testsRun == len(result.failures) == 1 and not result.errors and not result.skipped
        assert '403' in value and '200' in value
        return 0
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == '__main__':
    raise SystemExit(run())
