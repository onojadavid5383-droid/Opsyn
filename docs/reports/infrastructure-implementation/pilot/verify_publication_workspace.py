#!/usr/bin/env python3
"""Regression-check existing connection/workspace APIs with actual restricted roles."""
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
REPORTS = Path('/if-reports')
EVIDENCE = REPORTS / 'evidence/IF-4B.20A'
TOOLS = Path('/field-tools')


def run():
    metadata = json.loads((REPORTS / 'evidence/IF-4B.20A/backend-source.json').read_text())
    database = metadata['regression_database']
    retry = EVIDENCE / 'regression-retry-database.json'
    if retry.exists():
        database = json.loads(retry.read_text())['database']
    if not re.fullmatch(r'if_bridge_[0-9a-f]{16}', database):
        raise RuntimeError('Only the fresh recorded regression clone may be tested.')
    credentials = json.loads((TOOLS / 'inbox-test/credentials.json').read_text())
    app = 'postgresql+asyncpg://opsyn_app:' + quote(credentials['app_password'], safe='') + '@if-db:5432/' + database
    raw = 'postgresql://if_inbox_raw:' + quote(credentials['raw_password'], safe='') + '@if-db:5432/' + database
    os.environ.update(DATABASE_URL=app, SYSTEM_DATABASE_URL=app, IF_RAW_DATABASE_URL=raw,
        ENVIRONMENT='testing', SECRET_KEY='ci-test-secret-key-minimum-32-characters-long', FIELD_COLLECTION_CONFIG_FILE='',
        IF_DB_HOST='if-db', IF_DB_PORT='5432')
    def hashes():
        return {name: hashlib.sha256((SOURCE / name).read_bytes()).hexdigest() for name in metadata['files']}
    assert hashes() == metadata['files']
    sys.path.insert(0, str(SOURCE))
    import main  # noqa: F401 -- registers real ORM models, without lifespan
    sys.path.insert(1, str(ROOT / 'backend'))
    sys.path.insert(0, str(ROOT / 'backend/tests/unit'))
    sys.path.insert(0, str(ROOT / 'backend/tests/integration'))
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in (
        'test_field_collection_publication_workspace_db.PublicationWorkspaceJourney',))
    output = io.StringIO()
    with redirect_stdout(output), redirect_stderr(output):
        result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    value = output.getvalue()
    for password in credentials.values():
        value = value.replace(password, '[REDACTED]')
    (EVIDENCE / 'api-tests.txt').write_text(value)
    counts = {'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'skipped':len(result.skipped)}
    (EVIDENCE / 'api-counts.json').write_text(json.dumps(counts, indent=2) + '\n')
    assert hashes() == metadata['files']
    (EVIDENCE / 'backend-source-reused.json').write_text(json.dumps({'database':database,
        'source_manifest':'../IF-4B.20A/backend-source.json','verified_files':len(metadata['files']),
        'schema_head':'0130','source_unchanged':True,'migrations_applied_this_phase':False},indent=2)+'\n')
    print(json.dumps(counts))
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == '__main__':
    raise SystemExit(run())
