"""Frozen-source collector contracts and real JWT/DB checks; never export tokens."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from urllib.parse import quote

ROOT=Path('/if_work')
SOURCE=Path('/workspace-source')
EVIDENCE=Path('/if-reports/evidence/IF-4B.25A')


def run():
    mode=sys.argv[1]
    assert mode in ('unit','negative','regressions')
    meta=json.loads((EVIDENCE/'backend-source.json').read_text())
    credentials=json.loads(Path('/field-tools/inbox-test/credentials.json').read_text())
    database=None
    app='postgresql+asyncpg://unit:unit@127.0.0.1:9/unit'
    raw=''
    if mode!='unit':
        database=json.loads((EVIDENCE/'database.json').read_text())['database']
        assert re.fullmatch(r'if_bridge_[0-9a-f]{16}',database)
        app='postgresql+asyncpg://opsyn_app:'+quote(credentials['app_password'],safe='')+'@if-db:5432/'+database
        raw='postgresql://if_inbox_raw:'+quote(credentials['raw_password'],safe='')+'@if-db:5432/'+database
    os.environ.update(DATABASE_URL=app,SYSTEM_DATABASE_URL=app,IF_RAW_DATABASE_URL=raw,ENVIRONMENT='testing',
        SECRET_KEY='ci-test-secret-key-minimum-32-characters-long',FIELD_COLLECTION_CONFIG_FILE='',IF_DB_HOST='if-db',IF_DB_PORT='5432')
    assert all(hashlib.sha256((SOURCE/name).read_bytes()).hexdigest()==digest for name,digest in meta['files'].items())
    tests=json.loads((EVIDENCE/'test-source.json').read_text())
    assert all(hashlib.sha256((ROOT/'backend'/name).read_bytes()).hexdigest()==digest for name,digest in tests.items())
    sys.path.insert(0,str(SOURCE))
    if mode!='unit':
        import main  # noqa: F401 -- real ORM/application registration
    sys.path.insert(1,str(ROOT/'backend'))
    sys.path.insert(0,str(ROOT/'backend/tests/unit'))
    sys.path.insert(0,str(ROOT/'backend/tests/integration'))
    from app.modules.field_collection import collector_choices
    original=collector_choices._recheck
    names=['test_field_collection_collectors.CollectorDirectoryContract'] if mode=='unit' else [
        'test_field_collection_collectors_db.CollectorChoicesJourney',
        'test_field_collection_issuance_workspace_db.IssuanceWorkspaceJourney']
    if mode=='negative':
        async def omit(*args,**kwargs):
            return None
        collector_choices._recheck=omit
        names=['test_field_collection_collectors_db.CollectorChoicesJourney.test_owner_loss_during_source_wait_refuses_already_fetched_choices']
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in names)
    output=io.StringIO()
    try:
        with redirect_stdout(output),redirect_stderr(output):
            result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
    finally:
        collector_choices._recheck=original
    value=output.getvalue()
    for secret in credentials.values():
        value=value.replace(secret,'[REDACTED]')
    (EVIDENCE/(mode+'-tests.txt')).write_text(value)
    counts={'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
        'skipped':len(result.skipped),'database':database,'source_files':len(meta['files'])}
    (EVIDENCE/(mode+'-counts.json')).write_text(json.dumps(counts,indent=2)+'\n')
    print(json.dumps(counts))
    if mode=='negative':
        assert result.testsRun==len(result.failures)==1 and not result.errors and not result.skipped
        assert '403' in value and '200' in value
        return 0
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__=='__main__':
    raise SystemExit(run())
