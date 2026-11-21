"""Current authenticated publication fails safely under owned process limits."""
import asyncio
from dataclasses import replace
from pathlib import Path
import sys
import unittest

from sqlalchemy import text

from app.modules.field_collection.validator_runtime import ValidatorRunner
from test_field_collection_publication_db import PublicationFixture, PublicationJourney
from test_field_collection_startup_db import ManagedHarness, protocol_lifespan

CHILD = Path('/if_work/backend/tests/fixtures/field_collection/validator_child.py')


class ResourcePublicationJourney(ManagedHarness, PublicationFixture, unittest.IsolatedAsyncioTestCase):
    async def test_admission_failure_has_no_intent_and_retry_uses_real_validator(self):
        validator = replace(self.validator, limits=replace(self.validator.limits, queued=0, queue_seconds=.1))
        await self.managed(replace(self.config(), policies=(self.policy,), validator=validator))
        async with protocol_lifespan(self.app):
            runner = self.control._get()[2]._runner
            await runner._permits.acquire()
            try:
                response = await self.prepare()
                self.assertEqual(response.status_code, 503, response.text)
                self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.publication_jobs WHERE tenant_id=:t AND schema_version_id=:v'),
                                                     {'t': self.policy.tenant_id, 'v': self.policy.schema_version_id}), 0)
                self.assertEqual(self.provider_calls, 0)
            finally:
                runner._permits.release()
            await PublicationJourney.test_real_validator_prepare_publish_issue_capture_and_review(self)
        self.closed()

    async def test_cancelled_http_and_shutdown_reap_children_without_intent(self):
        await self.managed(replace(self.config(), policies=(self.policy,), validator=self.validator))
        records = []
        spawned = asyncio.Event()
        async def factory(*args, **kwargs):
            process = await asyncio.create_subprocess_exec(sys.executable, str(CHILD), 'wait', **kwargs)
            records.append((process, Path(kwargs['cwd'])))
            spawned.set()
            return process
        async with protocol_lifespan(self.app):
            runtime = self.control._get()[2]
            await runtime._runner.close()
            runtime._runner = ValidatorRunner(runtime.validator.limits, process_factory=factory)
            request = asyncio.create_task(self.prepare())
            await asyncio.wait_for(spawned.wait(), 20)
            request.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await request
            self.assertIsNotNone(records[0][0].returncode)
            self.assertFalse(records[0][1].exists())
            self.assertEqual(await self.mapping_count(), 0)
            self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.publication_jobs WHERE tenant_id=:t AND schema_version_id=:v'),
                                                 {'t': self.policy.tenant_id, 'v': self.policy.schema_version_id}), 0)
            self.assertEqual(self.provider_calls, 0)
            spawned.clear()
            pending = asyncio.create_task(runtime.validate(self.artifact))
            await asyncio.wait_for(spawned.wait(), 20)
        with self.assertRaises(asyncio.CancelledError):
            await pending
        self.assertTrue(all(process.returncode is not None and not directory.exists() for process, directory in records))
        self.closed()
        await self.disabled()
