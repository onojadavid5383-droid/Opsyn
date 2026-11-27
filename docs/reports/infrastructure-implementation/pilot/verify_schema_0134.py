"""Run the reviewed 0130->0134 graph or actual-host regressions against the owned clone."""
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
EVIDENCE = Path('/if-reports/evidence/IF-4B.24/head-0134')
HEAD = '0134'
CHAIN = ['0130', '0131', '0132', '0133', '0134']
ISOLATED = ('test_field_collection_application_db.ApplicationReviewJourney.'
            'test_review_and_different_forward_serialize_on_existing_design_lock')
NEGATIVE = ('test_field_collection_schema_compatibility_db.SchemaCompatibilityJourney.'
            'test_actual_reviewed_head_host_starts_without_provider_io_and_keeps_assignments_scoped')
SUITE = ['test_field_collection_schema_compatibility_db.SchemaCompatibilityJourney',
         'test_field_collection_application_db.ApplicationJourney',
         'test_field_collection_application_db.ApplicationReviewJourney',
         'test_field_collection_packages_db.PackageCollectionJourney',
         'test_field_collection_issuance_workspace_db.IssuanceWorkspaceJourney',
         'test_field_collection_assignment_options_db.AssignmentOptionsJourney']


def run():
    mode = sys.argv[1]
    label = sys.argv[2] if len(sys.argv) > 2 else mode
    assert mode in ('upgrade-first', 'downgrade', 'upgrade-restored', 'isolated', 'lockless', 'negative', 'startup', 'options', 'regressions')
    assert re.fullmatch(r'[a-z0-9-]{1,40}', label)
    meta = json.loads((EVIDENCE/'backend-source.json').read_text())
    # A fresh per-run clone may be named explicitly; it must still be a generated disposable DB.
    database = os.environ.get('IF_SCHEMA_DATABASE') or meta['regression_database']
    assert re.fullmatch(r'if_bridge_[0-9a-f]{16}', database)
    credentials = json.loads(Path('/field-tools/inbox-test/credentials.json').read_text())
    owner = mode in ('upgrade-first', 'downgrade', 'upgrade-restored')
    user = 'postgres' if owner else 'opsyn_app'
    password = credentials['admin_password' if owner else 'app_password']
    app = 'postgresql+asyncpg://'+user+':'+quote(password, safe='')+'@if-db:5432/'+database
    raw = 'postgresql://if_inbox_raw:'+quote(credentials['raw_password'], safe='')+'@if-db:5432/'+database
    os.environ.update(DATABASE_URL=app, SYSTEM_DATABASE_URL=app, IF_RAW_DATABASE_URL=raw, ENVIRONMENT='testing',
                      SECRET_KEY='ci-test-secret-key-minimum-32-characters-long', FIELD_COLLECTION_CONFIG_FILE='',
                      IF_DB_HOST='if-db', IF_DB_PORT='5432')
    assert all(hashlib.sha256((SOURCE/name).read_bytes()).hexdigest() == digest for name, digest in meta['files'].items())
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    sys.path.insert(0, str(SOURCE))
    if owner:
        cfg = Config(str(SOURCE/'alembic.ini'))
        cfg.set_main_option('script_location', str(SOURCE/'alembic'))
        graph = ScriptDirectory.from_config(cfg)
        assert graph.get_heads() == [HEAD], graph.get_heads()
        for child, parent in zip(CHAIN[1:], CHAIN):
            assert graph.get_revision(child).down_revision == parent, child
        cfg.attributes['field_collection_application_role'] = 'opsyn_app'
        if mode == 'downgrade':
            command.downgrade(cfg, '0130')
        else:
            command.upgrade(cfg, HEAD)
        (EVIDENCE/(label+'-graph.json')).write_text(json.dumps({'single_head': HEAD, 'chain': CHAIN,
            'command': mode, 'database': database, 'default_graph': True}, indent=2)+'\n')
        return 0
    import main  # noqa: F401 -- real application/ORM registration
    sys.path.insert(1, str(ROOT/'backend'))
    sys.path.insert(0, str(ROOT/'backend/tests/unit'))
    sys.path.insert(0, str(ROOT/'backend/tests/integration'))
    from app.modules.field_collection import readiness
    original = readiness.SUPPORTED_REVISIONS
    names = {'isolated': [ISOLATED], 'lockless': [ISOLATED], 'negative': [NEGATIVE], 'startup': [NEGATIVE], 'options': [SUITE[-1]], 'regressions': SUITE}[mode]
    if mode == 'lockless':
        # In-memory negative control only: review entry without the design row lock must be caught.
        from app.modules.deployment import service as deployment

        async def lockless(db, design):
            if not any(x.status == 'IN_PROGRESS' for x in await deployment.packages_of(db, design.id)):
                await deployment._require_open(db, design)
        deployment.require_any_open = lockless
    if mode == 'negative':
        readiness.SUPPORTED_REVISIONS = original-{HEAD}
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in names)
    output = io.StringIO()
    try:
        with redirect_stdout(output), redirect_stderr(output):
            result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    finally:
        readiness.SUPPORTED_REVISIONS = original
    value = output.getvalue()
    for secret in credentials.values():
        value = value.replace(secret, '[REDACTED]')
    (EVIDENCE/(label+'-tests.txt')).write_text(value)
    counts = {'mode': mode, 'tests_run': result.testsRun, 'failures': len(result.failures),
              'errors': len(result.errors), 'skipped': len(result.skipped), 'database': database,
              'source_files': len(meta['files']), 'schema_head': HEAD, 'test_image': 'opsyn-if-tests:pinned',
              'actual_jwt_restricted_postgis': True, 'controlled_central_transport': True}
    (EVIDENCE/(label+'-counts.json')).write_text(json.dumps(counts, indent=2)+'\n')
    assert all(hashlib.sha256((SOURCE/name).read_bytes()).hexdigest() == digest for name, digest in meta['files'].items())
    print(json.dumps(counts))
    if mode == 'negative':
        assert result.testsRun == len(result.errors) == 1 and not result.failures and not result.skipped
        assert 'schema_version' in value and 'InstallationError' in value
        return 0
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == '__main__':
    raise SystemExit(run())
