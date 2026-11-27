"""Stale-reference fix verifier (copy of verify_security.py with its own evidence folder): unit | upgrade | regressions.

migration: 0130 -> ... -> 0135 -> if_collection_0004 (catalog proof for both tables), empty downgrade to 0135 and
re-upgrade, readiness refuses a 0004 stamp without the tables, a nonempty downgrade is refused.
negative: coordinator authority over identities removed in memory -> the self-service/IDOR journey must fail.
Run `upgrade` in its own process before `regressions`/`negative` (an in-process upgrade binds the superuser URL).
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
EVIDENCE = Path('/if-reports/evidence/IF-reissue-references')
HEAD, PARENT = '0142', '0141'  # main's head on 23 Nov (if_collection_0004 is upstream of it)
TABLES = ('collector_identities', 'collector_credential_events')
IDENTITY_UPDATES = ['central_actor_id', 'revoked_at', 'revoked_by', 'state', 'updated_at']
UNIT = ['test_field_collection_ingestion_attacks', 'test_field_collection_receipts', 'test_field_collection_intake',
        'test_field_collection_discovery', 'test_field_collection_onboarding', 'test_field_collection_central']
SUITE = ['test_field_collection_onboarding_db.OnboardingJourney',
         'test_field_collection_intake_db', 'test_field_collection_inbox_db', 'test_field_collection_discovery_db',
         'test_field_collection_workspace_db', 'test_field_collection_api_db', 'test_field_collection_bridge_db',
         'test_field_collection_form_access_db.FormAccessJourney',
         'test_field_collection_delivery_db.DeliveryJourney',
         'test_field_collection_issuance_db',
         'test_field_collection_collectors_db.CollectorChoicesJourney',
         'test_field_collection_schema_compatibility_db.SchemaCompatibilityJourney']
NEGATIVE = ('test_field_collection_onboarding_db.OnboardingJourney.'
            'test_self_service_shows_only_the_callers_own_setup_and_cannot_be_redirected')
TENANT = "(tenant_id = (NULLIF(current_setting('app.tenant_id'::text, true), ''::text))::uuid)"


def holds(meta, tests):
    return (all(hashlib.sha256((SOURCE/n).read_bytes()).hexdigest() == d for n, d in meta['files'].items())
            and all(hashlib.sha256((ROOT/'backend'/n).read_bytes()).hexdigest() == d for n, d in tests.items()))


def urls(credentials, database):
    owner = 'postgresql+asyncpg://postgres:'+quote(credentials['admin_password'], safe='')+'@if-db:5432/'+database
    app = 'postgresql+asyncpg://opsyn_app:'+quote(credentials['app_password'], safe='')+'@if-db:5432/'+database
    raw = 'postgresql://if_inbox_raw:'+quote(credentials['raw_password'], safe='')+'@if-db:5432/'+database
    return owner, app, raw


def config(owner):
    from alembic.config import Config
    os.environ.update(DATABASE_URL=owner, SYSTEM_DATABASE_URL=owner)
    cfg = Config(str(SOURCE/'alembic.ini'))
    cfg.set_main_option('script_location', str(SOURCE/'alembic'))
    cfg.attributes['field_collection_application_role'] = 'opsyn_app'
    return cfg


def migration(credentials, database):
    import asyncpg
    from alembic import command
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
    cfg = config(owner)
    graph = ScriptDirectory.from_config(cfg)
    assert graph.get_heads() == [HEAD], graph.get_heads()
    assert graph.get_revision(HEAD).down_revision == PARENT
    catalog_sql = '''SELECT c.relrowsecurity rls, c.relforcerowsecurity forced,
        (SELECT json_agg(json_build_object('qual',pg_get_expr(p.polqual,p.polrelid),'check',pg_get_expr(p.polwithcheck,p.polrelid),
            'name',p.polname,'cmd',p.polcmd)) FROM pg_policy p WHERE p.polrelid=c.oid) AS policies,
        has_table_privilege('opsyn_app',c.oid,'SELECT') app_select, has_table_privilege('opsyn_app',c.oid,'INSERT') app_insert,
        has_table_privilege('opsyn_app',c.oid,'DELETE') app_delete, has_table_privilege('opsyn_app',c.oid,'TRUNCATE') app_truncate,
        (SELECT array_agg(a.attname::text ORDER BY a.attname) FROM pg_attribute a WHERE a.attrelid=c.oid AND a.attnum>0
            AND has_column_privilege('opsyn_app',c.oid,a.attnum,'UPDATE')) app_updates,
        has_any_column_privilege('if_inbox_raw',c.oid,'SELECT') OR has_any_column_privilege('if_inbox_raw',c.oid,'INSERT') raw_any
        FROM pg_class c WHERE c.oid=to_regclass('fc_inbox.'||$1)'''
    result = {'database': database, 'single_head': HEAD, 'parent': PARENT}
    command.upgrade(cfg, HEAD)
    result['catalog'] = {}
    for table in TABLES:
        row = sql(catalog_sql, table, fetch='row')
        row['policies'] = json.loads(row['policies']) if row['policies'] else []
        row['app_updates'] = list(row['app_updates'] or [])
        result['catalog'][table] = row
    result['unique_indexes'] = sql('''SELECT json_agg(indexname ORDER BY indexname) FROM pg_indexes
        WHERE schemaname='fc_inbox' AND tablename='collector_identities' AND indexdef LIKE 'CREATE UNIQUE%' ''')
    result['unique_indexes'] = json.loads(result['unique_indexes'])  # asyncpg returns json_agg as text
    command.downgrade(cfg, PARENT)
    result['downgrade_empty_dropped'] = sql("""SELECT to_regclass('fc_inbox.collector_identities') IS NULL
        AND to_regclass('fc_inbox.collector_credential_events') IS NULL""")
    result['grants_table_kept'] = sql("SELECT to_regclass('fc_inbox.collector_grants') IS NOT NULL")
    sql(f"UPDATE public.alembic_version SET version_num='{HEAD}'", fetch='exec')
    result['readiness_without_tables'] = asyncio.run(readiness_code(app, raw))
    sql(f"UPDATE public.alembic_version SET version_num='{PARENT}'", fetch='exec')
    result['readiness_at_parent_without_tables'] = asyncio.run(readiness_code(app, raw))
    command.upgrade(cfg, HEAD)
    result['readiness_at_head'] = asyncio.run(readiness_code(app, raw))
    work = sql('''SELECT w.tenant_id,w.connection_id,w.project_id,w.design_id,w.assigned_user_id FROM fc_inbox.work_items w
        LIMIT 1''', fetch='row')
    assert work is not None, 'Template has no work item to reference.'
    sql('''INSERT INTO fc_inbox.collector_identities (id,tenant_id,connection_id,project_id,user_id,design_id,display_tag,
        idempotency_key,request_sha256,created_by) VALUES (gen_random_uuid(),$1,$2,$3,$4,$5,'opsyn-'||md5(random()::text),
        gen_random_uuid(),repeat('0',64),$4)''', work['tenant_id'], work['connection_id'], work['project_id'],
        work['assigned_user_id'], work['design_id'], fetch='exec')
    try:
        sql('''INSERT INTO fc_inbox.collector_identities (id,tenant_id,connection_id,project_id,user_id,design_id,display_tag,
            idempotency_key,request_sha256,created_by) VALUES (gen_random_uuid(),$1,$2,$3,$4,$5,'opsyn-'||md5(random()::text),
            gen_random_uuid(),repeat('0',64),$4)''', work['tenant_id'], work['connection_id'], work['project_id'],
            work['assigned_user_id'], work['design_id'], fetch='exec')
        result['second_current_identity_refused'] = False
    except Exception as error:  # noqa: BLE001
        result['second_current_identity_refused'] = 'if_collector_identities_current' in str(error)
    try:
        command.downgrade(cfg, PARENT)
        result['nonempty_downgrade_refused'] = False
    except RuntimeError as error:
        result['nonempty_downgrade_refused'] = 'history remains' in str(error)
    result['tables_kept_after_refusal'] = sql('SELECT count(*) FROM fc_inbox.collector_identities') == 1
    result['head_after_refusal'] = sql('SELECT version_num FROM public.alembic_version')
    sql('DELETE FROM fc_inbox.collector_identities', fetch='exec')
    checks = {}
    for table, cat in result['catalog'].items():
        policy = cat['policies'][0] if cat['policies'] else {}
        checks[table] = all([cat['rls'], cat['forced'], len(cat['policies']) == 1, policy.get('name') == 'tenant_isolation',
            policy.get('qual') == TENANT, policy.get('check') == TENANT, cat['app_select'], cat['app_insert'],
            not cat['app_delete'], not cat['app_truncate'], not cat['raw_any'],
            cat['app_updates'] == (IDENTITY_UPDATES if table == 'collector_identities' else [])])
    checks.update({
        # The two partial indexes that prevent duplicate App Users (the others back ordinary UNIQUE constraints).
        'unique_indexes': {'if_collector_identities_actor', 'if_collector_identities_current'} <= set(result['unique_indexes']),
        'downgrade_empty_dropped': result['downgrade_empty_dropped'] and result['grants_table_kept'],
        'readiness_refuses_0004_without_tables': result['readiness_without_tables'] == 'schema_shape',
        'readiness_accepts_parent_without_tables': result['readiness_at_parent_without_tables'] == 'ok',
        'readiness_ok_at_head': result['readiness_at_head'] == 'ok',
        'second_current_identity_refused': result['second_current_identity_refused'],
        'nonempty_downgrade_refused': result['nonempty_downgrade_refused'] and result['tables_kept_after_refusal']
            and result['head_after_refusal'] == HEAD,
    })
    result['checks'] = checks
    result['all_checks_pass'] = all(checks.values())
    return result


async def readiness_code(app, raw):
    import asyncpg
    from app.modules.field_collection.readiness import ReadinessError, verify_installation
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    engine = create_async_engine(app)
    connection = await asyncpg.connect(raw)
    try:
        async with engine.connect() as conn, conn.begin():
            async with connection.transaction():
                try:
                    await verify_installation(AsyncSession(bind=conn), connection)
                    return 'ok'
                except ReadinessError as error:
                    return error.code
    finally:
        await connection.close()
        await engine.dispose()


def run():
    mode = sys.argv[1]
    label = sys.argv[2] if len(sys.argv) > 2 else mode
    assert mode in ('unit', 'upgrade', 'migration', 'onboarding', 'regressions', 'negative', 'targeted') and re.fullmatch(r'[a-z0-9-]{1,40}', label)
    meta = json.loads((EVIDENCE/'backend-source.json').read_text())
    tests = json.loads((EVIDENCE/'test-source.json').read_text())
    credentials = json.loads(Path('/field-tools/inbox-test/credentials.json').read_text())
    database = os.environ.get('IF_ONB_DATABASE') or None
    if mode != 'unit':
        assert database and re.fullmatch(r'if_bridge_[0-9a-f]{16}', database)
    os.environ.update(ENVIRONMENT='testing', SECRET_KEY='ci-test-secret-key-minimum-32-characters-long',
                      FIELD_COLLECTION_CONFIG_FILE='', IF_DB_HOST='if-db', IF_DB_PORT='5432', IF_REVIEWED_HEAD=HEAD)
    assert holds(meta, tests)
    from alembic import command  # the library first: the staged source's alembic/ folder would shadow it
    sys.path.insert(0, str(SOURCE))
    if mode == 'upgrade':
        owner, _, _ = urls(credentials, database)
        command.upgrade(config(owner), HEAD)
        print(json.dumps({'mode': mode, 'database': database, 'head': HEAD}))
        return 0
    if mode == 'migration':
        result = migration(credentials, database)
        (EVIDENCE/(label+'.json')).write_text(json.dumps(result, indent=2, default=str)+'\n')
        print(json.dumps({'mode': mode, 'checks': result['checks'], 'all_checks_pass': result['all_checks_pass']}))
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
    from app.modules.field_collection import collector_identity
    assert Path(collector_identity.__file__).is_relative_to(SOURCE), 'Owned code must come from the staged source.'
    import segno
    original = collector_identity._identity_authority
    names = {'unit': [f'tests.unit.{n}' for n in UNIT], 'onboarding': SUITE[:1], 'regressions': SUITE,
             'targeted': ['test_field_collection_onboarding_db.OnboardingJourney.test_reissued_assignment_accepts_only_its_replace_chain_predecessors',
                          'test_field_collection_onboarding_db.OnboardingJourney.test_revoke_is_refused_while_bound_then_replace_revokes_and_lists_reissue'],
             'negative': [NEGATIVE]}[mode]
    if mode == 'unit':
        sys.path.insert(0, str(ROOT))
        os.chdir(str(ROOT/'backend'))
    if mode == 'negative':
        async def anyone(db, caller, identity, *, lock=False):
            return identity['design_id']
        collector_identity._identity_authority = anyone
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in names)
    output = io.StringIO()
    try:
        with redirect_stdout(output), redirect_stderr(output):
            result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    finally:
        collector_identity._identity_authority = original
    value = output.getvalue()
    for secret in credentials.values():
        value = value.replace(secret, '[REDACTED]')
    (EVIDENCE/(label+'-tests.txt')).write_text(value)
    counts = {'mode': mode, 'tests_run': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
              'skipped': len(result.skipped), 'database': database, 'source_files': len(meta['files']), 'schema_head': HEAD,
              'segno': segno.__version__}
    (EVIDENCE/(label+'-counts.json')).write_text(json.dumps(counts, indent=2)+'\n')
    assert holds(meta, tests)
    print(json.dumps(counts))
    if mode == 'negative':
        assert result.testsRun == len(result.failures) == 1 and not result.errors, 'Negative control must fail exactly once.'
        return 0
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == '__main__':
    raise SystemExit(run())
