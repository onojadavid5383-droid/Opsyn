"""Actual coordinator choices/issuance and owner-guard sensitivity proof."""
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
EVIDENCE=REPORTS/'evidence/IF-4B.23A'


def run():
    mode=sys.argv[1]
    assert mode in ('negative','restored')
    meta=json.loads((EVIDENCE/'backend-source.json').read_text())
    database=meta['regression_database']
    retry=EVIDENCE/'regression-retry-database.json'
    if mode=='restored' and retry.exists():
        database=json.loads(retry.read_text())['database']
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
    from app.modules.field_collection import assignment_options
    original=assignment_options._design_authority
    names=['test_field_collection_assignment_options_db.AssignmentOptionsJourney']
    if mode=='negative':
        async def bypass_owner(*args,**kwargs):
            return None
        assignment_options._design_authority=bypass_owner
        names=['test_field_collection_assignment_options_db.AssignmentOptionsJourney.test_current_capability_and_project_owner_are_both_required']
    else:
        names += ['test_field_collection_issuance_db.IssuanceJourney.'+case for case in (
            'test_concurrent_issuance_replay_is_single_and_different_payload_conflicts',
            'test_project_ownership_revoked_during_preflight_is_rechecked',
            'test_issued_assignment_capture_forward_and_separate_review')]
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in names)

    class Progress(unittest.TextTestResult):
        def startTest(self,test):
            super().startTest(test)
            (EVIDENCE/(mode+'-progress.json')).write_text(json.dumps({'started':self.testsRun,
                'current_case':test.id(),'failures':len(self.failures),'errors':len(self.errors)},indent=2)+'\n')

        def addError(self,test,error):
            super().addError(test,error)
            value=self.errors[-1][1]
            for secret in credentials.values():
                value=value.replace(secret,'[REDACTED]')
            value=re.sub(r'eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+','[REDACTED JWT]',value)
            (EVIDENCE/(mode+'-current-error.txt')).write_text(value)

    output=io.StringIO()
    try:
        with redirect_stdout(output),redirect_stderr(output):
            result=unittest.TextTestRunner(stream=output,verbosity=2,resultclass=Progress).run(suite)
    finally:
        assignment_options._design_authority=original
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
        assert "choices('targets',actor=self.engineer)" in value, 'Negative control must fail at the owner boundary.'
        return 0
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__=='__main__':
    raise SystemExit(run())
