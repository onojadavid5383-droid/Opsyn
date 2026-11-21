"""Authenticated collection API -> registered connection -> existing domain services."""
import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
import re
import unittest
from uuid import UUID, uuid4

import asyncpg
import httpx
from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.database import get_db
from app.core.exceptions import register_exception_handlers
from app.core.security import create_access_token
from app.middleware.tenant_middleware import TenantMiddleware
from app.modules.field_collection.central import CentralAdapter, CentralConfig
from app.modules.field_collection.connections import CollectionRuntime, ServerProfile
from app.modules.field_collection.router import register_collection_api
from scripts import seed_fttx_reference as ref
from test_field_collection_bridge_db import BridgeFixture

PREFIX = '/api/v1/field-collection'
PRIVATE_TOKEN = 'synthetic-provider-secret-not-for-responses'


class CollectionApiFixture(BridgeFixture):
    async def prepare_connection_fixture(self):
        self.profile_id = 'central-' + UUID(self.scope.connection_id).hex
        self.profile = ServerProfile(self.profile_id, 'Approved collection pilot', CentralConfig(
            'https://central.test', self.scope.project_id, self.scope.tenant_id, PRIVATE_TOKEN,
            frozenset({'https://central.test'})))
        self.provider_calls = 0
        self.hold_provider = False
        self.provider_entered, self.provider_release = asyncio.Event(), asyncio.Event()
        async def authority(request):
            self.provider_calls += 1
            if self.hold_provider:
                self.provider_entered.set()
                await self.provider_release.wait()
            if hasattr(self, 'provider_handler'):
                return await self.provider_handler(request)
            return httpx.Response(200, json={'id': 123, 'projectId': self.scope.project_id,
                                            'token': 'synthetic-collector-token' if self.active else None})
        self.runtime = CollectionRuntime((self.profile,), adapter_factory=lambda config:
            CentralAdapter(config, transport=httpx.MockTransport(authority)))
        self.serve_api()
        response = await self.http.post(PREFIX + '/connections', headers=self.headers(), json={'profile_id': self.profile_id})
        self.assertEqual(response.status_code, 201, response.text)
        self.connection_id = UUID(response.json()['data']['id'])
        self.scope = replace(self.scope, connection_id=str(self.connection_id))

    def serve_api(self, publication_runtime=None):
        self.app = FastAPI()
        self.app.add_middleware(TenantMiddleware)
        register_exception_handlers(self.app)
        register_collection_api(self.app, self.runtime, inbox=self.inbox, publication_runtime=publication_runtime)
        sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        async def request_db():
            async with sessions.begin() as db:
                yield db
        self.app.dependency_overrides[get_db] = request_db
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url='http://isolated.test')

    async def asyncTearDown(self):
        await self.http.aclose()
        await super().asyncTearDown()

    def headers(self, actor=None, tenant=None):
        person = actor or self.admin
        token = create_access_token(str(getattr(person, 'id', person)),
                                    extra={'tenant_id': str(tenant or ref.TENANT_A)})
        return {'Authorization': 'Bearer ' + token}

    def receipt_path(self, action):
        return f'{PREFIX}/work-items/{self.work}/receipts/{self.receipt.receipt_id}/{action}'

    async def transfer(self, active):
        return await self.http.patch(f'{PREFIX}/connections/{self.connection_id}',
                                     headers=self.headers(), json={'active': active})

    async def forward_api(self, body=None):
        return await self.http.post(self.receipt_path('forward'), headers=self.headers(self.engineer),
                                    json={} if body is None else body)


class CollectionApiJourney(CollectionApiFixture, unittest.IsolatedAsyncioTestCase):
    async def test_configuration_replay_privacy_permissions_and_strict_contracts(self):
        await self.commit_request()
        response = await self.http.post(PREFIX + '/connections', headers=self.headers(), json={'profile_id': self.profile_id})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertTrue(response.json()['data']['reused'])
        self.assertEqual(response.json()['data']['id'], str(self.connection_id))
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.connection_events WHERE connection_id=:c'),
                                             {'c': self.connection_id}), 1)
        for endpoint in ('/profiles', '/connections'):
            response = await self.http.get(PREFIX + endpoint, headers=self.headers())
            self.assertEqual(response.status_code, 200, response.text)
            self.assertNotIn(PRIVATE_TOKEN, response.text)
            self.assertNotIn('tls_ca_file', response.text)
            self.assertEqual((await self.http.get(PREFIX + endpoint, headers=self.headers(self.engineer))).status_code, 403)
        for extra in ({'bearer_token': 'client-secret'}, {'base_url': 'https://elsewhere.test'}, {'tenant_id': str(ref.TENANT_B)}):
            response = await self.http.post(PREFIX + '/connections', headers=self.headers(),
                                            json={'profile_id': self.profile_id, **extra})
            self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual((await self.http.patch(f'{PREFIX}/connections/{self.connection_id}', headers=self.headers(),
                                               json={'active': 'false'})).status_code, 422)
        self.assertEqual((await self.http.get(PREFIX + '/connections')).status_code, 401)
        self.assertEqual((await self.http.get(PREFIX + '/connections', headers=self.headers(tenant=ref.TENANT_B))).status_code, 401)
        self.assertEqual((await self.http.get(PREFIX + '/connections?limit=101', headers=self.headers())).status_code, 422)

    async def test_assigned_metadata_forward_replay_and_review_with_transfer_disabled(self):
        await self.commit_request()
        before = await self.db.scalar(text('SELECT ST_AsText(geom) FROM net_assets WHERE id=:a'), {'a': self.target})
        response = await self.http.get(PREFIX + '/work-items', headers=self.headers(self.engineer))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn(self.work, [row['id'] for row in response.json()['data']])
        self.assertNotIn('central_actor_id', response.text)
        first, repeated = await self.forward_api(), await self.forward_api()
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertTrue(repeated.json()['data']['duplicate'])
        self.assertEqual(first.json()['data']['submission_id'], repeated.json()['data']['submission_id'])
        self.assertEqual(await self.count('field_submissions'), 1)
        self.assertEqual(await self.count('field_evidence'), 2)
        self.assertEqual(await self.db.scalar(text('SELECT ST_AsText(geom) FROM net_assets WHERE id=:a'), {'a': self.target}), before)
        receipts = await self.http.get(f'{PREFIX}/work-items/{self.work}/receipts', headers=self.headers(self.engineer))
        self.assertEqual(receipts.status_code, 200, receipts.text)
        self.assertEqual(receipts.json()['data'][0]['review_status'], 'SUBMITTED')
        for private in ('original_xml', 'reported_values', 'source_metadata', PRIVATE_TOKEN):
            self.assertNotIn(private, receipts.text)
        wrong = await self.http.post(self.receipt_path('review'), headers=self.headers(self.engineer), json={'decision': 'ACCEPT'})
        self.assertEqual(wrong.status_code, 403, wrong.text)
        self.assertEqual((await self.transfer(False)).status_code, 200)
        accepted = await self.http.post(self.receipt_path('review'), headers=self.headers(),
                                        json={'decision': 'ACCEPT', 'note': 'Retained evidence reviewed'})
        self.assertEqual(accepted.status_code, 200, accepted.text)
        self.assertEqual(accepted.json()['data']['status'], 'ACCEPTED')
        self.assertNotEqual(await self.db.scalar(text('SELECT ST_AsText(geom) FROM net_assets WHERE id=:a'), {'a': self.target}), before)

    async def test_capable_unassigned_admin_cannot_read_or_forward_work(self):
        outsider = uuid4()
        await self.db.execute(text('''INSERT INTO users
            (id,tenant_id,username,email,password_hash,role_id,is_active,is_deleted,created_at,updated_at)
            SELECT :i,tenant_id,:name,:email,password_hash,role_id,true,false,clock_timestamp(),clock_timestamp()
            FROM users WHERE id=:admin'''), {'i': outsider, 'name': 'if-outsider-' + outsider.hex,
            'email': outsider.hex + '@example.test', 'admin': self.admin.id})
        await self.commit_request()
        response = await self.http.get(PREFIX + '/work-items', headers=self.headers(outsider))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['data'], [])
        self.assertEqual((await self.http.get(f'{PREFIX}/work-items/{self.work}', headers=self.headers(outsider))).status_code, 404)
        response = await self.http.post(self.receipt_path('forward'), headers=self.headers(outsider), json={})
        self.assertEqual(response.status_code, 404, response.text)
        self.assertEqual(self.provider_calls, 0)

    async def test_disabled_connection_and_profile_rebinding_fail_without_provider_io(self):
        await self.commit_request()
        self.assertEqual((await self.transfer(False)).status_code, 200)
        refused = await self.forward_api()
        self.assertEqual(refused.status_code, 409, refused.text)
        self.assertEqual(self.provider_calls, 0)
        self.assertEqual((await self.transfer(True)).status_code, 200)
        drift = CollectionRuntime((replace(self.profile, config=replace(self.profile.config, project_id=99)),))
        with self.assertRaises(HTTPException) as error:
            await drift.adapter(self.db, ref.TENANT_A, self.connection_id)
        self.assertEqual(error.exception.status_code, 409)
        injected = await self.forward_api({'caller_id': str(self.admin.id), 'base_url': 'https://elsewhere.test'})
        self.assertEqual(injected.status_code, 422, injected.text)
        self.assertEqual(self.provider_calls, 0)
        self.assertEqual(await self.count('field_submissions'), 0)
        actions = (await self.db.execute(text('''SELECT action FROM fc_inbox.connection_events WHERE connection_id=:c
            ORDER BY occurred_at'''), {'c': self.connection_id})).scalars().all()
        self.assertEqual(actions, ['CREATED', 'TRANSFER_DISABLED', 'TRANSFER_ENABLED'])

    async def test_connection_disabled_during_provider_wait_rolls_back_forward(self):
        await self.commit_request()
        self.hold_provider = True
        pending = asyncio.create_task(self.forward_api())
        try:
            await asyncio.wait_for(self.provider_entered.wait(), timeout=10)
            self.assertEqual((await self.transfer(False)).status_code, 200)
        finally:
            self.provider_release.set()
            result = await asyncio.wait_for(pending, timeout=15)
        self.assertEqual(result.status_code, 409, result.text)
        self.assertEqual(await self.count('field_submissions'), 0)
        self.assertEqual(await self.count('field_evidence'), 0)

    async def test_current_capture_permission_and_staff_status_are_enforced(self):
        await self.db.execute(text("DELETE FROM department_feature_grants WHERE tenant_id=:t AND feature_key='asbuilt.capture'"), {'t': ref.TENANT_A})
        await self.db.execute(text("DELETE FROM role_feature_overrides WHERE tenant_id=:t AND role_id=:r AND feature_key='asbuilt.capture'"),
                              {'t': ref.TENANT_A, 'r': self.engineer.role_id})
        await self.commit_request()
        response = await self.forward_api()
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual((await self.http.get(f'{PREFIX}/work-items/{self.work}', headers=self.headers(self.engineer))).status_code, 403)
        await self.db.execute(text('UPDATE users SET is_active=false WHERE id=:u'), {'u': self.engineer.id})
        await self.commit_request()
        try:
            self.assertEqual((await self.forward_api()).status_code, 403)
        finally:
            await self.db.execute(text('UPDATE users SET is_active=true WHERE id=:u'), {'u': self.engineer.id})
            await self.commit_request()
        self.assertEqual(self.provider_calls, 0)

    async def test_connection_tenant_fk_and_immutable_metadata_grants(self):
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():
                await self.db.execute(text("UPDATE fc_inbox.connections SET base_url='https://elsewhere.test' WHERE id=:c"), {'c': self.connection_id})
        with self.assertRaises(asyncpg.ForeignKeyViolationError):
            await self.inbox.register_publication(replace(self.scope, project_id=99), self.artifact)
        await self.db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {'t': str(ref.TENANT_B)})
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.connections')), 0)

    async def test_missing_database_guard_refuses_api_before_provider_io(self):
        await self.commit_request()
        database = self.engine.url.database
        self.assertRegex(database, re.compile(r'^if_bridge_[0-9a-f]{16}$'))
        private = Path(__file__).resolve().parents[3] / '.if-tools/inbox-test/credentials.json'
        owner = await asyncpg.connect(host=os.environ['IF_DB_HOST'], port=int(os.environ['IF_DB_PORT']),
            database=database, user='postgres', password=json.loads(private.read_text())['admin_password'])
        try:
            await owner.execute('ALTER TABLE field_submissions DISABLE TRIGGER if_receipt_review_guard')
            response = await self.forward_api()
            self.assertEqual(response.status_code, 503, response.text)
            self.assertEqual(self.provider_calls, 0)
        finally:
            await owner.execute('ALTER TABLE field_submissions ENABLE TRIGGER if_receipt_review_guard')
            await owner.close()
