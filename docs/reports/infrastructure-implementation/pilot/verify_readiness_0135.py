"""0135 readiness review: upgrade one fresh 0130-template clone to main's head (0135), then on that clone:

1. readiness (verify_installation, real opsyn_app + if_inbox_raw sessions) accepts 0135;
2. design_import_keywords: forced RLS, one tenant policy (USING and WITH CHECK on app.tenant_id), app DML, raw nothing;
3. probe: drop fc_inbox.collector_grants (disposable clone) with 0135 stamped -- does readiness still refuse?
Stage `fix` (IF_R135_STAGE, staged readiness.py from the worktree) requires that refusal (schema_shape) and that
the same database stamped back to 0134 -- before the table existed -- is still accepted.
"""
import asyncio
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote

SOURCE = Path('/workspace-source')
STAGE = os.environ.get('IF_R135_STAGE', '')
EVIDENCE = Path('/if-reports/evidence/IF-4B.26-0135')/STAGE
HEAD = '0135'
TENANT = "(tenant_id = (NULLIF(current_setting('app.tenant_id'::text, true), ''::text))::uuid)"


def main():
    label = sys.argv[1]
    assert re.fullmatch(r'[a-z0-9-]{1,40}', label)
    database = os.environ['IF_R135_DATABASE']
    assert re.fullmatch(r'if_bridge_[0-9a-f]{16}', database)
    meta = json.loads((EVIDENCE/'backend-source.json').read_text())
    assert all(hashlib.sha256((SOURCE/n).read_bytes()).hexdigest() == d for n, d in meta['files'].items())
    c = json.loads(Path('/field-tools/inbox-test/credentials.json').read_text())
    owner = 'postgresql+asyncpg://postgres:'+quote(c['admin_password'], safe='')+'@if-db:5432/'+database
    app = 'postgresql+asyncpg://opsyn_app:'+quote(c['app_password'], safe='')+'@if-db:5432/'+database
    raw = 'postgresql://if_inbox_raw:'+quote(c['raw_password'], safe='')+'@if-db:5432/'+database
    direct = owner.replace('postgresql+asyncpg:', 'postgresql:')
    os.environ.update(ENVIRONMENT='testing', SECRET_KEY='ci-test-secret-key-minimum-32-characters-long',
                      FIELD_COLLECTION_CONFIG_FILE='', DATABASE_URL=owner, SYSTEM_DATABASE_URL=owner)
    # Import the library before adding the staged source: its alembic/ folder would shadow the package.
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    sys.path.insert(0, str(SOURCE))
    import asyncpg

    def sql(statement, fetch='val'):
        async def go():
            conn = await asyncpg.connect(direct)
            try:
                if fetch == 'row':
                    row = await conn.fetchrow(statement)
                    return dict(row) if row else None
                return await (conn.fetchval if fetch == 'val' else conn.execute)(statement)
            finally:
                await conn.close()
        return asyncio.run(go())

    cfg = Config(str(SOURCE/'alembic.ini'))
    cfg.set_main_option('script_location', str(SOURCE/'alembic'))
    cfg.attributes['field_collection_application_role'] = 'opsyn_app'
    graph = ScriptDirectory.from_config(cfg)
    result = {'database': database, 'heads': graph.get_heads(),
              'head_parent': graph.get_revision(HEAD).down_revision,
              'start': sql('SELECT version_num FROM alembic_version')}
    command.upgrade(cfg, HEAD)
    result['stamped'] = sql('SELECT version_num FROM alembic_version')
    result['readiness_at_0135'] = asyncio.run(readiness(app, raw))
    row = sql('''SELECT c.relrowsecurity rls, c.relforcerowsecurity forced,
        (SELECT count(*) FROM pg_policy p WHERE p.polrelid=c.oid) policies,
        (SELECT pg_get_expr(p.polqual,p.polrelid) FROM pg_policy p
            WHERE p.polrelid=c.oid AND p.polname='tenant_isolation') qual,
        (SELECT pg_get_expr(p.polwithcheck,p.polrelid) FROM pg_policy p
            WHERE p.polrelid=c.oid AND p.polname='tenant_isolation') chk,
        has_table_privilege('opsyn_app',c.oid,'SELECT,INSERT,UPDATE,DELETE') app_dml,
        has_any_column_privilege('if_inbox_raw',c.oid,'SELECT') OR has_any_column_privilege('if_inbox_raw',c.oid,'INSERT')
          OR has_any_column_privilege('if_inbox_raw',c.oid,'UPDATE') OR has_table_privilege('if_inbox_raw',c.oid,'DELETE')
          AS raw_any
        FROM pg_class c WHERE c.oid=to_regclass('public.design_import_keywords')''', fetch='row')
    result['design_import_keywords'] = row
    result['fc_inbox_tables'] = sql("SELECT count(*) FROM pg_tables WHERE schemaname='fc_inbox'")
    # Probe (disposable clone only): 0135 stamped but the IF-4B.26 table missing.
    sql('DROP TABLE fc_inbox.collector_grants', fetch='exec')
    result['probe_readiness_at_0135_without_collector_grants'] = asyncio.run(readiness(app, raw))
    sql("UPDATE alembic_version SET version_num='0134'", fetch='exec')
    result['readiness_at_0134_without_collector_grants'] = asyncio.run(readiness(app, raw))
    checks = {
        'single_head_0135': result['heads'] == [HEAD] and result['head_parent'] == 'if_collection_0003',
        'upgraded_to_0135': result['stamped'] == HEAD,
        'readiness_ok_at_0135': result['readiness_at_0135'] == 'ok',
        'keywords_forced_rls': bool(row) and row['rls'] and row['forced'] and row['policies'] == 1,
        'keywords_tenant_policy': bool(row) and row['qual'] == TENANT and row['chk'] == TENANT,
        'keywords_app_dml': bool(row) and row['app_dml'],
        'keywords_raw_none': bool(row) and not row['raw_any'],
    }
    if STAGE == 'fix':
        checks['refuses_0135_without_collector_grants'] = (
            result['probe_readiness_at_0135_without_collector_grants'] == 'schema_shape')
        checks['accepts_0134_without_collector_grants'] = result['readiness_at_0134_without_collector_grants'] == 'ok'
    result['stage'] = STAGE
    result['checks'] = checks
    result['all_checks_pass'] = all(checks.values())
    (EVIDENCE/(label+'.json')).write_text(json.dumps(result, indent=2, default=str)+'\n')
    print(json.dumps({'checks': checks, 'probe': result['probe_readiness_at_0135_without_collector_grants']}, indent=2))
    return 0 if result['all_checks_pass'] else 1


async def readiness(app, raw):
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


if __name__ == '__main__':
    raise SystemExit(main())
