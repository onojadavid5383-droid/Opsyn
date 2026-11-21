"""Real package releases -> assigned collection -> separate existing review."""
import asyncio
from dataclasses import replace
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import text

from app.modules.deployment import service as deployment
from scripts import seed_fttx_reference as ref
from test_field_collection_api_db import PREFIX
from test_field_collection_discovery_db import DiscoveryFixture


class PackageFixture(DiscoveryFixture):
    async def asyncSetUp(self):
        release = deployment.deploy

        async def split(db, tenant, caller, design, note, **kwargs):
            assets = (await db.execute(text('SELECT id FROM net_assets WHERE design_id=:d AND id<>:a'),
                                      {'d': design.id, 'a': self.target})).scalars().all()
            cables = (await db.execute(text('SELECT id FROM net_cables WHERE design_id=:d'),
                                      {'d': design.id})).scalars().all()
            upstream = [{'kind': 'asset', 'id': str(a)} for a in assets]
            upstream += [{'kind': 'cable', 'id': str(c)} for c in cables]
            first = await release(db, tenant, caller, design, note, items=upstream, label='Upstream crew')
            second = await release(db, tenant, caller, design, note,
                                   items=[{'kind': 'asset', 'id': str(self.target)}], label='Assigned box crew')
            self.upstream = UUID(first['deployment']['id'])
            self.assigned_package = UUID(second['deployment']['id'])
            return second

        with patch.object(deployment, 'deploy', split):
            await super().asyncSetUp()
        self.assertNotEqual(self.upstream, self.assigned_package)
        self.assertEqual(await self.db.scalar(text("SELECT count(*) FROM deployments WHERE design_id=:d AND status='IN_PROGRESS'"),
                                             {'d': self.design_id}), 2)

    async def close_assigned(self):
        # State fixture only, not a claim that acceptance requirements were met.
        await self.db.execute(text("UPDATE deployments SET status='ACCEPTED',accepted_at=clock_timestamp() WHERE id=:p"),
                              {'p': self.assigned_package})
        await self.commit_request()

    async def move_target(self, package):
        # Keep the timestamp to test package identity independently of stale timestamps.
        await self.db.execute(text('UPDATE net_assets SET deployment_id=:p WHERE id=:a'),
                              {'p': package, 'a': self.target})
        await self.commit_request()

    async def capture_receipt(self):
        response = await self.capture_api()
        self.assertEqual(response.status_code, 200, response.text)
        self.receipt = replace(self.receipt, receipt_id=response.json()['data']['receipt_id'])
        return response.json()['data']


class PackageCollectionJourney(PackageFixture, unittest.IsolatedAsyncioTestCase):
    async def test_http_issuance_pins_package_and_replay_retains_closed_assignment(self):
        body = {'idempotency_key': str(uuid4()), 'connection_id': self.scope.connection_id,
                'design_id': str(self.design_id), 'target_id': str(self.target),
                'schema_version_id': self.form.version_id, 'assigned_user_id': str(self.engineer.id),
                'reviewer_user_id': str(self.admin.id), 'central_actor_id': 123,
                'max_accuracy_m': 10.0, 'reference_field': 'work_item_ref'}
        first = await self.http.post(PREFIX+'/work-items', headers=self.headers(), json=body)
        self.assertEqual(first.status_code, 201, first.text)
        work_id = UUID(first.json()['data']['id'])
        self.assertEqual(await self.db.scalar(text('SELECT deployment_id FROM fc_inbox.work_items WHERE id=:w'),
                                             {'w': work_id}), self.assigned_package)
        await self.close_assigned()
        replay = await self.http.post(PREFIX+'/work-items', headers=self.headers(), json=body)
        self.assertEqual(replay.status_code, 201, replay.text)
        self.assertTrue(replay.json()['data']['reused'])
        self.assertEqual(replay.json()['data']['id'], str(work_id))
        new_work = await self.http.post(PREFIX+'/work-items', headers=self.headers(),
                                        json={**body, 'idempotency_key': str(uuid4())})
        self.assertEqual(new_work.status_code, 409, new_work.text)
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.work_issuances WHERE work_item_id=:w'),
                                             {'w': work_id}), 1)

    async def test_delivery_discovery_forward_and_review_use_assigned_package(self):
        pinned = await self.db.scalar(text('SELECT deployment_id FROM fc_inbox.work_items WHERE id=:w'), {'w': UUID(self.work)})
        self.assertEqual(pinned, self.assigned_package)
        response = await self.deliver()
        self.assertEqual(response.status_code, 201, response.text)
        repeated = await self.deliver()
        self.assertEqual(repeated.status_code, 201, repeated.text)
        self.assertEqual(response.json()['data']['id'], repeated.json()['data']['id'])
        page = await self.prepared()
        applied = await self.apply(page)
        self.assertEqual(applied.status_code, 200, applied.text)
        self.assertEqual(applied.json()['data']['checkpoint_version'], 1)
        await self.capture_receipt()
        forwarded = await self.forward_api()
        self.assertEqual(forwarded.status_code, 200, forwarded.text)
        submission_id = UUID(forwarded.json()['data']['submission_id'])
        self.assertEqual(await self.db.scalar(text('SELECT deployment_id FROM field_submissions WHERE id=:s'),
                                             {'s': submission_id}), self.assigned_package)
        self.assertEqual(await self.count('field_submissions'), 1)
        self.assertEqual(await self.count('field_evidence'), 2)
        wrong = await self.http.post(self.receipt_path('review'), headers=self.headers(self.engineer), json={'decision': 'ACCEPT'})
        self.assertEqual(wrong.status_code, 403, wrong.text)
        reviewed = await self.http.post(self.receipt_path('review'), headers=self.headers(), json={'decision': 'ACCEPT'})
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.assertEqual(reviewed.json()['data']['status'], 'ACCEPTED')
        self.assertEqual(await self.db.scalar(text('SELECT deployment_id FROM net_assets WHERE id=:a'),
                                             {'a': self.target}), self.assigned_package)
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM field_submissions WHERE deployment_id=:p'),
                                             {'p': self.upstream}), 0)

    async def test_closed_assigned_package_does_not_use_another_open_package(self):
        await self.capture_receipt()
        await self.close_assigned()
        for operation in (self.deliver, self.prepare, self.capture_api, self.forward_api):
            response = await operation()
            self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(await self.count_deliveries(), 0)
        self.assertEqual(await self.count('field_submissions'), 0)
        self.assertEqual(await self.db.scalar(text('SELECT status FROM deployments WHERE id=:p'),
                                             {'p': self.upstream}), 'IN_PROGRESS')

    async def test_existing_forward_replay_survives_package_closure_without_new_submission(self):
        await self.capture_receipt()
        first = await self.forward_api()
        self.assertEqual(first.status_code, 200, first.text)
        await self.close_assigned()
        repeated = await self.forward_api()
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertTrue(repeated.json()['data']['duplicate'])
        self.assertEqual(first.json()['data']['submission_id'], repeated.json()['data']['submission_id'])
        self.assertEqual(await self.count('field_submissions'), 1)
        self.assertEqual(await self.count('field_evidence'), 2)

    async def test_asset_package_drift_refuses_delivery_discovery_and_forward(self):
        await self.capture_receipt()
        await self.move_target(self.upstream)
        for operation in (self.deliver, self.prepare, self.capture_api, self.forward_api):
            with self.subTest(operation=operation.__name__):
                response = await operation()
                self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(await self.count_deliveries(), 0)
        self.assertEqual(await self.count('field_submissions'), 0)

    async def test_package_drift_during_provider_io_is_rechecked(self):
        self.hold_provider = True
        pending = asyncio.create_task(self.deliver())
        try:
            await asyncio.wait_for(self.provider_entered.wait(), timeout=10)
            await self.move_target(self.upstream)
        finally:
            self.hold_provider = False
            self.provider_release.set()
        response = await asyncio.wait_for(pending, timeout=20)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(await self.count_deliveries(), 0)

    async def test_multi_package_authority_and_tenant_still_required(self):
        response = await self.deliver(actor=self.admin)
        self.assertEqual(response.status_code, 403, response.text)
        response = await self.prepare(actor=self.admin)
        self.assertEqual(response.status_code, 403, response.text)
        response = await self.http.post(f'{PREFIX}/work-items/{self.work}/capture',
            headers=self.headers(self.engineer, tenant=ref.TENANT_B), json={'instance_id': self.source.instance_id})
        self.assertEqual(response.status_code, 401, response.text)
        self.assertEqual(await self.count_deliveries(), 0)
        self.assertEqual(await self.count('field_submissions'), 0)
