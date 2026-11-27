"""IF-4B.26A verifier: unit | migration | regressions | negative. One fresh clone per DB stage.

migration: 0130 -> 0134 -> if_collection_0003 (catalog proof), downgrade to 0134 (empty) and re-upgrade,
readiness refuses an 0003 stamp without the table, and a nonempty downgrade is refused.
"""
import asyncio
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
EVIDENCE = Path('/if-reports/evidence/IF-4B.26A')
HEAD = 'if_collection_0003'
UNIT = ['test_field_collection_form_access', 'test_field_collection_central', 'test_field_collection_collectors']
SUITE = ['test_field_collection_form_access_db.FormAccessJourney',
         'test_field_collection_delivery_db.DeliveryJourney',
         'test_field_collection_collectors_db.CollectorChoicesJourney',
         'test_field_collection_schema_compatibility_db.SchemaCompatibilityJourney']
OWNER_LOSS = ('test_field_collection_form_access_db.FormAccessJourney.'
              'test_owner_loss_during_provider_io_refuses_and_leaves_the_intent_unresolved')


def holds(meta, tests):
    return (all(hashlib.sha256((SOURCE/n).read_bytes()).hexdigest() == d for n, d in meta['files'].items())
            and all(hashlib.sha256((ROOT/'backend'/n).read_bytes()).hexdigest() == d for n, d in tests.items()))


def urls(credentials, database):
    owner = 'postgresql+asyncpg://postgres:'+quote(credentials['admin_password'], safe='')+'@if-db:5432/'+database
    app = 'postgresql+asyncpg://opsyn_app:'+quote(credentials['app_password'], safe='')+'@if-db:5432/'+database
    raw = 'postgresql://if_inbox_raw:'+quote(credentials['raw_password'], safe='')+'@if-db:5432/'+database
    return owner, app, raw


def migration(credentials, database):
    import asyncpg
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    owner, app, raw = urls(credentials, database)
    direct = owner.replace('postgresql+asyncpg:', 'postgresql:')

    def sql(statement, *args, fetch='val'):
        async def go():
            connection = await asyncpg.connect(direct)
            try:
                if fetch == 'row':
                    row = await connection.fetchrow(statement, *args)
                    return dict(row) if row else None
                return await (connection.fetchval if fetch == 'val' else connection.execute)(statement, *args)
            finally:
                await connection.close()
        return asyncio.run(go())
    os.environ.update(DATABASE_URL=owner, SYSTEM_DATABASE_URL=owner)
    cfg = Config(str(SOURCE/'alembic.ini'))
    cfg.set_main_option('script_location', str(SOURCE/'alembic'))
    cfg.attributes['field_collection_application_role'] = 'opsyn_app'
    graph = ScriptDirectory.from_config(cfg)
    assert graph.get_heads() == [HEAD], graph.get_heads()
    assert graph.get_revision(HEAD).down_revision == '0134'
    catalog_sql = '''SELECT c.relrowsecurity, c.relforcerowsecurity,
        (SELECT json_agg(json_build_object('qual',pg_get_expr(p.polqual,p.polrelid),'check',pg_get_expr(p.polwithcheck,p.polrelid),
            'name',p.polname,'cmd',p.polcmd)) FROM pg_policy p WHERE p.polrelid=c.oid) AS policies,
        has_table_privilege('opsyn_app',c.oid,'SELECT') AS app_select, has_table_privilege('opsyn_app',c.oid,'INSERT') AS app_insert,
        has_table_privilege('opsyn_app',c.oid,'DELETE') AS app_delete,
        (SELECT array_agg(a.attname::text ORDER BY a.attname) FROM pg_attribute a WHERE a.attrelid=c.oid AND a.attnum>0
            AND has_column_privilege('opsyn_app',c.oid,a.attnum,'UPDATE')) AS app_updates,
        has_any_column_privilege('if_inbox_raw',c.oid,'SELECT') OR has_any_column_privilege('if_inbox_raw',c.oid,'INSERT') AS raw_any
        FROM pg_class c WHERE c.oid=to_regclass('fc_inbox.collector_grants')'''
    result = {'database': database, 'single_head': HEAD}
    command.upgrade(cfg, HEAD)
    row = sql(catalog_sql, fetch='row')
    row['policies'] = json.loads(row['policies']) if row['policies'] else []
    row['app_updates'] = list(row['app_updates'] or [])
    result['catalog'] = row
    command.downgrade(cfg, '0134')
    result['downgrade_empty_dropped'] = sql("SELECT to_regclass('fc_inbox.collector_grants') IS NULL")
    sql(f"UPDATE public.alembic_version SET version_num='{HEAD}'", fetch='exec')
    result['readiness_without_table'] = asyncio.run(readiness_code(app, raw))
    sql("UPDATE public.alembic_version SET version_num='0134'", fetch='exec')
    command.upgrade(cfg, HEAD)
    result['readiness_at_head'] = asyncio.run(readiness_code(app, raw))
    work = sql('''SELECT id,tenant_id,connection_id,project_id,form_id,form_version,central_actor_id,assigned_user_id
        FROM fc_inbox.work_items LIMIT 1''', fetch='row')
    assert work is not None, 'Template has no work item to reference.'
    sql('''INSERT INTO fc_inbox.collector_grants (id,tenant_id,work_item_id,connection_id,project_id,form_id,form_version,
        central_actor_id,action,idempotency_key,request_sha256,requested_by) VALUES (gen_random_uuid(),$1,$2,$3,$4,$5,$6,$7,'GRANT',
        gen_random_uuid(),repeat('0',64),$8)''', work['tenant_id'], work['id'], work['connection_id'], work['project_id'],
        work['form_id'], work['form_version'], work['central_actor_id'], work['assigned_user_id'], fetch='exec')
    try:
        command.downgrade(cfg, '0134')
        result['nonempty_downgrade_refused'] = False
    except RuntimeError as error:
        result['nonempty_downgrade_refused'] = 'history remains' in str(error)
    result['table_kept_after_refusal'] = sql('SELECT count(*) FROM fc_inbox.collector_grants') == 1
    result['head_after_refusal'] = sql('SELECT version_num FROM public.alembic_version')
    sql('DELETE FROM fc_inbox.collector_grants', fetch='exec')
    cat = result['catalog']
    policy = cat['policies'][0] if cat['policies'] else {}
    tenant = "(tenant_id = (NULLIF(current_setting('app.tenant_id'::text, true), ''::text))::uuid)"
    checks = [cat['relrowsecurity'], cat['relforcerowsecurity'], len(cat['policies']) == 1, policy.get('qual') == tenant,
              policy.get('check') == tenant, cat['app_select'], cat['app_insert'], not cat['app_delete'],
              cat['app_updates'] == ['outcome', 'resolved_at'], not cat['raw_any'], result['downgrade_empty_dropped'],
              result['readiness_without_table'] == 'schema_shape', result['readiness_at_head'] == 'ok',
              result['nonempty_downgrade_refused'], result['table_kept_after_refusal'], result['head_after_refusal'] == HEAD]
    result['all_checks_pass'] = all(checks)
    return result


async def readiness_code(app, raw):
    import asyncpg
    from app.modules.field_collection.readiness import (
        ReadinessError,
        verify_installation,
    )
    from sqlalchemy.ext.asyncio import create_async_engine
    engine = create_async_engine(app)
    connection = await asyncpg.connect(raw)
    try:
        async with engine.connect() as conn, conn.begin():
            from sqlalchemy.ext.asyncio import AsyncSession
            session = AsyncSession(bind=conn)
            async with connection.transaction():
                try:
                    await verify_installation(session, connection)
                    return 'ok'
                except ReadinessError as error:
                    return error.code
    finally:
        await connection.close()
        await engine.dispose()


def run():
    mode = sys.argv[1]
    label = sys.argv[2] if len(sys.argv) > 2 else mode
    assert mode in ('unit', 'upgrade', 'migration', 'regressions', 'negative') and re.fullmatch(r'[a-z0-9-]{1,40}', label)
    meta = json.loads((EVIDENCE/'backend-source.json').read_text())
    tests = json.loads((EVIDENCE/'test-source.json').read_text())
    credentials = json.loads(Path('/field-tools/inbox-test/credentials.json').read_text())
    database = os.environ.get('IF_ACCESS_DATABASE') or None
    if mode != 'unit':
        assert database and re.fullmatch(r'if_bridge_[0-9a-f]{16}', database)
    os.environ.update(ENVIRONMENT='testing', SECRET_KEY='ci-test-secret-key-minimum-32-characters-long',
                      FIELD_COLLECTION_CONFIG_FILE='', IF_DB_HOST='if-db', IF_DB_PORT='5432', IF_REVIEWED_HEAD=HEAD)
    assert holds(meta, tests)
    from alembic import command
    sys.path.insert(0, str(SOURCE))
    if mode == 'upgrade':
        from alembic.config import Config
        owner, _, _ = urls(credentials, database)
        os.environ.update(DATABASE_URL=owner, SYSTEM_DATABASE_URL=owner)
        cfg = Config(str(SOURCE/'alembic.ini'))
        cfg.set_main_option('script_location', str(SOURCE/'alembic'))
        cfg.attributes['field_collection_application_role'] = 'opsyn_app'
        command.upgrade(cfg, HEAD)
        print(json.dumps({'mode': mode, 'database': database, 'head': HEAD}))
        return 0
    if mode == 'migration':
        result = migration(credentials, database)
        (EVIDENCE/(label+'.json')).write_text(json.dumps(result, indent=2, default=str)+'\n')
        print(json.dumps({'mode': mode, 'all_checks_pass': result['all_checks_pass']}))
        return 0 if result['all_checks_pass'] else 1
    if mode == 'unit':
        app, raw = 'postgresql+asyncpg://unit:unit@127.0.0.1:9/unit', ''
    else:
        _, app, raw = urls(credentials, database)
    # Settings are read at import: the environment must be complete before `main` loads.
    os.environ.update(DATABASE_URL=app, SYSTEM_DATABASE_URL=app, IF_RAW_DATABASE_URL=raw)
    if mode != 'unit':
        import main  # noqa: F401 -- real ORM/application registration
    sys.path.insert(1, str(ROOT/'backend'))
    sys.path.insert(0, str(ROOT/'backend/tests/unit'))
    sys.path.insert(0, str(ROOT/'backend/tests/integration'))
    from app.modules.field_collection import form_access
    assert Path(form_access.__file__).is_relative_to(SOURCE), 'Owned code must come from the staged source.'
    original = form_access._authority
    names = {'unit': [f'tests.unit.{n}' for n in UNIT], 'regressions': SUITE, 'negative': [OWNER_LOSS]}[mode]
    if mode == 'unit':
        sys.path.insert(0, str(ROOT))
        os.chdir(str(ROOT/'backend'))
    if mode == 'negative':
        async def skip_post_io(db, scope, caller_id, design_id, *, lock=False):
            if not lock:
                return await original(db, scope, caller_id, design_id)
        form_access._authority = skip_post_io
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in names)
    output = io.StringIO()
    try:
        with redirect_stdout(output), redirect_stderr(output):
            result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    finally:
        form_access._authority = original
    value = output.getvalue()
    for secret in credentials.values():
        value = value.replace(secret, '[REDACTED]')
    (EVIDENCE/(label+'-tests.txt')).write_text(value)
    counts = {'mode': mode, 'tests_run': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
              'skipped': len(result.skipped), 'database': database, 'source_files': len(meta['files']), 'schema_head': HEAD}
    (EVIDENCE/(label+'-counts.json')).write_text(json.dumps(counts, indent=2)+'\n')
    assert holds(meta, tests)
    print(json.dumps(counts))
    if mode == 'negative':
        assert result.testsRun == len(result.failures) == 1 and not result.errors, 'Negative control must fail exactly once.'
        return 0
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == '__main__':
    raise SystemExit(run())
