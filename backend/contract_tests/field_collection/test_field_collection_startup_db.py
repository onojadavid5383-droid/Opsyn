"""Actual ASGI lifespan + current JWT + managed database resources."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
import json
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch
from urllib.parse import quote, urlsplit
from uuid import UUID, uuid4

import asyncpg
from fastapi import FastAPI
import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.database import get_db
from app.core.exceptions import register_exception_handlers
from app.middleware.tenant_middleware import TenantMiddleware
from app.modules.field_collection import startup
from app.modules.field_collection.central import CentralAdapter
from app.modules.field_collection.publication_runtime import ExportPolicy, ValidatorConfig
from app.modules.field_collection.startup_config import ProfileSpec, StartupConfig
from scripts import seed_fttx_reference as ref
from test_field_collection_api_db import PREFIX
from test_field_collection_discovery_db import DiscoveryFixture
from test_field_collection_publication_db import PublicationFixture, PublicationJourney

ROOT = Path('/if_work')


@asynccontextmanager
async def protocol_lifespan(app):
    incoming, outgoing = asyncio.Queue(), asyncio.Queue()
    task = asyncio.create_task(app({'type': 'lifespan', 'asgi': {'version': '3.0', 'spec_version': '2.0'},
                                    'state': {}}, incoming.get, outgoing.put))
    await incoming.put({'type': 'lifespan.startup'})
    event = await asyncio.wait_for(outgoing.get(), 55)
    if event['type'] != 'lifespan.startup.complete':
        await task  # propagate the sanitized original startup error
        raise AssertionError('ASGI did not report startup complete.')
    try:
        yield
    finally:
        await incoming.put({'type': 'lifespan.shutdown'})
        event = await asyncio.wait_for(outgoing.get(), 20)
        await task
        if event['type'] != 'lifespan.shutdown.complete':
            raise AssertionError('ASGI did not report shutdown complete.')


class PoolSpy:
    def __init__(self, **kwargs):
        self.pool = asyncpg.create_pool(**kwargs)
        self.bounds = kwargs['min_size'], kwargs['max_size']
        self.close_calls = 0
        self.terminate_calls = 0
        self.stall_close = False

    def __await__(self):
        return self.pool.__await__()

    def acquire(self):
        return self.pool.acquire()

    async def close(self):
        self.close_calls += 1
        if self.stall_close:
            await asyncio.Event().wait()
        await self.pool.close()

    def terminate(self):
        self.terminate_calls += 1
        self.pool.terminate()


class ManagedHarness:
    def config(self):
        old = self.profile
        spec = ProfileSpec(old.profile_id, old.label, UUID(old.config.tenant_id), old.config.base_url,
                           old.config.project_id, 'central.publisher', old.config.allowed_origins)
        return StartupConfig('inbox.database', (spec,))

    async def managed(self, config=None, *, overrides=None, secret_provider=None):
        await self.http.aclose()
        self.pool_records = getattr(self, 'pool_records', [])
        self.secret_refs = []
        values = {'inbox.database': os.environ['IF_RAW_DATABASE_URL'],
                  'central.publisher': self.profile.config.bearer_token, **(overrides or {})}
        async def secrets(reference):
            self.secret_refs.append(reference)
            return values[reference]
        def factory(**kwargs):
            result = PoolSpy(**kwargs)
            self.pool_records.append(result)
            return result
        async def provider(request):
            self.provider_calls += 1
            if self.hold_provider:
                self.provider_entered.set()
                await self.provider_release.wait()
            return await self.provider_handler(request)
        sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.control = startup.ManagedCollection(config or self.config(), sessions, secret_provider or secrets,
            pool_factory=factory, adapter_factory=lambda config: CentralAdapter(config, transport=httpx.MockTransport(provider)))
        self.app = FastAPI()
        self.app.add_middleware(TenantMiddleware)
        register_exception_handlers(self.app)
        self.control.register(self.app)
        self.app.router.lifespan_context = self.control.lifespan
        async def request_db():
            async with sessions.begin() as db:
                yield db
        self.app.dependency_overrides[get_db] = request_db
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url='http://isolated.test')
        return self.control

    async def owner(self, statement, *args, database=None):
        url = urlsplit(os.environ['DATABASE_URL'].replace('postgresql+asyncpg:', 'postgresql:'))
        name = database or url.path.strip('/')
        if name != 'postgres' and not re.fullmatch(r'if_bridge_[0-9a-f]{16}', name):
            raise RuntimeError('Refusing an unrelated database.')
        values = json.loads((ROOT / '.if-tools/inbox-test/credentials.json').read_text())
        connection = await asyncpg.connect(host=url.hostname, port=url.port, database=name, user='postgres',
                                          password=values['admin_password'])
        try:
            return [dict(row) for row in await connection.fetch(statement, *args)]
        finally:
            await connection.close()

    async def disabled(self):
        response = await self.http.get(PREFIX + '/profiles')
        self.assertEqual(response.status_code, 503, response.text)
        self.assertFalse(self.control.ready)

    def closed(self, records=None):
        for record in records or self.pool_records:
            self.assertEqual(record.close_calls, 1)
            self.assertEqual(record.pool.get_size(), 0)


class StartupJourney(ManagedHarness, DiscoveryFixture, unittest.IsolatedAsyncioTestCase):
    async def test_managed_asgi_job_capture_separate_review_and_shutdown(self):
        await self.managed()
        await self.disabled()
        routes = len(self.app.routes)
        with self.assertRaises(ValueError):
            self.control.register(self.app)
        calls = self.provider_calls
        async with protocol_lifespan(self.app):
            self.assertTrue(self.control.ready)
            self.assertEqual(self.provider_calls, calls, 'Startup must not call Central')
            profiles = await self.http.get(PREFIX + '/profiles', headers=self.headers())
            self.assertEqual(profiles.status_code, 200, profiles.text)
            self.assertFalse(self.profile.config.bearer_token in profiles.text, 'Provider credential exposed')
            self.assertEqual((await self.http.get(PREFIX + '/profiles', headers=self.headers(self.engineer))).status_code, 403)
            created = await self.http.post(self.endpoint('discovery-jobs'), headers=self.headers(self.engineer),
                                           json={'idempotency_key': str(uuid4())})
            self.assertEqual(created.status_code, 201, created.text)
            job = created.json()['data']['id']
            for expected in ('READY', 'SUCCEEDED'):
                claimed = await self.http.post(self.endpoint(f'discovery-jobs/{job}/claim'),
                                               headers=self.headers(self.engineer), json={})
                self.assertEqual(claimed.status_code, 200, claimed.text)
                token = claimed.json()['data']['lease']['token']
                step = await self.http.post(self.endpoint(f'discovery-jobs/{job}/step'),
                    headers=self.headers(self.engineer), json={'lease_token': token})
                self.assertEqual(step.status_code, 200, step.text)
                self.assertEqual(step.json()['data']['state'], expected)
            receipts = await self.http.get(self.endpoint('receipts'), headers=self.headers(self.engineer))
            self.receipt = replace(self.receipt, receipt_id=receipts.json()['data'][0]['id'])
            self.assertEqual((await self.forward_api()).status_code, 200)
            result = await self.http.post(self.receipt_path('review'), headers=self.headers(), json={'decision': 'ACCEPT'})
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()['data']['status'], 'ACCEPTED')
        self.closed()
        self.assertEqual(self.pool_records[0].bounds, (0, 2))
        self.assertEqual(len(self.app.routes), routes)
        await self.disabled()

    async def test_extra_permissive_policy_refuses_startup_and_recovers(self):
        await self.managed()
        # Empty even with earlier job tests; publication runs last in this mode.
        rows = await self.owner('SELECT count(*) AS n FROM fc_inbox.publication_confirmations')
        self.assertEqual(rows[0]['n'], 0)
        await self.owner('''CREATE POLICY if_startup_test_allow ON fc_inbox.publication_confirmations
                            USING (true) WITH CHECK (true)''')
        try:
            with self.assertRaises(startup.InstallationError) as error:
                async with self.control.lifespan(self.app):
                    pass
            self.assertEqual(error.exception.code, 'tenant_policy')
        finally:
            await self.owner('DROP POLICY if_startup_test_allow ON fc_inbox.publication_confirmations')
        self.closed()
        async with protocol_lifespan(self.app):
            self.assertTrue(self.control.ready)
        self.closed()

    async def test_schema_guard_and_tenant_reference_drift_refuse_startup(self):
        original = (await self.owner("SELECT pg_get_functiondef('fc_inbox.guard_receipt_review()'::regprocedure) AS body"))[0]['body']
        changes = (
            ("UPDATE alembic_version SET version_num='0129'", "UPDATE alembic_version SET version_num='if_collection_0001'", 'schema_version'),
            ('ALTER TABLE fc_inbox.discovery_job_events DISABLE ROW LEVEL SECURITY',
             'ALTER TABLE fc_inbox.discovery_job_events ENABLE ROW LEVEL SECURITY', 'tenant_isolation'),
            ('ALTER TABLE field_submissions DISABLE TRIGGER if_receipt_review_guard',
             'ALTER TABLE field_submissions ENABLE TRIGGER if_receipt_review_guard', 'review_guard'),
            ("""CREATE OR REPLACE FUNCTION fc_inbox.guard_receipt_review() RETURNS trigger
                LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog,public,fc_inbox
                AS $$ BEGIN RETURN NEW; END; $$""", original, 'review_guard'),
            ('ALTER TABLE fc_inbox.connections DROP CONSTRAINT if_fc_connections_created_by_tenant',
             '''ALTER TABLE fc_inbox.connections ADD CONSTRAINT if_fc_connections_created_by_tenant
                FOREIGN KEY (tenant_id,created_by) REFERENCES public.users (tenant_id,id)''', 'tenant_references'),
            ('CREATE VIEW fc_inbox.if_startup_test_view AS SELECT id FROM public.users',
             'DROP VIEW fc_inbox.if_startup_test_view', 'schema_shape'),
            ("""CREATE FUNCTION fc_inbox.if_startup_test_function() RETURNS integer
                LANGUAGE sql SECURITY DEFINER AS 'SELECT 1'""",
             'DROP FUNCTION fc_inbox.if_startup_test_function()', 'schema_shape'),
        )
        for change, restore, code in changes:
            await self.managed()
            await self.owner(change)
            try:
                with self.assertRaises(startup.InstallationError) as error:
                    async with self.control.lifespan(self.app):
                        pass
                self.assertEqual(error.exception.code, code)
                await self.disabled()
            finally:
                await self.owner(restore)
            self.closed()

    async def test_excessive_grants_and_privileged_or_same_role_credentials_refused(self):
        changes = (
            ('GRANT INSERT ON fc_inbox.receipts TO if_inbox_app', 'REVOKE INSERT ON fc_inbox.receipts FROM if_inbox_app'),
            ('GRANT SELECT ON public.users TO if_inbox_raw', 'REVOKE SELECT ON public.users FROM if_inbox_raw'),
            ('GRANT UPDATE (original_xml) ON fc_inbox.receipts TO if_inbox_raw',
             'REVOKE UPDATE (original_xml) ON fc_inbox.receipts FROM if_inbox_raw'),
            ('GRANT EXECUTE ON FUNCTION fc_inbox.guard_receipt_review() TO if_inbox_raw',
             'REVOKE EXECUTE ON FUNCTION fc_inbox.guard_receipt_review() FROM if_inbox_raw'),
        )
        for change, restore in changes:
            await self.managed()
            await self.owner(change)
            try:
                with self.assertRaises(startup.InstallationError) as error:
                    async with self.control.lifespan(self.app):
                        pass
                self.assertEqual(error.exception.code, 'runtime_grants')
            finally:
                await self.owner(restore)
            self.closed()
        await self.owner('CREATE VIEW public.if_startup_test_view AS SELECT id FROM public.users')
        await self.owner('GRANT SELECT ON public.if_startup_test_view TO if_inbox_raw')
        try:
            await self.managed()
            with self.assertRaises(startup.InstallationError) as error:
                async with self.control.lifespan(self.app):
                    pass
            self.assertEqual(error.exception.code, 'runtime_grants')
        finally:
            await self.owner('DROP VIEW public.if_startup_test_view')
        self.closed()
        app_dsn = os.environ['DATABASE_URL'].replace('postgresql+asyncpg:', 'postgresql:')
        url = urlsplit(app_dsn)
        private = json.loads((ROOT / '.if-tools/inbox-test/credentials.json').read_text())
        owner_dsn = url._replace(netloc='postgres:' + quote(private['admin_password'], safe='') + '@'
                                + url.hostname + ':' + str(url.port)).geturl()
        for dsn in (app_dsn, owner_dsn):
            await self.managed(overrides={'inbox.database': dsn})
            with self.assertRaises(startup.InstallationError) as error:
                async with self.control.lifespan(self.app):
                    pass
            self.assertEqual(error.exception.code, 'runtime_role')
            self.assertFalse(dsn in str(error.exception), 'Private DSN exposed')
            self.closed()

    async def test_wrong_database_and_secret_failure_are_sanitized(self):
        other = 'if_bridge_' + uuid4().hex[:16]
        await self.owner('CREATE DATABASE "' + other + '"', database='postgres')
        dsn = urlsplit(os.environ['IF_RAW_DATABASE_URL'])._replace(path='/' + other).geturl()
        await self.managed(overrides={'inbox.database': dsn})
        with self.assertRaises(startup.InstallationError) as error:
            async with self.control.lifespan(self.app):
                pass
        self.assertEqual(error.exception.code, 'database_identity')
        self.closed()
        records = len(self.pool_records)
        async def unavailable(reference):
            raise RuntimeError('synthetic-private-secret-do-not-export')
        await self.managed(secret_provider=unavailable)
        with self.assertRaises(startup.InstallationError) as error:
            async with self.control.lifespan(self.app):
                pass
        self.assertFalse('synthetic-private-secret-do-not-export' in str(error.exception))
        self.assertEqual(len(self.pool_records), records)
        await self.disabled()

    async def test_cancellation_concurrent_startup_restart_and_host_failure_close_resources(self):
        await self.managed()
        entered, release = asyncio.Event(), asyncio.Event()
        original = startup.verify_installation
        async def held(db, raw):
            entered.set()
            await release.wait()
            return await original(db, raw)
        async def start():
            async with self.control.lifespan(self.app):
                raise AssertionError('Cancelled startup must never enable requests')
        with patch.object(startup, 'verify_installation', held):
            task = asyncio.create_task(start())
            await asyncio.wait_for(entered.wait(), 15)
            with self.assertRaises(startup.InstallationError):
                async with self.control.lifespan(self.app):
                    pass
            self.assertEqual(len(self.pool_records), 1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.closed()
        await self.disabled()
        async with protocol_lifespan(self.app):
            self.assertTrue(self.control.ready)
        self.closed()
        class HostFailure(RuntimeError):
            pass
        with self.assertRaises(HostFailure):
            async with self.control.lifespan(self.app):
                raise HostFailure('Host lifecycle failure')
        self.closed()

    async def test_close_timeout_terminates_only_owned_inbox_pool(self):
        await self.managed(replace(self.config(), close_timeout=.05))
        async with protocol_lifespan(self.app):
            self.pool_records[-1].stall_close = True
        self.closed()
        self.assertEqual(self.pool_records[-1].terminate_calls, 1)
        sessions = async_sessionmaker(self.engine)
        async with sessions() as db:
            self.assertEqual(await db.scalar(text('SELECT 1')), 1)
        await self.disabled()

    async def test_missing_validator_or_ca_refuses_before_pool_creation(self):
        policy = ExportPolicy('startup-test', ref.TENANT_A, self.connection_id, UUID(self.form.version_id),
                              frozenset({'box_id', 'position', 'photo', 'work_item_ref'}), 'reviewed-startup-policy')
        validator = ValidatorConfig(ROOT / '.if-tools/no-java', ROOT / '.if-tools/no-validator.jar', '0' * 64)
        cfg = replace(self.config(), policies=(policy,), validator=validator)
        await self.managed(cfg)
        with self.assertRaises(startup.InstallationError) as error:
            async with self.control.lifespan(self.app):
                pass
        self.assertEqual(error.exception.code, 'validator_unavailable')
        self.assertEqual(len(self.pool_records), 0)
        spec = replace(self.config().profiles[0], tls_ca_file=ROOT / '.if-tools/no-ca.pem')
        await self.managed(replace(self.config(), profiles=(spec,)))
        with self.assertRaises(startup.InstallationError):
            async with self.control.lifespan(self.app):
                pass
        self.assertEqual(len(self.pool_records), 0)
        await self.disabled()


class ManagedPublicationJourney(ManagedHarness, PublicationFixture, unittest.IsolatedAsyncioTestCase):
    async def test_managed_real_validator_publication_issue_capture_review(self):
        cfg = replace(self.config(), policies=(self.policy,), validator=self.validator)
        await self.managed(cfg)
        calls = self.provider_calls
        async with protocol_lifespan(self.app):
            self.assertEqual(self.provider_calls, calls)
            await PublicationJourney.test_real_validator_prepare_publish_issue_capture_and_review(self)
        self.closed()
        await self.disabled()
