#!/usr/bin/env python3
"""Actual-host and restricted-role recovery contracts against one fresh restore."""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote
from uuid import uuid4

import asyncpg
import httpx
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

TOOLS = Path('/field-tools')
REPORTS = Path('/if-reports')
EVIDENCE = REPORTS / 'evidence/IF-4B.15'
SOURCE = Path('/application-source')
META = json.loads((TOOLS / 'recovery/current.json').read_text())
CREDS = json.loads((TOOLS / 'inbox-test/credentials.json').read_text())
DATABASE = META['restored_database']
if not re.fullmatch(r'if_recovery_[0-9a-f]{16}', DATABASE):
    raise RuntimeError('Refusing a non-recovery target.')


def dsn(user, password, *, sqlalchemy=False):
    return ('postgresql+asyncpg' if sqlalchemy else 'postgresql') + '://' + user + ':' + quote(password, safe='') + '@if-db:5432/' + DATABASE


os.environ.update(DATABASE_URL=dsn('if_inbox_app', CREDS['app_password'], sqlalchemy=True),
    SYSTEM_DATABASE_URL=dsn('if_inbox_app', CREDS['app_password'], sqlalchemy=True),
    ENVIRONMENT='testing', SECRET_KEY='ci-test-secret-key-minimum-32-characters-long',
    OPSYN_APP_DB_PASSWORD=CREDS['app_password'], FIELD_COLLECTION_CONFIG_FILE='')
sys.path.insert(0, str(SOURCE))

import main
from app.core.database import AsyncSessionLocal, engine, system_engine
from app.core.security import create_access_token
from app.modules.field_collection.readiness import verify_installation
from app.modules.field_collection.startup import InstallationError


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


class RecoveryJourney(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.addAsyncCleanup(engine.dispose)
        if system_engine is not engine:
            self.addAsyncCleanup(system_engine.dispose)
        self.owner = await asyncpg.connect(dsn('postgres', CREDS['admin_password']))
        self.addAsyncCleanup(self.owner.close)
        self.raw = await asyncpg.connect(dsn('if_inbox_raw', CREDS['raw_password']))
        self.addAsyncCleanup(self.raw.close)
        self.item = await self.owner.fetchrow('''SELECT w.id,w.tenant_id,w.assigned_user_id,w.reviewer_user_id,
            c.profile_id,c.base_url,c.project_id FROM fc_inbox.work_items w
            JOIN fc_inbox.connections c ON (c.tenant_id,c.id)=(w.tenant_id,w.connection_id)
            JOIN public.users u ON u.id=w.assigned_user_id AND u.tenant_id=w.tenant_id
            WHERE w.active AND u.is_active AND NOT u.is_deleted ORDER BY w.id LIMIT 1''')
        self.assertIsNotNone(self.item, 'Restored source lacks a real active assigned work item.')
        self.directory = tempfile.TemporaryDirectory(prefix='if-recovery-config-')
        self.addCleanup(self.directory.cleanup)
        directory = Path(self.directory.name)
        raw_file = directory / 'inbox.dsn'
        raw_file.write_text(dsn('if_inbox_raw', CREDS['raw_password']))
        token_file = directory / 'provider.token'
        token_file.write_text('synthetic-recovery-no-provider-request')
        config_file = directory / 'operator.json'
        config_file.write_text(json.dumps({'format': 1, 'inbox_dsn_ref': 'inbox.database',
            'profiles': [{'profile_id': self.item['profile_id'], 'label': 'Disposable restore',
                'tenant_id': str(self.item['tenant_id']), 'origin': self.item['base_url'],
                'project_id': self.item['project_id'], 'token_ref': 'central.publisher',
                'allowed_origins': [self.item['base_url']]}],
            'secrets': {'inbox.database': {'file': str(raw_file)}, 'central.publisher': {'file': str(token_file)}}}))
        self.setting = patch.object(main.settings, 'FIELD_COLLECTION_CONFIG_FILE', str(config_file))
        self.setting.start()
        self.addCleanup(self.setting.stop)
        self.app = main.create_app()
        self.provider_calls = 0
        def provider_forbidden(config):
            self.provider_calls += 1
            raise AssertionError('Recovery readiness/read must not contact a provider.')
        self.app.state.field_collection._adapter_factory = provider_forbidden

    def headers(self, actor=None, tenant=None):
        token = create_access_token(str(actor or self.item['assigned_user_id']),
            extra={'tenant_id': str(tenant or self.item['tenant_id'])})
        return {'Authorization': 'Bearer ' + token}

    async def test_01_restored_installation_and_absent_tenant_readiness(self):
        async with AsyncSessionLocal() as db, db.begin(), self.raw.transaction():
            result = await verify_installation(db, self.raw)
            self.assertEqual(result, {'revision': 'if_collection_0002', 'tables_verified': 21, 'separate_roles': True})
            self.assertEqual(await db.scalar(text('SELECT count(*) FROM fc_inbox.receipts')), 0)
            self.assertEqual(await self.raw.fetchval('SELECT count(*) FROM fc_inbox.media'), 0)

    async def test_02_actual_host_jwt_assigned_read_and_unassigned_denial(self):
        route = '/api/v1/field-collection/work-items/' + str(self.item['id'])
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app, raise_app_exceptions=False),
                base_url='http://restore.test') as http:
            self.assertEqual((await http.get(route, headers=self.headers())).status_code, 503)
            async with asgi_lifespan(self.app):
                self.assertTrue(self.app.state.field_collection.ready)
                self.assertEqual((await http.get(route)).status_code, 401)
                response = await http.get(route, headers=self.headers())
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()['data']['id'], str(self.item['id']))
                self.assertEqual((await http.get(route + '/receipts', headers=self.headers())).status_code, 200)
                # The recovered tenant has only its collector/reviewer. Add a
                # third capable identity in the restore, then delete it during
                # cleanup; final fingerprints must match the original archive.
                outsider = uuid4()
                await self.owner.execute('''INSERT INTO users
                    (id,tenant_id,username,email,password_hash,role_id,is_active,is_deleted,created_at,updated_at)
                    SELECT $1,tenant_id,$2,$3,password_hash,role_id,true,false,clock_timestamp(),clock_timestamp()
                    FROM users WHERE id=$4''', outsider, 'recovery-outsider-' + outsider.hex,
                    outsider.hex + '@example.test', self.item['reviewer_user_id'])
                self.addAsyncCleanup(self.owner.execute, 'DELETE FROM users WHERE id=$1', outsider)
                self.assertEqual((await http.get('/api/v1/field-collection/work-items', headers=self.headers(outsider))).status_code, 200)
                self.assertEqual((await http.get(route, headers=self.headers(outsider))).status_code, 404)
            self.assertFalse(self.app.state.field_collection.ready)
            self.assertEqual((await http.get(route, headers=self.headers())).status_code, 503)
        self.assertEqual(self.provider_calls, 0)

    async def test_03_rls_drift_refuses_then_recovers(self):
        await self.owner.execute('ALTER TABLE fc_inbox.receipts DISABLE ROW LEVEL SECURITY')
        try:
            with self.assertRaises(InstallationError) as refused:
                async with asgi_lifespan(self.app):
                    pass
            self.assertEqual(refused.exception.code, 'tenant_isolation')
            self.assertFalse(self.app.state.field_collection.ready)
        finally:
            await self.owner.execute('ALTER TABLE fc_inbox.receipts ENABLE ROW LEVEL SECURITY')
        async with asgi_lifespan(self.app):
            self.assertTrue(self.app.state.field_collection.ready)
        self.assertFalse(self.app.state.field_collection.ready)
        self.assertEqual(self.provider_calls, 0)

    async def test_04_restored_raw_evidence_is_scoped_and_immutable(self):
        async with self.raw.transaction():
            await self.raw.execute("SELECT set_config('app.tenant_id',$1,true)", str(self.item['tenant_id']))
            self.assertGreater(await self.raw.fetchval('SELECT count(*) FROM fc_inbox.media'), 0)
            self.assertGreater(await self.raw.fetchval('SELECT count(*) FROM fc_inbox.receipts'), 0)
            with self.assertRaises(asyncpg.InsufficientPrivilegeError):
                async with self.raw.transaction():
                    await self.raw.fetchval('SELECT count(*) FROM public.users')
            with self.assertRaises(asyncpg.InsufficientPrivilegeError):
                async with self.raw.transaction():
                    await self.raw.execute('DELETE FROM fc_inbox.media')
            await self.raw.execute("SELECT set_config('app.tenant_id',$1,true)", 'ffffffff-ffff-4fff-8fff-ffffffffffff')
            self.assertEqual(await self.raw.fetchval('SELECT count(*) FROM fc_inbox.media'), 0)
        async with AsyncSessionLocal() as db, db.begin():
            await db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {'t': str(self.item['tenant_id'])})
            with self.assertRaises(DBAPIError):
                async with db.begin_nested():
                    await db.execute(text('DELETE FROM fc_inbox.media'))


def run(suite, label):
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    value = output.getvalue()
    for secret in CREDS.values():
        value = value.replace(secret, '[REDACTED]')
    (EVIDENCE / (label + '.txt')).write_text(value)
    (EVIDENCE / (label + '-counts.json')).write_text(json.dumps({'tests_run': result.testsRun,
        'failures': len(result.failures), 'errors': len(result.errors), 'skipped': len(result.skipped)}, indent=2) + '\n')
    print(json.dumps({'suite': label, 'run': result.testsRun, 'failures': len(result.failures),
        'errors': len(result.errors), 'skipped': len(result.skipped)}), flush=True)
    return result


def main_test():
    snapshot = json.loads((REPORTS / 'evidence/IF-4B.14/source-snapshot.json').read_text())
    before = {name: hashlib.sha256((SOURCE / name).read_bytes()).hexdigest() for name in snapshot['files']}
    if before != snapshot['files']:
        raise RuntimeError('Frozen application source changed.')
    passed = run(unittest.defaultTestLoader.loadTestsFromTestCase(RecoveryJourney), 'tests')
    if not passed.wasSuccessful() or passed.skipped:
        return 1
    async def bypass_preflight(db, raw):
        return None
    with patch('app.modules.field_collection.startup.verify_installation', bypass_preflight):
        red = run(RecoveryJourney('test_03_rls_drift_refuses_then_recovers'), 'rls-red')
    if len(red.failures) != 1 or red.errors or red.skipped or 'InstallationError not raised' not in red.failures[0][1]:
        raise RuntimeError('RLS regression did not detect the intended preflight bypass.')
    restored = run(RecoveryJourney('test_03_rls_drift_refuses_then_recovers'), 'rls-restored')
    if not restored.wasSuccessful() or restored.skipped:
        return 1
    after = {name: hashlib.sha256((SOURCE / name).read_bytes()).hexdigest() for name in snapshot['files']}
    if before != after:
        raise RuntimeError('Frozen application source changed during recovery proof.')
    (EVIDENCE / 'runtime.json').write_text(json.dumps({'source_files_hashed': len(before),
        'source_unchanged': True, 'actual_shared_factory': True, 'provider_requests': 0,
        'database': DATABASE, 'roles': ['if_inbox_app', 'if_inbox_raw'],
        'testing_role_topology': True, 'production_startup_role_topology_proven': False}, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main_test())
