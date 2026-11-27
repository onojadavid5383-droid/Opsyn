"""IF-4B.26 form-access grant/revoke HTTP contracts; no real Central compatibility claim."""
import json
import unittest

import httpx

from app.modules.field_collection.central import (AccessRefused, AccessUncertain, CentralAdapter, CentralError,
                                                  PublicationConflict)
from app.modules.field_collection.compiler import publication_form_id
from tests.unit.test_field_collection_central import artifact_and_validation, config


class FakeCentral:
    """Form metadata plus a mutable app-user grant list; write failure modes are explicit."""

    def __init__(self, artifact, *, granted=(), version=None, mode='normal'):
        pub = json.loads(artifact.manifest)['publication']
        self.form = publication_form_id(pub['tenant_id'], pub['schema_id'])
        self.base = f'/v1/projects/7/forms/{self.form}'
        self.version = str(pub['version_number']) if version is None else version
        self.granted, self.mode, self.writes, self.reads = set(granted), mode, [], 0

    def __call__(self, request):
        path = request.url.path
        if request.method == 'GET' and path == self.base:
            return httpx.Response(200, json={'xmlFormId': self.form, 'version': self.version,
                                             'publishedAt': '2026-11-18T00:00:00Z', 'state': 'open'})
        if request.method == 'GET' and path == self.base+'/assignments/app-user':
            self.reads += 1
            if self.mode == 'readback-fails' and self.writes:
                return httpx.Response(503)
            return httpx.Response(200, json=[{'id': i, 'type': 'field_key', 'deletedAt': None,
                                              'token': 'never-returned'} for i in sorted(self.granted)])
        prefix = self.base+'/assignments/app-user/'
        if request.method in ('POST', 'DELETE') and path.startswith(prefix):
            actor = int(path.removeprefix(prefix))
            self.writes.append((request.method, actor))
            if self.mode == 'lost-before':
                raise httpx.ConnectError('request never arrived')
            if self.mode == 'refused':
                return httpx.Response(403, content=b'source secret body')
            (self.granted.add if request.method == 'POST' else self.granted.discard)(actor)
            if self.mode in ('lost-after', 'readback-fails'):
                raise httpx.ReadTimeout('response lost after the write')
            return httpx.Response(200 if request.method == 'POST' else 200, json={'success': True})
        return httpx.Response(404)


class FormAccessContract(unittest.IsolatedAsyncioTestCase):
    async def run_change(self, fake, actor=123, grant=True):
        artifact, _ = artifact_and_validation()
        async with CentralAdapter(config(), transport=httpx.MockTransport(fake)) as adapter:
            return await adapter.set_form_access(actor, artifact, grant=grant)

    async def test_grant_and_revoke_write_once_and_confirm_by_readback(self):
        artifact, _ = artifact_and_validation()
        fake = FakeCentral(artifact)
        self.assertTrue(await self.run_change(fake))
        self.assertEqual((fake.writes, fake.granted), ([('POST', 123)], {123}))
        self.assertTrue(await self.run_change(fake, grant=False))
        self.assertEqual((fake.writes[-1], fake.granted), (('DELETE', 123), set()))

    async def test_already_in_requested_state_makes_no_write(self):
        artifact, _ = artifact_and_validation()
        held = FakeCentral(artifact, granted={123})
        self.assertFalse(await self.run_change(held))
        absent = FakeCentral(artifact)
        self.assertFalse(await self.run_change(absent, grant=False))
        self.assertEqual(held.writes + absent.writes, [])

    async def test_lost_response_after_success_is_confirmed_without_a_second_write(self):
        artifact, _ = artifact_and_validation()
        fake = FakeCentral(artifact, mode='lost-after')
        self.assertTrue(await self.run_change(fake))
        self.assertEqual(fake.writes, [('POST', 123)])

    async def test_lost_request_is_uncertain_and_never_rewritten_blindly(self):
        artifact, _ = artifact_and_validation()
        fake = FakeCentral(artifact, mode='lost-before')
        with self.assertRaises(AccessUncertain):
            await self.run_change(fake)
        self.assertEqual((fake.writes, fake.granted), ([('POST', 123)], set()))

    async def test_unreadable_confirmation_is_uncertain_even_if_the_write_applied(self):
        artifact, _ = artifact_and_validation()
        fake = FakeCentral(artifact, mode='readback-fails')
        with self.assertRaises(AccessUncertain):
            await self.run_change(fake)
        self.assertEqual(fake.writes, [('POST', 123)])

    async def test_refusal_is_sanitized_and_not_retried(self):
        artifact, _ = artifact_and_validation()
        fake = FakeCentral(artifact, mode='refused')
        with self.assertRaises(AccessRefused) as error:
            await self.run_change(fake)
        self.assertNotIn('source secret body', str(error.exception))
        self.assertEqual(fake.writes, [('POST', 123)])

    async def test_grant_requires_the_exact_published_version_but_revoke_does_not(self):
        artifact, _ = artifact_and_validation()
        moved = FakeCentral(artifact, version='999', granted={123})
        with self.assertRaises(PublicationConflict):
            await self.run_change(FakeCentral(artifact, version='999'))
        self.assertTrue(await self.run_change(moved, grant=False))
        self.assertEqual(moved.writes, [('DELETE', 123)])

    async def test_invalid_scope_never_contacts_provider(self):
        artifact, _ = artifact_and_validation()
        fake = FakeCentral(artifact)
        for actor in (0, -1, True, 2**53, '123'):
            with self.subTest(actor=actor), self.assertRaises(CentralError):
                await self.run_change(fake, actor=actor)
        with self.assertRaises(CentralError):
            await self.run_change(fake, grant='yes')
        self.assertEqual((fake.writes, fake.reads), ([], 0))

    async def test_missing_form_or_malformed_grants_change_nothing(self):
        artifact, _ = artifact_and_validation()
        async with CentralAdapter(config(), transport=httpx.MockTransport(lambda r: httpx.Response(404))) as adapter:
            with self.assertRaises(CentralError):
                await adapter.set_form_access(123, artifact, grant=True)
        fake = FakeCentral(artifact)
        def malformed(request):
            if request.url.path.endswith('/assignments/app-user'):
                return httpx.Response(200, json={'not': 'a list'})
            return fake(request)
        async with CentralAdapter(config(), transport=httpx.MockTransport(malformed)) as adapter:
            with self.assertRaises(CentralError):
                await adapter.set_form_access(123, artifact, grant=True)
        self.assertEqual(fake.writes, [])
