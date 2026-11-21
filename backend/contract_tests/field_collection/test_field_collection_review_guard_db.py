"""Existing JWT-authenticated review API -> actual constraint/geometry/audit DB."""
import asyncio
from dataclasses import replace
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.database import get_db
from app.core.exceptions import register_exception_handlers
from app.core.security import create_access_token
from app.middleware.tenant_middleware import TenantMiddleware
from app.modules.deployment.router import router
from app.modules.deployment import service as deployment
from app.modules.field_collection.deployment_bridge import review_position
from app.modules.field_collection import deployment_bridge as bridge
from app.modules.field_collection.review_guard import is_receipt_guard_error, register_review_guard_handler
from scripts import seed_fttx_reference as ref
from test_field_collection_bridge_db import BridgeFixture


class ReviewGuardJourney(BridgeFixture, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.app = FastAPI()
        self.app.add_middleware(TenantMiddleware)
        register_exception_handlers(self.app)
        register_review_guard_handler(self.app)
        self.app.include_router(router, prefix='/api/v1')
        sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        async def request_db():
            async with sessions.begin() as db:
                yield db
        # Only the DB factory changes: JWT verification, user loading, RBAC,
        # audited dependency, existing route/service and commit/rollback are real.
        self.app.dependency_overrides[get_db] = request_db
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url='http://isolated.test')

    async def asyncTearDown(self):
        await self.http.aclose()
        await super().asyncTearDown()

    def token(self, actor=None, tenant=None):
        return create_access_token(str((actor or self.admin).id), extra={'tenant_id': str(tenant or ref.TENANT_A)})

    async def api_review(self, submission_id, action='accept', actor=None, token=None):
        return await self.http.post(
            f'/api/v1/designs/{self.design_id}/deployment/submissions/{submission_id}/{action}',
            headers={'Authorization': 'Bearer ' + (token or self.token(actor))}, json={'note': 'Field evidence reviewed'})

    async def persisted(self):
        row = (await self.db.execute(text('''SELECT ST_AsText(geom) AS geom,
            (SELECT count(*) FROM network_audit_log WHERE entity_id=:a) AS audit_count
            FROM net_assets WHERE id=:a'''), {'a': self.target})).mappings().one()
        return dict(row)

    async def test_conflict_generic_acceptance_rolls_back_then_rejection_works(self):
        sent = await self.forward()
        await self.commit_request()
        before = await self.persisted()
        conflict = replace(self.source, xml=self.source.xml.replace(self.asset['asset_code'].encode(), b'CONFLICT'))
        self.assertEqual((await self.inbox.capture(self.scope, self.artifact, conflict)).status, 'CONFLICT')
        response = await self.api_review(sent['submission_id'])
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()['code'], 'field_collection_review_blocked')
        self.assertEqual(await self.persisted(), before)
        self.assertEqual(await self.db.scalar(text('SELECT status FROM field_submissions WHERE id=:s'),
                                             {'s': UUID(sent['submission_id'])}), 'SUBMITTED')
        response = await self.api_review(sent['submission_id'], 'reject')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['data']['status'], 'REJECTED')

    async def test_capable_capturer_cannot_review_generic_route(self):
        sent = await self.forward()
        await self.db.execute(text('''INSERT INTO role_feature_overrides (tenant_id,role_id,feature_key,is_granted)
            VALUES (:t,:r,'deployment.update',true) ON CONFLICT (tenant_id,role_id,feature_key)
            DO UPDATE SET is_granted=true'''), {'t': ref.TENANT_A, 'r': self.engineer.role_id})
        await self.commit_request()
        before = await self.persisted()
        response = await self.api_review(sent['submission_id'], actor=self.engineer)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()['code'], 'field_collection_review_blocked')
        self.assertEqual(await self.persisted(), before)

    async def test_valid_generic_review_accepts_with_audited_actor(self):
        sent = await self.forward()
        await self.commit_request()
        before = await self.persisted()
        response = await self.api_review(sent['submission_id'])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['data']['status'], 'ACCEPTED')
        after = await self.persisted()
        self.assertNotEqual(after['geom'], before['geom'])
        self.assertGreater(after['audit_count'], before['audit_count'])
        actor = await self.db.scalar(text('''SELECT actor_id FROM network_audit_log
            WHERE entity_id=:a ORDER BY occurred_at DESC LIMIT 1'''), {'a': self.target})
        self.assertEqual(actor, self.admin.id)

    async def test_authentication_tenant_and_deactivated_reviewer_denied(self):
        sent = await self.forward()
        await self.commit_request()
        url = f'/api/v1/designs/{self.design_id}/deployment/submissions/{sent["submission_id"]}/accept'
        self.assertEqual((await self.http.post(url, json={})).status_code, 401)
        self.assertEqual((await self.api_review(sent['submission_id'], token='invalid-token')).status_code, 401)
        self.assertEqual((await self.api_review(sent['submission_id'], token=self.token(tenant=ref.TENANT_B))).status_code, 401)
        await self.db.execute(text('UPDATE users SET is_active=false WHERE id=:u'), {'u': self.admin.id})
        await self.commit_request()
        try:
            self.assertEqual((await self.api_review(sent['submission_id'])).status_code, 403)
        finally:
            await self.db.execute(text('UPDATE users SET is_active=true WHERE id=:u'), {'u': self.admin.id})
            await self.commit_request()

    async def test_inactive_work_item_blocks_generic_acceptance(self):
        sent = await self.forward()
        await self.db.execute(text('UPDATE fc_inbox.work_items SET active=false WHERE id=:i'), {'i': UUID(self.work)})
        await self.commit_request()
        before = await self.persisted()
        response = await self.api_review(sent['submission_id'])
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(await self.persisted(), before)

    async def test_provenance_cannot_be_relabelled_after_forward(self):
        sent = await self.forward()
        for update in ("client_op_id='ordinary'", "payload='{}'::jsonb", "submitted_by=NULL"):
            with self.assertRaises(DBAPIError) as error:
                async with self.db.begin_nested():
                    await self.db.execute(text(f'UPDATE field_submissions SET {update} WHERE id=:s'),
                                          {'s': UUID(sent['submission_id'])})
            self.assertTrue(is_receipt_guard_error(error.exception))

    async def test_reserved_unlinked_submission_cannot_be_accepted(self):
        await self.commit_request()
        url = f'/api/v1/designs/{self.design_id}/deployment/submissions'
        created = await self.http.post(url, headers={'Authorization': 'Bearer ' + self.token(self.engineer)},
            json={'kind': 'ASSET_POSITION', 'target_id': str(self.target), 'client_op_id': 'if:unlinked',
                  'payload': {'geometry': {'type': 'Point', 'coordinates': [self.asset['x'], self.asset['y']]}}})
        self.assertEqual(created.status_code, 201, created.text)
        response = await self.api_review(created.json()['data']['id'])
        self.assertEqual(response.status_code, 409, response.text)

    async def test_ordinary_manual_submission_still_uses_existing_review(self):
        await self.commit_request()
        created = await self.http.post(f'/api/v1/designs/{self.design_id}/deployment/submissions',
            headers={'Authorization': 'Bearer ' + self.token(self.engineer)},
            json={'kind': 'ASSET_POSITION', 'target_id': str(self.target), 'client_op_id': 'manual-review',
                  'payload': {'geometry': {'type': 'Point', 'coordinates': [self.asset['x'], self.asset['y']]}}})
        self.assertEqual(created.status_code, 201, created.text)
        response = await self.api_review(created.json()['data']['id'])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['data']['status'], 'ACCEPTED')

    async def test_generic_and_wrapper_reviews_serialize(self):
        sent = await self.forward()
        await self.commit_request()
        async def wrapped():
            sessions = async_sessionmaker(self.engine, expire_on_commit=False)
            try:
                async with sessions.begin() as db:
                    result = await review_position(db, self.scope, self.admin.id, self.work,
                                                   self.receipt.receipt_id, 'ACCEPT', 'Reviewed')
                return 200, result['status']
            except HTTPException as error:
                return error.status_code, None
        async def generic():
            response = await self.api_review(sent['submission_id'])
            return response.status_code, response.json().get('data', {}).get('status')
        results = await asyncio.wait_for(asyncio.gather(generic(), wrapped()), timeout=15)
        self.assertEqual(sorted(result[0] for result in results), [200, 409])
        self.assertEqual([result[1] for result in results].count('ACCEPTED'), 1)

    async def test_review_and_different_forward_serialize_on_existing_design_lock(self):
        sent = await self.forward()
        await self.commit_request()
        new_id = 'uuid:' + str(uuid4())
        source = replace(self.source, instance_id=new_id, revision_id=new_id,
            xml=self.source.xml.replace(self.source.instance_id.encode(), new_id.encode()),
            metadata={'instanceId': new_id, 'currentVersion': {'instanceId': new_id, 'submitterId': 123}})
        receipt = await self.inbox.capture(self.scope, self.artifact, source)
        locked, proceed, reviewing = asyncio.Event(), asyncio.Event(), asyncio.Event()
        original = bridge._bound
        original_open = deployment._require_open
        async def pause_after_lock(*args, **kwargs):
            result = await original(*args, **kwargs)
            if kwargs.get('lock'):
                locked.set()
                await proceed.wait()
            return result
        async def mark_review(*args, **kwargs):
            reviewing.set()
            return await original_open(*args, **kwargs)
        async def forward():
            sessions = async_sessionmaker(self.engine, expire_on_commit=False)
            try:
                async with sessions.begin() as db:
                    await bridge.forward_position(db, self.scope, self.engineer.id,
                                                  self.work, receipt.receipt_id, self.central)
                return 200
            except HTTPException as error:
                return error.status_code
        with patch.object(bridge, '_bound', pause_after_lock), patch.object(deployment, '_require_open', mark_review):
            task = asyncio.create_task(forward())
            review_task = None
            try:
                await asyncio.wait_for(locked.wait(), timeout=5)
                review_task = asyncio.create_task(self.api_review(sent['submission_id']))
                await asyncio.wait_for(reviewing.wait(), timeout=5)
            finally:
                proceed.set()
                result = await asyncio.wait_for(task, timeout=10)
                if review_task is not None:
                    response = await asyncio.wait_for(review_task, timeout=10)
        self.assertEqual(result, 200)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(await self.count('field_submissions'), 2)
