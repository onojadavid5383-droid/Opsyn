"""Retained issuance scope with real JWT/DB; list-boundary negative control."""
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
REPORTS=Path('/if-reports')
EVIDENCE=REPORTS/'evidence/IF-4B.23B'


def run():
    mode=sys.argv[1]
    assert mode in ('negative','restored')
    meta=json.loads((EVIDENCE/'backend-source.json').read_text())
    database=meta['regression_database']
    assert re.fullmatch(r'if_bridge_[0-9a-f]{16}',database)
    credentials=json.loads(Path('/field-tools/inbox-test/credentials.json').read_text())
    app='postgresql+asyncpg://opsyn_app:'+quote(credentials['app_password'],safe='')+'@if-db:5432/'+database
    raw='postgresql://if_inbox_raw:'+quote(credentials['raw_password'],safe='')+'@if-db:5432/'+database
    os.environ.update(DATABASE_URL=app,SYSTEM_DATABASE_URL=app,IF_RAW_DATABASE_URL=raw,ENVIRONMENT='testing',
        SECRET_KEY='ci-test-secret-key-minimum-32-characters-long',FIELD_COLLECTION_CONFIG_FILE='',IF_DB_HOST='if-db',IF_DB_PORT='5432')

    def hashes():
        return {name:hashlib.sha256((SOURCE/name).read_bytes()).hexdigest() for name in meta['files']}

    assert hashes()==meta['files']
    sys.path.insert(0,str(SOURCE))
    import main  # noqa: F401 -- ORM registration
    sys.path.insert(1,str(ROOT/'backend'))
    sys.path.insert(0,str(ROOT/'backend/tests/unit'))
    sys.path.insert(0,str(ROOT/'backend/tests/integration'))
    from app.modules.field_collection import issuance_workspace
    original=issuance_workspace.can
    names=['test_field_collection_issuance_workspace_db.IssuanceWorkspaceJourney',
        'test_field_collection_assignment_options_db.AssignmentOptionsJourney.test_current_capability_and_project_owner_are_both_required']
    if mode=='negative':
        async def pretend_admin(db,caller,feature):
            return True if feature=='settings.admin' else await original(db,caller,feature)
        issuance_workspace.can=pretend_admin
        names=['test_field_collection_issuance_workspace_db.IssuanceWorkspaceJourney.test_current_owner_capability_and_tenant_boundaries_apply_to_history']
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in names)

    class Progress(unittest.TextTestResult):
        def startTest(self,test):
            super().startTest(test)
            (EVIDENCE/(mode+'-progress.json')).write_text(json.dumps({'started':self.testsRun,
                'current_case':test.id(),'failures':len(self.failures),'errors':len(self.errors)},indent=2)+'\n')

    output=io.StringIO()
    try:
        with redirect_stdout(output),redirect_stderr(output):
            result=unittest.TextTestRunner(stream=output,verbosity=2,resultclass=Progress).run(suite)
    finally:
        issuance_workspace.can=original
    value=output.getvalue()
    for secret in credentials.values():
        value=value.replace(secret,'[REDACTED]')
    (EVIDENCE/(mode+'-tests.txt')).write_text(value)
    counts={'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
            'skipped':len(result.skipped),'database':database,'source_files':len(meta['files']),
            'actual_jwt_restricted_postgis':True,'controlled_central_transport':True}
    (EVIDENCE/(mode+'-counts.json')).write_text(json.dumps(counts,indent=2)+'\n')
    assert hashes()==meta['files']
    print(json.dumps(counts))
    if mode=='negative':
        assert result.testsRun==1 and len(result.failures)==1 and not result.errors and not result.skipped
        assert 'self.assertNotIn(work,' in value,'Negative must fail at scoped-list filtering.'
        return 0
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__=='__main__':
    raise SystemExit(run())
