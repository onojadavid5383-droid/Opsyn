"""Real shared application factory, middleware, lifespan and versioned role integration."""
import asyncio
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.exc import DBAPIError

from app.modules.field_collection.central import CentralAdapter
from app.modules.field_collection.install_roles import bind_roles
from app.modules.field_collection.review_guard import is_receipt_guard_error
from app.modules.field_collection.startup import InstallationError
from app.modules.field_collection.validator_runtime import ValidatorRunner
from test_field_collection_api_db import PREFIX
from test_field_collection_bridge_db import BridgeFixture
from test_field_collection_publication_db import PublicationFixture, PublicationJourney
from test_field_collection_review_guard_db import ReviewGuardJourney
from test_field_collection_startup_db import ManagedHarness, PoolSpy, protocol_lifespan

ROOT = Path('/if_work')


class SharedHost:
    async def actual_host(self, configured=True, *, bad_inbox=False):
        import main
        if not getattr(self, '_host_engine_cleanup_registered', False):
            from app.core.database import engine, system_engine
            async def dispose_host_engines():
                await engine.dispose()
                if system_engine is not engine:
                    await system_engine.dispose()
            self.addAsyncCleanup(dispose_host_engines)
            self._host_engine_cleanup_registered = True
        await self.http.aclose()
        config_file = ''
        if configured:
            directory = tempfile.TemporaryDirectory(prefix='if-host-app-')
            self.addCleanup(directory.cleanup)
            config_file = str(Path(directory.name) / 'operator.json')
            profile, policy, validator = self.profile, self.policy, self.validator
            value = {'format': 1, 'inbox_dsn_ref': 'inbox.database', 'profiles': [{
                'profile_id': profile.profile_id, 'label': profile.label,
                'tenant_id': profile.config.tenant_id, 'origin': profile.config.base_url,
                'project_id': profile.config.project_id, 'token_ref': 'central.publisher',
                'allowed_origins': sorted(profile.config.allowed_origins)}],
                'secrets': {'inbox.database': {'env': 'OPSYN_COLLECTION_SECRET_INBOX'},
                            'central.publisher': {'env': 'OPSYN_COLLECTION_SECRET_PUBLISHER'}},
                'policies': [{**asdict(policy), 'tenant_id': str(policy.tenant_id),
                    'connection_id': str(policy.connection_id), 'schema_version_id': str(policy.schema_version_id),
                    'allowed_field_keys': sorted(policy.allowed_field_keys)}],
                'validator': {**asdict(validator), 'java_path': str(validator.java_path),
                              'jar_path': str(validator.jar_path)}}
            Path(config_file).write_text(json.dumps(value), encoding='utf-8')
            raw = (os.environ['DATABASE_URL'].replace('postgresql+asyncpg:', 'postgresql:') if bad_inbox
                   else os.environ['IF_RAW_DATABASE_URL'])
            env = patch.dict(os.environ, {'OPSYN_COLLECTION_SECRET_INBOX': raw,
                'OPSYN_COLLECTION_SECRET_PUBLISHER': profile.config.bearer_token})
            env.start()
            self.addCleanup(env.stop)
        setting = patch.object(main.settings, 'FIELD_COLLECTION_CONFIG_FILE', config_file)
        setting.start()
        self.addCleanup(setting.stop)
        self.app = main.create_app()
        self.control = self.app.state.field_collection
        self.pool_records = []
        if self.control is not None:
            def pools(**kwargs):
                pool = PoolSpy(**kwargs)
                self.pool_records.append(pool)
                return pool
            async def provider(request):
                self.provider_calls += 1
                return await self.provider_handler(request)
            self.control._pool_factory = pools
            self.control._adapter_factory = lambda config: CentralAdapter(config, transport=httpx.MockTransport(provider))
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app, raise_app_exceptions=False),
                                      base_url='http://isolated.test')
        return self.control


class ApplicationJourney(SharedHost, ManagedHarness, PublicationFixture, unittest.IsolatedAsyncioTestCase):
    async def test_actual_factory_publication_capture_review_and_public_create_compatibility(self):
        await self.actual_host(False)
        disabled = await self.http.get(PREFIX + '/profiles', headers=self.headers())
        self.assertEqual(disabled.status_code, 404, disabled.text)
        await self.actual_host()
        await self.owner('GRANT CREATE ON SCHEMA public TO if_inbox_app')
        try:
            before = await self.http.get(PREFIX + '/profiles', headers=self.headers())
            self.assertEqual(before.status_code, 503, before.text)
            async with protocol_lifespan(self.app):
                self.assertTrue(self.control.ready)
                profiles = await self.http.get(PREFIX + '/profiles', headers={**self.headers(), 'Origin': 'http://localhost:5173'})
                self.assertEqual(profiles.status_code, 200, profiles.text)
                self.assertEqual(profiles.headers.get('access-control-allow-origin'), 'http://localhost:5173')
                self.assertIn('X-Request-ID', profiles.headers)
                self.assertIn('X-Response-Time-Ms', profiles.headers)
                self.assertFalse(self.profile.config.bearer_token in profiles.text, 'Credential in host metadata')
                self.assertEqual((await self.http.get(PREFIX + '/profiles')).status_code, 401)
                await PublicationJourney.test_real_validator_prepare_publish_issue_capture_and_review(self)
            self.closed()
            after = await self.http.get(PREFIX + '/profiles', headers=self.headers())
            self.assertEqual(after.status_code, 503, after.text)
        finally:
            await self.owner('REVOKE CREATE ON SCHEMA public FROM if_inbox_app')

    async def test_actual_host_failure_retry_and_shutdown_do_not_duplicate_handlers_or_leak_children(self):
        import main
        from app.events.bus import event_bus
        await self.actual_host(bad_inbox=True)
        disconnect_patch = patch.object(main.redis_pool, 'disconnect', wraps=main.redis_pool.disconnect)
        disconnected = disconnect_patch.start()
        self.addCleanup(disconnect_patch.stop)
        routes = len(self.app.routes)
        with self.assertRaises(InstallationError):
            async with protocol_lifespan(self.app):
                pass
        self.closed()
        self.assertFalse(self.control.ready)
        self.assertEqual(disconnected.await_count, 1)
        counts = {key: len(value) for key, value in event_bus._handlers.items()}
        os.environ['OPSYN_COLLECTION_SECRET_INBOX'] = os.environ['IF_RAW_DATABASE_URL']
        records, spawned = [], asyncio.Event()
        async def child(*args, **kwargs):
            process = await asyncio.create_subprocess_exec(sys.executable,
                str(ROOT / 'backend/tests/fixtures/field_collection/validator_child.py'), 'wait', **kwargs)
            records.append((process, Path(kwargs['cwd'])))
            spawned.set()
            return process
        async with protocol_lifespan(self.app):
            self.assertEqual({key: len(value) for key, value in event_bus._handlers.items()}, counts)
            self.assertEqual(len(self.app.routes), routes)
            runtime = self.control._get()[2]
            await runtime._runner.close()
            runtime._runner = ValidatorRunner(runtime.validator.limits, process_factory=child)
            pending = asyncio.create_task(runtime.validate(self.artifact))
            await asyncio.wait_for(spawned.wait(), 15)
        with self.assertRaises(asyncio.CancelledError):
            await pending
        self.assertTrue(all(process.returncode is not None and not directory.exists() for process, directory in records))
        self.closed()
        self.assertEqual(disconnected.await_count, 2)

class ApplicationRoleJourney(ManagedHarness, BridgeFixture, unittest.IsolatedAsyncioTestCase):
    async def test_core_role_guard_access_and_explicit_binding_reject_unsafe_roles(self):
        sent = await self.forward()
        await self.commit_request()
        private = json.loads((ROOT / '.if-tools/inbox-test/credentials.json').read_text())
        owner_url = make_url(os.environ['DATABASE_URL']).set(username='postgres', password=private['admin_password'])
        owner = create_async_engine(owner_url)
        core = create_async_engine(owner_url.set(username='opsyn_app', password=private['app_password']))
        try:
            async with owner.connect() as db:
                columns = (await db.execute(text("SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name='field_submissions' AND is_generated='NEVER' ORDER BY ordinal_position"))).scalars().all()
            quoted = [owner.dialect.identifier_preparer.quote(name) for name in columns]
            selections = ['CAST(:new_id AS uuid)' if name == 'id' else ':operation' if name == 'client_op_id'
                          else 'CAST(:status AS text)' if name == 'status' else 's.' + col
                          for name, col in zip(columns, quoted)]
            sql = ('INSERT INTO public.field_submissions (' + ','.join(quoted) + ') SELECT ' + ','.join(selections)
                   + ' FROM public.field_submissions s WHERE s.id=:old_id RETURNING id')
            async with core.connect() as db, db.begin():
                await db.execute(text("SELECT set_config('app.tenant_id',:tenant,true)"), {'tenant': self.scope.tenant_id})
                self.assertFalse(await db.scalar(text("SELECT has_table_privilege('fc_inbox.receipts','INSERT')")))
                ordinary = await db.scalar(text(sql), {'new_id': uuid4(), 'operation': 'manual-' + uuid4().hex,
                    'status': 'SUBMITTED', 'old_id': UUID(sent['submission_id'])})
                self.assertIsNotNone(ordinary, 'Ordinary restricted-role submission did not pass the guard')
                with self.assertRaises(DBAPIError) as error:
                    async with db.begin_nested():
                        await db.execute(text(sql), {'new_id': uuid4(), 'operation': 'if:unlinked-' + uuid4().hex,
                            'status': 'ACCEPTED', 'old_id': UUID(sent['submission_id'])})
                self.assertTrue(is_receipt_guard_error(error.exception))
            for application, inbox in (('if_inbox_app', 'if_inbox_app'), ('postgres', 'if_inbox_raw'),
                                       ('if_inbox_app', 'postgres'), ('missing_application_role', 'if_inbox_raw')):
                with self.assertRaises(ValueError):
                    async with owner.begin() as db:
                        await db.run_sync(lambda sync: bind_roles(sync, application, inbox))
        finally:
            await owner.dispose()
            await core.dispose()


class ApplicationReviewJourney(SharedHost, ReviewGuardJourney):
    async def test_disabled_collection_keeps_real_host_generic_receipt_guard(self):
        await self.actual_host(False)
        self.assertIsNone(self.control)
        async with protocol_lifespan(self.app):
            await ReviewGuardJourney.test_conflict_generic_acceptance_rolls_back_then_rejection_works(self)
