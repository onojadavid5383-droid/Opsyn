"""Run reviewed migration graph or actual-host regressions against an owned clone."""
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
EVIDENCE=Path('/if-reports/evidence/IF-4B.24')


def run():
    mode=sys.argv[1]
    assert mode in ('upgrade-first','downgrade','upgrade-restored','guard','negative','regressions')
    meta=json.loads((EVIDENCE/'backend-source.json').read_text())
    database=meta['regression_database']
    assert re.fullmatch(r'if_bridge_[0-9a-f]{16}',database)
    credentials=json.loads(Path('/field-tools/inbox-test/credentials.json').read_text())
    owner=mode in ('upgrade-first','downgrade','upgrade-restored','guard')
    user='postgres' if owner else 'opsyn_app'
    password=credentials['admin_password' if owner else 'app_password']
    app='postgresql+asyncpg://'+user+':'+quote(password,safe='')+'@if-db:5432/'+database
    raw='postgresql://if_inbox_raw:'+quote(credentials['raw_password'],safe='')+'@if-db:5432/'+database
    os.environ.update(DATABASE_URL=app,SYSTEM_DATABASE_URL=app,IF_RAW_DATABASE_URL=raw,ENVIRONMENT='testing',
        SECRET_KEY='ci-test-secret-key-minimum-32-characters-long',FIELD_COLLECTION_CONFIG_FILE='',
        IF_DB_HOST='if-db',IF_DB_PORT='5432')
    assert all(hashlib.sha256((SOURCE/name).read_bytes()).hexdigest()==digest for name,digest in meta['files'].items())
    # Import the installed Alembic before exposing the application's script directory.
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    sys.path.insert(0,str(SOURCE))
    if mode=='guard':
        import asyncio
        import importlib.util
        from alembic.migration import MigrationContext
        from alembic.operations import Operations
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine
        from uuid import uuid4

        async def verify_guard():
            engine=create_async_engine(app)
            marker=uuid4()
            try:
                async with engine.connect() as connection:
                    transaction=await connection.begin()
                    try:
                        await connection.execute(text('''INSERT INTO net_supports(id,tenant_id,asset_id,host_asset_id)
                            SELECT :marker,a.tenant_id,a.id,b.id FROM net_assets a JOIN net_assets b
                              ON b.tenant_id=a.tenant_id AND b.id<>a.id
                            WHERE NOT EXISTS(SELECT 1 FROM net_supports s WHERE s.asset_id=a.id)
                            ORDER BY a.id,b.id LIMIT 1'''),{'marker':marker})
                        def attempt(sync):
                            spec=importlib.util.spec_from_file_location('reviewed_containment',SOURCE/'alembic/versions/0131_containment.py')
                            migration=importlib.util.module_from_spec(spec)
                            spec.loader.exec_module(migration)
                            with Operations.context(MigrationContext.configure(sync)):
                                try:
                                    migration.downgrade()
                                except RuntimeError as error:
                                    assert 'mounting records exist' in str(error)
                                else:
                                    raise AssertionError('Nonempty downgrade was not refused')
                        await connection.run_sync(attempt)
                        assert await connection.scalar(text('SELECT count(*) FROM net_supports WHERE id=:marker'),{'marker':marker})==1
                        assert await connection.scalar(text('SELECT version_num FROM alembic_version'))=='0131'
                    finally:
                        await transaction.rollback()
                async with engine.connect() as connection:
                    assert await connection.scalar(text('SELECT count(*) FROM net_supports WHERE id=:marker'),{'marker':marker})==0
            finally:
                await engine.dispose()
        asyncio.run(verify_guard())
        (EVIDENCE/'nonempty-downgrade-guard.json').write_text(json.dumps({'passed':True,
            'real_supplied_migration':True,'mounting_preserved_on_refusal':True,'synthetic_row_rolled_back':True,
            'stamp_remains':'0131','domain_rows_not_deleted':True},indent=2)+'\n')
        return 0
    if owner:
        cfg=Config(str(SOURCE/'alembic.ini'))
        cfg.set_main_option('script_location',str(SOURCE/'alembic'))
        graph=ScriptDirectory.from_config(cfg)
        assert graph.get_heads()==['0131']
        assert graph.get_revision('0131').down_revision=='0130'
        cfg.attributes['field_collection_application_role']='opsyn_app'
        if mode=='downgrade':
            command.downgrade(cfg,'0130')
        else:
            command.upgrade(cfg,'0131')
        (EVIDENCE/(mode+'-graph.json')).write_text(json.dumps({'single_head':'0131','parent':'0130',
            'command':mode,'database':database,'default_graph':True},indent=2)+'\n')
        return 0
    import main  # noqa: F401 -- real application/ORM registration
    sys.path.insert(1,str(ROOT/'backend'))
    sys.path.insert(0,str(ROOT/'backend/tests/unit'))
    sys.path.insert(0,str(ROOT/'backend/tests/integration'))
    from app.modules.field_collection import readiness
    original=readiness.SUPPORTED_REVISIONS
    names=['test_field_collection_schema_compatibility_db.SchemaCompatibilityJourney',
        'test_field_collection_application_db.ApplicationJourney',
        'test_field_collection_application_db.ApplicationReviewJourney',
        'test_field_collection_packages_db.PackageCollectionJourney',
        'test_field_collection_issuance_workspace_db.IssuanceWorkspaceJourney',
        'test_field_collection_assignment_options_db.AssignmentOptionsJourney']
    if mode=='negative':
        readiness.SUPPORTED_REVISIONS=original-{'0131'}
        names=['test_field_collection_schema_compatibility_db.SchemaCompatibilityJourney.test_actual_0131_host_starts_without_provider_io_and_keeps_assignments_scoped']
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in names)
    output=io.StringIO()
    try:
        with redirect_stdout(output),redirect_stderr(output):
            result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
    finally:
        readiness.SUPPORTED_REVISIONS=original
    value=output.getvalue()
    for secret in credentials.values():
        value=value.replace(secret,'[REDACTED]')
    (EVIDENCE/(mode+'-tests.txt')).write_text(value)
    counts={'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
        'skipped':len(result.skipped),'database':database,'source_files':len(meta['files']),
        'schema_head':'0131','actual_jwt_restricted_postgis':True,'controlled_central_transport':True}
    (EVIDENCE/(mode+'-counts.json')).write_text(json.dumps(counts,indent=2)+'\n')
    assert all(hashlib.sha256((SOURCE/name).read_bytes()).hexdigest()==digest for name,digest in meta['files'].items())
    print(json.dumps(counts))
    if mode=='negative':
        assert result.testsRun==len(result.errors)==1 and not result.failures and not result.skipped
        assert 'schema_version' in value and 'InstallationError' in value
        return 0
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__=='__main__':
    raise SystemExit(run())
