"""Actual restricted-role/JWT package contracts; controlled Central transport."""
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

ROOT = Path('/if_work')
SOURCE = Path('/workspace-source')
REPORTS = Path('/if-reports')
EVIDENCE = REPORTS/'evidence/IF-4B.21'


def run():
    mode = sys.argv[1] if len(sys.argv)>1 else 'initial'
    assert mode in ('initial', 'restored', 'regressions', 'negative')
    metadata = json.loads((EVIDENCE/'backend-source.json').read_text())
    retry = EVIDENCE/'corrected-source.json'
    if mode != 'initial' and retry.exists():
        metadata = json.loads(retry.read_text())
    database = metadata['regression_database']
    assert re.fullmatch(r'if_bridge_[0-9a-f]{16}', database)
    credentials = json.loads(Path('/field-tools/inbox-test/credentials.json').read_text())
    app = 'postgresql+asyncpg://opsyn_app:'+quote(credentials['app_password'],safe='')+'@if-db:5432/'+database
    raw = 'postgresql://if_inbox_raw:'+quote(credentials['raw_password'],safe='')+'@if-db:5432/'+database
    os.environ.update(DATABASE_URL=app,SYSTEM_DATABASE_URL=app,IF_RAW_DATABASE_URL=raw,ENVIRONMENT='testing',
                      SECRET_KEY='ci-test-secret-key-minimum-32-characters-long',FIELD_COLLECTION_CONFIG_FILE='',
                      IF_DB_HOST='if-db',IF_DB_PORT='5432')

    def hashes():
        return {name:hashlib.sha256((SOURCE/name).read_bytes()).hexdigest() for name in metadata['files']}

    assert hashes()==metadata['files']
    sys.path.insert(0,str(SOURCE))
    import main  # noqa: F401 -- ORM registration
    sys.path.insert(1,str(ROOT/'backend'))
    sys.path.insert(0,str(ROOT/'backend/tests/unit'))
    sys.path.insert(0,str(ROOT/'backend/tests/integration'))
    names = ['test_field_collection_packages_db.PackageCollectionJourney']
    if mode=='regressions':
        names = ['test_field_collection_'+suffix for suffix in (
            'bridge_db.BridgeDatabaseJourney.test_complete_receipt_is_pending_until_existing_review_accepts',
            'bridge_db.BridgeDatabaseJourney.test_concurrent_requests_dispatch_one_submission_and_evidence_set',
            'delivery_db.DeliveryJourney.test_manual_assignment_brief_capture_forward_and_separate_review',
            'intake_db.IntakeJourney.test_capture_pending_status_forward_replay_and_existing_review',
            'issuance_db.IssuanceJourney.test_issued_assignment_capture_forward_and_separate_review',
            'discovery_db.DiscoveryJourney.test_discover_capture_checkpoint_and_existing_review')]
    original = None
    if mode=='negative':
        from app.modules.field_collection import delivery
        from fastapi import HTTPException
        from app.modules.deployment.service import open_deployment
        original = delivery._package

        async def implicit_package(db, item):
            package = await open_deployment(db,item['design_id'])
            if package is None or package.id!=item['deployment_id'] or package.status!='IN_PROGRESS':
                raise HTTPException(409,'Negative control: implicit other package.')

        delivery._package = implicit_package
        names=['test_field_collection_packages_db.PackageCollectionJourney.test_delivery_discovery_forward_and_review_use_assigned_package']
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in names)
    class Progress(unittest.TextTestResult):
        def startTest(self, test):
            super().startTest(test)
            (EVIDENCE/(mode+'-progress.json')).write_text(json.dumps({
                'started':self.testsRun,'current_case':test.id(),
                'failures':len(self.failures),'errors':len(self.errors)},indent=2)+'\n')

    output=io.StringIO()
    try:
        with redirect_stdout(output),redirect_stderr(output):
            result=unittest.TextTestRunner(stream=output,verbosity=2,resultclass=Progress).run(suite)
    finally:
        if original is not None:
            delivery._package=original
    value=output.getvalue()
    for password in credentials.values():
        value=value.replace(password,'[REDACTED]')
    (EVIDENCE/(mode+'-tests.txt')).write_text(value)
    counts={'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
            'skipped':len(result.skipped),'database':database,'source_files':len(metadata['files']),
            'controlled_central_transport':True,'actual_jwt_and_restricted_postgis':True}
    (EVIDENCE/(mode+'-counts.json')).write_text(json.dumps(counts,indent=2)+'\n')
    assert hashes()==metadata['files']
    print(json.dumps(counts))
    if mode=='negative':
        assert result.testsRun==1 and len(result.failures)==1 and not result.errors and not result.skipped
        return 0
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__=='__main__':
    raise SystemExit(run())
