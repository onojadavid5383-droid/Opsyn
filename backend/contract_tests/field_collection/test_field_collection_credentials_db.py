"""Current JWT/assignment, approved secret rotation and exact source authority."""
import asyncio
import os
import unittest

import httpx

from test_field_collection_delivery_db import DeliveryFixture
from test_field_collection_startup_db import ManagedHarness, protocol_lifespan


class CredentialJourney(ManagedHarness, DeliveryFixture, unittest.IsolatedAsyncioTestCase):
    async def rotating(self):
        self.token = self.profile.config.bearer_token
        self.source_token = self.token
        self.secret_error = False
        self.secret_hold = False
        self.secret_entered, self.secret_release = asyncio.Event(), asyncio.Event()
        self.secret_calls = []
        self.source_auth = []
        async def secrets(reference):
            self.secret_calls.append(reference)
            if reference == 'inbox.database':
                return os.environ['IF_RAW_DATABASE_URL']
            if reference != 'central.publisher':
                raise RuntimeError('Unknown trusted reference')
            if self.secret_hold:
                self.secret_entered.set()
                await self.secret_release.wait()
            if self.secret_error:
                raise RuntimeError('synthetic-private-resolver-detail')
            return self.token
        await self.managed(secret_provider=secrets)
        respond = self.provider_handler
        async def checked(request):
            self.source_auth.append(request.headers.get('Authorization'))
            if request.headers.get('Authorization') != 'Bearer ' + self.source_token:
                return httpx.Response(401)
            return await respond(request)
        self.provider_handler = checked

    async def test_rotation_failure_and_recovery_preserve_one_authorized_brief(self):
        await self.rotating()
        async with protocol_lifespan(self.app):
            first = await self.deliver()
            self.assertEqual(first.status_code, 201, first.text)
            offset = len(self.source_auth)
            self.token = self.source_token = 'rotated-synthetic-current-token'
            second = await self.deliver()
            self.assertEqual(second.status_code, 201, second.text)
            self.assertTrue(len(self.source_auth) > offset)
            self.assertTrue(all(value == 'Bearer ' + self.token for value in self.source_auth[offset:]),
                            'Source did not receive the current token')
            self.assertEqual(await self.count_deliveries(), 1)
            calls = self.provider_calls
            for invalid in (None, 'invalid\nvalue'):
                self.token = invalid
                failed = await self.deliver()
                self.assertEqual(failed.status_code, 503, failed.text)
                self.assertEqual(self.provider_calls, calls)
            self.secret_error = True
            failed = await self.deliver()
            self.assertEqual(failed.status_code, 503, failed.text)
            self.assertNotIn('synthetic-private-resolver-detail', failed.text)
            self.assertEqual(self.provider_calls, calls)
            self.secret_error = False
            self.token = self.source_token
            self.assertEqual((await self.deliver()).status_code, 201)
            self.assertEqual(await self.count_deliveries(), 1)
            self.assertNotIn('central.publisher', second.text)
            self.assertFalse(self.token in second.text, 'Credential returned in brief')
        self.closed()

    async def test_deactivation_during_secret_resolution_and_unassigned_or_injected_requests(self):
        await self.rotating()
        async with protocol_lifespan(self.app):
            self.secret_hold = True
            calls = self.provider_calls
            pending = asyncio.create_task(self.deliver())
            try:
                await asyncio.wait_for(self.secret_entered.wait(), 20)
                self.assertEqual((await self.transfer(False)).status_code, 200)
            finally:
                self.secret_hold = False
                self.secret_release.set()
            response = await pending
            self.assertEqual(response.status_code, 409, response.text)
            self.assertEqual(self.provider_calls, calls)
            self.assertEqual(await self.count_deliveries(), 0)
            self.assertEqual((await self.transfer(True)).status_code, 200)
            resolutions = len(self.secret_calls)
            denied = await self.deliver(actor=self.admin)
            self.assertEqual(denied.status_code, 403, denied.text)
            for extra in ({'token_ref': 'caller'}, {'credential_ref': 'caller'}, {'bearer_token': 'caller'}):
                rejected = await self.deliver(extra=extra)
                self.assertEqual(rejected.status_code, 422, rejected.text)
            self.assertEqual(len(self.secret_calls), resolutions)
            self.assertEqual(self.provider_calls, calls)
        self.closed()

    async def test_revoked_inflight_source_token_blocks_commit_then_new_operation_recovers(self):
        await self.rotating()
        async with protocol_lifespan(self.app):
            self.hold_provider = True
            pending = asyncio.create_task(self.deliver())
            try:
                await asyncio.wait_for(self.provider_entered.wait(), 20)
                self.token = self.source_token = 'new-synthetic-revoked-old-token'
            finally:
                self.hold_provider = False
                self.provider_release.set()
            failed = await pending
            self.assertEqual(failed.status_code, 503, failed.text)
            self.assertEqual(await self.count_deliveries(), 0)
            offset = len(self.source_auth)
            restored = await self.deliver()
            self.assertEqual(restored.status_code, 201, restored.text)
            self.assertTrue(all(value == 'Bearer ' + self.token for value in self.source_auth[offset:]))
            self.assertEqual(await self.count_deliveries(), 1)
        self.closed()
