"""Real OS processes prove bounded admission, diagnostic handling and cancellation."""
import asyncio
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from app.modules.field_collection.artifact import ValidatorError, build_artifact
from app.modules.field_collection.publication_runtime import ValidatorConfig
from app.modules.field_collection.validator_runtime import ValidatorRunner
from tests.unit.test_field_collection_artifact import publication

CHILD = Path(__file__).resolve().parents[1] / 'fixtures/field_collection/validator_child.py'


class ValidatorResourceJourney(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.storage = tempfile.TemporaryDirectory(prefix='if-validator-test-')
        jar = Path(self.storage.name) / 'test.jar'
        jar.write_bytes(b'synthetic-resource-test-only')
        self.config = ValidatorConfig(Path(sys.executable), jar, hashlib.sha256(jar.read_bytes()).hexdigest(), 2)
        self.artifact = build_artifact(*publication())
        self.mode = 'ok'
        self.records = []
        self.spawned = asyncio.Event()
        async def factory(*args, **kwargs):
            process = await asyncio.create_subprocess_exec(sys.executable, str(CHILD), self.mode, **kwargs)
            self.records.append((process, args, kwargs))
            self.spawned.set()
            return process
        self.factory = factory
        self.runner = ValidatorRunner(self.config.limits, process_factory=factory)

    async def asyncTearDown(self):
        await self.runner.close()
        # Also contain the intentional disabled-cleanup negative proof.
        for process, _, _ in self.records:
            if process.returncode is None:
                process.kill()
            await process.communicate()
        self.storage.cleanup()

    def clean(self):
        self.assertEqual(self.runner._admitted, 0)
        for process, _, kwargs in self.records:
            self.assertIsNotNone(process.returncode, 'Owned validator child was not reaped')
            self.assertFalse(Path(kwargs['cwd']).exists())

    async def test_cancel_reaps_owned_child_and_removes_private_files(self):
        self.mode = 'wait'
        pending = asyncio.create_task(self.runner.validate(self.artifact, self.config))
        await asyncio.wait_for(self.spawned.wait(), 3)
        pending.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await pending
        self.clean()

    async def test_timeout_and_output_flood_reap_children_and_recover(self):
        for mode in ('wait', 'flood'):
            self.mode = mode
            with self.assertRaises(ValidatorError):
                await self.runner.validate(self.artifact, replace(self.config, timeout_seconds=.15 if mode == 'wait' else 3))
            self.clean()
        self.mode = 'ok'
        self.assertTrue((await self.runner.validate(self.artifact, self.config)).valid)
        self.clean()

    async def test_bounded_queue_cancellation_releases_slots(self):
        self.config = replace(self.config, limits=replace(self.config.limits, queued=1))
        self.runner = ValidatorRunner(self.config.limits, process_factory=self.factory)
        self.mode = 'wait'
        first = asyncio.create_task(self.runner.validate(self.artifact, self.config))
        await asyncio.wait_for(self.spawned.wait(), 3)
        second = asyncio.create_task(self.runner.validate(self.artifact, self.config))
        await asyncio.sleep(0)
        with self.assertRaisesRegex(ValidatorError, 'admission capacity'):
            await self.runner.validate(self.artifact, self.config)
        self.assertEqual(len(self.records), 1)
        second.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await second
        first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first
        self.mode = 'ok'
        self.assertTrue((await self.runner.validate(self.artifact, self.config)).valid)
        self.clean()

    async def test_queue_deadline_and_runtime_close_cancel_running_and_queued_work(self):
        self.config = replace(self.config, limits=replace(self.config.limits, queue_seconds=.1))
        self.runner = ValidatorRunner(self.config.limits, process_factory=self.factory)
        self.mode = 'wait'
        first = asyncio.create_task(self.runner.validate(self.artifact, self.config))
        await asyncio.wait_for(self.spawned.wait(), 3)
        with self.assertRaisesRegex(ValidatorError, 'admission timed out'):
            await self.runner.validate(self.artifact, self.config)
        second = asyncio.create_task(self.runner.validate(self.artifact, self.config))
        await asyncio.sleep(0)
        await self.runner.close()
        outcomes = await asyncio.gather(first, second, return_exceptions=True)
        self.assertTrue(all(isinstance(outcome, asyncio.CancelledError) for outcome in outcomes))
        with self.assertRaisesRegex(ValidatorError, 'closed'):
            await self.runner.validate(self.artifact, self.config)
        self.clean()

    async def test_child_environment_excludes_host_secrets_and_java_injection(self):
        self.mode = 'environment'
        with patch.dict(os.environ, {'IF_SYNTHETIC_SECRET': 'never-inherit', 'JAVA_TOOL_OPTIONS': 'bad-java-options',
                                     'JDK_JAVA_OPTIONS': 'bad-options', 'CLASSPATH': 'bad-classpath'}):
            result = await self.runner.validate(self.artifact, self.config)
        env = json.loads(result.stdout)
        for key in ('IF_SYNTHETIC_SECRET', 'JAVA_TOOL_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
            self.assertNotIn(key, env)
        _, args, kwargs = self.records[0]
        self.assertIn('-Xmx128m', args)
        self.assertIn('-XX:ActiveProcessorCount=1', args)
        self.assertEqual(kwargs['stdin'], asyncio.subprocess.DEVNULL)
        self.clean()

    async def test_invalid_artifact_pin_and_oversize_refuse_before_spawn(self):
        for artifact, config in ((replace(self.artifact, xml=b'broken'), self.config),
                (self.artifact, replace(self.config, jar_sha256='0' * 64)),
                (replace(self.artifact, xml=b'x' * (self.config.limits.artifact_bytes + 1)), self.config)):
            with self.assertRaises(ValueError if artifact.xml == b'broken' else ValidatorError):
                await self.runner.validate(artifact, config)
        self.assertFalse(self.records)
        for changes in ({'parallel': True}, {'queued': 17}, {'queue_seconds': float('nan')},
                        {'heap_mb': 513}, {'output_bytes': 0}):
            with self.assertRaises(ValueError):
                replace(self.config.limits, **changes)

    async def test_rejection_is_distinct_from_execution_failure(self):
        self.mode = 'reject'
        result = await self.runner.validate(self.artifact, self.config)
        self.assertFalse(result.valid)
        self.assertEqual(result.exit_code, 1)
        self.mode = 'crash'
        with self.assertRaisesRegex(ValidatorError, 'execution failed'):
            await self.runner.validate(self.artifact, self.config)
        self.clean()


@unittest.skipUnless(os.environ.get('IF_ODK_JAVA') and os.environ.get('IF_ODK_JAR'), 'Explicit pinned ODK tooling required.')
class RealManagedValidatorJourney(unittest.IsolatedAsyncioTestCase):
    async def test_actual_pinned_java_accepts_and_rejects_with_heap_and_output_limits(self):
        config = ValidatorConfig(Path(os.environ['IF_ODK_JAVA']), Path(os.environ['IF_ODK_JAR']),
                                 os.environ['IF_ODK_JAR_SHA256'])
        runner = ValidatorRunner(config.limits)
        artifact = build_artifact(*publication())
        try:
            good = await runner.validate(artifact, config)
            self.assertTrue(good.valid, good.stdout + good.stderr)
            xml = artifact.xml.replace(b'ref="/data/box_id"', b'ref="/data/nonexistent"')
            self.assertNotEqual(xml, artifact.xml)
            manifest = json.loads(artifact.manifest)
            manifest['xml_sha256'] = hashlib.sha256(xml).hexdigest()
            bad = await runner.validate(replace(artifact, xml=xml, manifest=json.dumps(manifest).encode()), config)
            self.assertFalse(bad.valid)
            self.assertEqual(bad.exit_code, 1)
        finally:
            await runner.close()
