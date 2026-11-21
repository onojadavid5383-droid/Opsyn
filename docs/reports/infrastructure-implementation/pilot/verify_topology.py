#!/usr/bin/env python3
"""Production-mode role topology on a disposable clone; never a deployment."""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

import asyncpg
import httpx
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

TOOLS = Path('/field-tools')
REPORTS = Path('/if-reports')
EVIDENCE = REPORTS / 'evidence/IF-4B.16'
SOURCE = Path('/application-source')
META = json.loads((TOOLS / 'topology/current.json').read_text())
PRIVATE = TOOLS / META['private_relative']
SECRETS = json.loads((PRIVATE / 'credentials.json').read_text())
CREDS = json.loads((TOOLS / 'inbox-test/credentials.json').read_text())
DATABASE = META['database']
if not re.fullmatch(r'if_topology_[0-9a-f]{16}', DATABASE):
    raise RuntimeError('Only generated topology databases are supported.')


def dsn(user, password, *, sqlalchemy=False):
    return ('postgresql+asyncpg' if sqlalchemy else 'postgresql') + '://' + user + ':' + quote(password, safe='') + '@if-db:5432/' + DATABASE


def configure(case):
    application = ('postgres', CREDS['admin_password']) if case == 'unsafe-app' else ('opsyn_app', CREDS['app_password'])
    system = ('if_inbox_app', CREDS['app_password']) if case == 'unsafe-system' else (SECRETS['system_role'], SECRETS['system_password'])
    os.environ.update(DATABASE_URL=dsn(*application, sqlalchemy=True), SYSTEM_DATABASE_URL=dsn(*system, sqlalchemy=True),
        ENVIRONMENT='production', SECRET_KEY=SECRETS['secret_key'], DEBUG='false', FIELD_COLLECTION_CONFIG_FILE='')
    sys.path.insert(0, str(SOURCE))


@contextlib.asynccontextmanager
async def asgi_lifespan(app):
    incoming, outgoing = asyncio.Queue(), asyncio.Queue()
    task = asyncio.create_task(app({'type': 'lifespan', 'asgi': {'version': '3.0', 'spec_version': '2.0'},
        'state': {}}, incoming.get, outgoing.put))
    await incoming.put({'type': 'lifespan.startup'})
    event = await asyncio.wait_for(outgoing.get(), 55)
    if event['type'] != 'lifespan.startup.complete':
        await task
        raise AssertionError('Actual ASGI startup failed.')
    try:
        yield
    finally:
        await incoming.put({'type': 'lifespan.shutdown'})
        event = await asyncio.wait_for(outgoing.get(), 20)
        await task
        if event['type'] != 'lifespan.shutdown.complete':
            raise AssertionError('Actual ASGI shutdown failed.')


async def probe(case, *, bypass=False):
    configure(case)
    import main
    from app.core import database as core
    from app.core.security import create_access_token
    from app.modules.field_collection import startup as collection_startup
    from app.modules.field_collection.startup import InstallationError

    owner = await asyncpg.connect(dsn('postgres', CREDS['admin_password']))
    try:
        item = await owner.fetchrow('''SELECT w.id,w.tenant_id,w.assigned_user_id,c.profile_id,c.base_url,c.project_id
            FROM fc_inbox.work_items w JOIN fc_inbox.connections c ON (c.tenant_id,c.id)=(w.tenant_id,w.connection_id)
            JOIN users u ON u.id=w.assigned_user_id AND u.tenant_id=w.tenant_id
            WHERE w.active AND u.is_active AND NOT u.is_deleted ORDER BY w.id LIMIT 1''')
        assert item is not None
        with tempfile.TemporaryDirectory(prefix='if-role-topology-') as directory:
            folder = Path(directory)
            raw = folder / 'raw.dsn'
            raw.write_text(dsn('postgres', CREDS['admin_password']) if case == 'unsafe-raw' else dsn('if_inbox_raw', CREDS['raw_password']))
            token = folder / 'token'
            token.write_text('synthetic-no-outbound-provider-request')
            config = folder / 'operator.json'
            config.write_text(json.dumps({'format': 1, 'inbox_dsn_ref': 'inbox.database',
                'profiles': [{'profile_id': item['profile_id'], 'label': 'Disposable production-mode topology',
                    'tenant_id': str(item['tenant_id']), 'origin': item['base_url'], 'project_id': item['project_id'],
                    'token_ref': 'central.publisher', 'allowed_origins': [item['base_url']]}],
                'secrets': {'inbox.database': {'file': str(raw)}, 'central.publisher': {'file': str(token)}}}))
            with patch.object(main.settings, 'FIELD_COLLECTION_CONFIG_FILE', str(config)):
                app = main.create_app()
            assert main.settings.ENVIRONMENT == 'production' and not main.settings.DEBUG
            assert app.docs_url is None and app.openapi_url is None
            provider_calls = 0
            def forbidden_provider(configuration):
                nonlocal provider_calls
                provider_calls += 1
                raise AssertionError('Topology readiness/read must not contact a provider.')
            app.state.field_collection._adapter_factory = forbidden_provider
            async def no_core_verification():
                return None
            original_preflight = collection_startup.verify_installation
            async def observed_preflight(db, raw_connection):
                try:
                    return await original_preflight(db, raw_connection)
                except Exception as error:
                    original = getattr(error, 'orig', error)
                    match = re.search(r'permission denied for (?:table|schema|function) ([A-Za-z_][A-Za-z0-9_]*)', str(original))
                    print(json.dumps({'preflight_error_type': type(error).__name__,
                        'sqlstate': getattr(original, 'sqlstate', None),
                        'denied_object': match.group(1) if match else None}), flush=True)
                    raise
            with (patch.object(core, 'verify_db_roles', no_core_verification) if bypass else contextlib.nullcontext(),
                  patch.object(collection_startup, 'verify_installation', observed_preflight)):
                if case == 'good':
                    async with asgi_lifespan(app):
                        assert app.state.field_collection.ready
                        async with core.AsyncSessionLocal() as db, db.begin():
                            assert await db.scalar(text('SELECT current_user')) == 'opsyn_app'
                            assert await db.scalar(text('SELECT count(*) FROM users')) == 0
                            assert await db.scalar(text('SELECT version_num FROM public.alembic_version')) == 'if_collection_0002'
                            assert not await db.scalar(text("SELECT has_table_privilege('public.alembic_version','INSERT') OR "
                                "has_table_privilege('public.alembic_version','UPDATE') OR "
                                "has_table_privilege('public.alembic_version','DELETE') OR "
                                "has_table_privilege('public.alembic_version','TRUNCATE')"))
                            assert not await db.scalar(text("SELECT has_table_privilege('public._rls_policy_backup_0107','SELECT')"))
                        async with core.SystemSessionLocal() as db, db.begin():
                            assert await db.scalar(text('SELECT current_user')) == SECRETS['system_role']
                            assert await db.scalar(text('SELECT count(*) FROM users')) > 0
                            assert not await db.scalar(text("SELECT has_schema_privilege('fc_inbox','USAGE')"))
                            try:
                                async with db.begin_nested():
                                    await db.scalar(text('SELECT count(*) FROM fc_inbox.receipts'))
                            except DBAPIError as denied:
                                assert denied.orig.sqlstate == '42501'
                            else:
                                raise AssertionError('Limited system identity can read inbox evidence.')
                            role = (await db.execute(text('''SELECT rolsuper,rolbypassrls,rolcreaterole,rolcreatedb,
                                rolreplication,EXISTS(SELECT 1 FROM pg_auth_members WHERE member=r.oid) AS memberships
                                FROM pg_roles r WHERE rolname=current_user'''))).mappings().one()
                            assert role['rolbypassrls'] and not any(role[key] for key in role if key != 'rolbypassrls')
                        token_value = create_access_token(str(item['assigned_user_id']), extra={'tenant_id': str(item['tenant_id'])})
                        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                base_url='http://topology.test') as http:
                            path = '/api/v1/field-collection/work-items/' + str(item['id'])
                            response = await http.get(path, headers={'Authorization': 'Bearer ' + token_value})
                            assert response.status_code == 200, response.text
                            assert response.json()['data']['id'] == str(item['id'])
                else:
                    expected = {'unsafe-app': ('DATABASE_URL connects as', RuntimeError),
                                'unsafe-system': ('SYSTEM_DATABASE_URL must connect', RuntimeError),
                                'unsafe-raw': ('runtime_role', InstallationError),
                                'missing-binding': ('runtime_grants', InstallationError)}[case]
                    try:
                        async with asgi_lifespan(app):
                            pass
                    except expected[1] as refused:
                        assert expected[0] in str(refused), type(refused).__name__
                    else:
                        raise AssertionError('Unsafe topology admitted: ' + case)
            assert not app.state.field_collection.ready
            assert provider_calls == 0
    finally:
        await owner.close()
        await core.engine.dispose()
        if core.system_engine is not core.engine:
            await core.system_engine.dispose()
    print(json.dumps({'case': case, 'passed': True, 'environment': 'production', 'provider_requests': 0}))


async def bind_roles():
    configure('good')
    from app.modules.field_collection.install_roles import bind_roles as bind
    engine = create_async_engine(dsn('postgres', CREDS['admin_password'], sqlalchemy=True))
    try:
        async with engine.begin() as connection:
            revision = await connection.run_sync(lambda sync: bind(sync, 'opsyn_app', 'if_inbox_raw'))
    finally:
        await engine.dispose()
    (EVIDENCE / 'binding.json').write_text(json.dumps({'revision': revision,
        'application_role': 'opsyn_app', 'inbox_role': 'if_inbox_raw', 'explicit_owner_binding': True}, indent=2) + '\n')


async def media_grant(restore):
    owner = await asyncpg.connect(dsn('postgres', CREDS['admin_password']))
    try:
        await owner.execute('GRANT SELECT ON fc_inbox.media TO opsyn_app' if restore else
                            'REVOKE SELECT ON fc_inbox.media FROM opsyn_app')
    finally:
        await owner.close()


def run_case(case, label=None, *, bypass=False):
    started = time.monotonic()
    arguments = [sys.executable, str(Path(__file__)), '--case', case]
    if bypass:
        arguments.append('--bypass')
    result = subprocess.run(arguments, capture_output=True, text=True, timeout=180, check=False)
    output = result.stdout + result.stderr
    for secret in list(CREDS.values()) + [SECRETS['system_password'], SECRETS['secret_key']]:
        output = output.replace(secret, '[REDACTED]')
    (EVIDENCE / ((label or case) + '.txt')).write_text(output)
    record = {'case': case, 'exit_code': result.returncode, 'duration_seconds': round(time.monotonic() - started, 3)}
    print(json.dumps(record), flush=True)
    return record, output


def main_test():
    if len(sys.argv) >= 3 and sys.argv[1] == '--case':
        asyncio.run(probe(sys.argv[2], bypass='--bypass' in sys.argv[3:]))
        return 0
    snapshot = json.loads((EVIDENCE / 'source-snapshot.json').read_text())
    def hashes():
        return {name: hashlib.sha256((SOURCE / name).read_bytes()).hexdigest() for name in snapshot['files']}
    before = hashes()
    assert before == snapshot['files']
    asyncio.run(bind_roles())
    records = []
    for case in ('good', 'unsafe-app', 'unsafe-system', 'unsafe-raw', 'missing-binding'):
        if case == 'missing-binding':
            asyncio.run(media_grant(False))
        try:
            record, _ = run_case(case)
        finally:
            if case == 'missing-binding':
                asyncio.run(media_grant(True))
        records.append(record)
        (EVIDENCE / 'cases.json').write_text(json.dumps(records, indent=2) + '\n')
        if record['exit_code']:
            return 1
    red, output = run_case('unsafe-system', 'core-role-red', bypass=True)
    if red['exit_code'] != 1 or 'Unsafe topology admitted: unsafe-system' not in output:
        raise RuntimeError('Core role negative proof did not detect the intended bypass.')
    restored, _ = run_case('unsafe-system', 'core-role-restored')
    if restored['exit_code']:
        return 1
    recovered, _ = run_case('good', 'binding-restored')
    if recovered['exit_code']:
        return 1
    assert hashes() == before
    (EVIDENCE / 'summary.json').write_text(json.dumps({'cases_passed': len(records),
        'failures': 0, 'skipped': 0, 'core_negative_and_restored': True,
        'binding_restored_good_startup': True, 'application_mode': 'production',
        'actual_shared_factory': True, 'shared_source_files_unchanged': len(before),
        'database': DATABASE, 'provider_requests': 0, 'production_deployment': False,
        'complete_system_role_privilege_catalog': False, 'unattended_worker_authority': False}, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main_test())
