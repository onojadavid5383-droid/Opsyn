"""Issue work through authenticated HTTP, then retain, forward and review evidence."""
import asyncio
from dataclasses import replace
import unittest
from unittest.mock import patch
from urllib.parse import unquote
from uuid import UUID, uuid4
import xml.etree.ElementTree as ET

from fastapi import HTTPException
import httpx
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.modules.field_collection import issuance
from scripts import seed_fttx_reference as ref
from test_field_collection_intake_db import IntakeFixture
from test_field_collection_api_db import PREFIX


class IssuanceJourney(IntakeFixture, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.body = dict(idempotency_key=str(uuid4()), connection_id=self.scope.connection_id,
            design_id=str(self.design_id), target_id=str(self.target), schema_version_id=self.form.version_id,
            assigned_user_id=str(self.engineer.id), reviewer_user_id=str(self.admin.id),
            central_actor_id=123, max_accuracy_m=10, reference_field='work_item_ref')
        self.remote_form = 'matching'

    async def respond(self, request):
        if self.provider_failure:
            return httpx.Response(503)
        base = f'/v1/projects/{self.scope.project_id}/forms/{self.form_id}'
        path = unquote(request.url.path)
        if path == base:
            if self.remote_form == 'missing':
                return httpx.Response(404)
            return httpx.Response(200, json={'version': '1', 'publishedAt': '2026-11-12T00:00:00Z'})
        if path == base + '.xml':
            return httpx.Response(200, content=self.artifact.xml if self.remote_form == 'matching' else b'different')
        return await super().respond(request)

    async def issue(self, body=None, actor=None):
        return await self.http.post(PREFIX + '/work-items', headers=self.headers(actor),
                                    json=self.body if body is None else body)

    async def issued_count(self):
        return await self.db.scalar(text('SELECT count(*) FROM fc_inbox.work_issuances WHERE tenant_id=:t AND idempotency_key=:k'),
            {'t': ref.TENANT_A, 'k': UUID(self.body['idempotency_key'])})

    async def test_issued_assignment_capture_forward_and_separate_review(self):
        response = await self.issue()
        self.assertEqual(response.status_code, 201, response.text)
        data = response.json()['data']
        self.assertFalse(data['reused'])
        self.work = data['id']
        binding = await self.http.get(f'{PREFIX}/work-items/{self.work}/intake-binding', headers=self.headers(self.engineer))
        self.assertEqual(binding.status_code, 200, binding.text)
        for private in ('request_sha256', 'synthetic-provider-secret', 'central_actor_id', 'artifact_xml'):
            self.assertNotIn(private, response.text)
        root = ET.fromstring(self.source.xml)
        root.find('work_item_ref').text = self.work
        self.source = replace(self.source, xml=ET.tostring(root, encoding='utf-8'))
        captured = await self.capture_api()
        self.assertEqual(captured.status_code, 200, captured.text)
        self.receipt = replace(self.receipt, receipt_id=captured.json()['data']['receipt_id'])
        self.assertEqual((await self.forward_api()).status_code, 200)
        denied = await self.http.post(self.receipt_path('review'), headers=self.headers(self.engineer), json={'decision': 'ACCEPT'})
        self.assertEqual(denied.status_code, 403, denied.text)
        accepted = await self.http.post(self.receipt_path('review'), headers=self.headers(), json={'decision': 'ACCEPT'})
        self.assertEqual(accepted.status_code, 200, accepted.text)
        self.assertEqual(accepted.json()['data']['status'], 'ACCEPTED')

    async def test_concurrent_issuance_replay_is_single_and_different_payload_conflicts(self):
        responses = await asyncio.wait_for(asyncio.gather(self.issue(), self.issue()), timeout=25)
        self.assertTrue(all(r.status_code == 201 for r in responses), [r.text for r in responses])
        values = [r.json()['data'] for r in responses]
        self.assertEqual(values[0]['id'], values[1]['id'])
        self.assertEqual(sorted(r['reused'] for r in values), [False, True])
        self.assertEqual(await self.issued_count(), 1)
        changed = await self.issue({**self.body, 'max_accuracy_m': 5})
        self.assertEqual(changed.status_code, 409, changed.text)
        calls = self.provider_calls
        self.assertEqual((await self.transfer(False)).status_code, 200)
        self.provider_failure = True
        replay = await self.issue()
        self.assertEqual(replay.status_code, 201, replay.text)
        self.assertTrue(replay.json()['data']['reused'])
        self.assertEqual(self.provider_calls, calls)

    async def owner_capability(self, owned):
        await self.db.execute(text('''INSERT INTO role_feature_overrides (tenant_id,role_id,feature_key,is_granted)
            VALUES (:t,:r,'deployment.update',true) ON CONFLICT (tenant_id,role_id,feature_key) DO UPDATE SET is_granted=true'''),
            {'t': ref.TENANT_A, 'r': self.engineer.role_id})
        await self.db.execute(text('''UPDATE projects SET owner_id=:u WHERE tenant_id=:t
            AND id=(SELECT project_id FROM designs WHERE id=:d AND tenant_id=:t)'''),
            {'u': self.engineer.id if owned else self.admin.id, 't': ref.TENANT_A, 'd': self.design_id})
        await self.commit_request()

    async def test_capability_requires_project_assignment_and_replay_rechecks_owner(self):
        await self.owner_capability(False)
        denied = await self.issue(actor=self.engineer)
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(self.provider_calls, 0)
        await self.owner_capability(True)
        issued = await self.issue(actor=self.engineer)
        self.assertEqual(issued.status_code, 201, issued.text)
        await self.owner_capability(False)
        denied = await self.issue(actor=self.engineer)
        self.assertEqual(denied.status_code, 403, denied.text)

    async def test_provider_drift_failure_and_revoked_collector_issue_nothing(self):
        for mode in ('missing', 'different'):
            self.remote_form = mode
            response = await self.issue()
            self.assertEqual(response.status_code, 409, response.text)
        self.remote_form = 'matching'
        self.provider_failure = True
        self.assertEqual((await self.issue()).status_code, 503)
        self.provider_failure = False
        self.active = False
        response = await self.issue()
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(await self.issued_count(), 0)

    async def test_connection_deactivation_during_remote_preflight_is_rechecked(self):
        self.hold_provider = True
        pending = asyncio.create_task(self.issue())
        try:
            await asyncio.wait_for(self.provider_entered.wait(), timeout=10)
            self.assertEqual((await self.transfer(False)).status_code, 200)
        finally:
            self.hold_provider = False
            self.provider_release.set()
        response = await asyncio.wait_for(pending, timeout=20)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(await self.issued_count(), 0)

    async def test_invalid_binding_and_injected_failure_roll_back_entire_issuance(self):
        before = await self.db.scalar(text('SELECT count(*) FROM fc_inbox.work_items WHERE design_id=:d'), {'d': self.design_id})
        response = await self.issue({**self.body, 'reference_field': 'box_id'})
        self.assertEqual(response.status_code, 422, response.text)
        async def fail(*args):
            raise HTTPException(503, 'Injected binding storage failure')
        with patch.object(issuance, '_store_binding', fail):
            self.assertEqual((await self.issue()).status_code, 503)
        self.assertEqual(await self.issued_count(), 0)
        after = await self.db.scalar(text('SELECT count(*) FROM fc_inbox.work_items WHERE design_id=:d'), {'d': self.design_id})
        self.assertEqual(before, after)

    async def test_project_ownership_revoked_during_preflight_is_rechecked(self):
        await self.owner_capability(True)
        self.hold_provider = True
        pending = asyncio.create_task(self.issue(actor=self.engineer))
        try:
            await asyncio.wait_for(self.provider_entered.wait(), timeout=10)
            await self.owner_capability(False)
        finally:
            self.hold_provider = False
            self.provider_release.set()
        response = await asyncio.wait_for(pending, timeout=20)
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(await self.issued_count(), 0)

    async def test_closed_package_refuses_new_work_but_preserves_original_replay(self):
        issued = await self.issue()
        self.assertEqual(issued.status_code, 201, issued.text)
        # Arrange a closed package; this is not a claim that acceptance gates passed.
        await self.db.execute(text('''UPDATE deployments SET status='ACCEPTED', accepted_at=clock_timestamp(),
            accepted_by=:u WHERE design_id=:d'''), {'d': self.design_id, 'u': self.admin.id})
        await self.commit_request()
        replay = await self.issue()
        self.assertEqual(replay.status_code, 201, replay.text)
        self.assertTrue(replay.json()['data']['reused'])
        self.assertEqual(replay.json()['data']['id'], issued.json()['data']['id'])
        fresh = await self.issue({**self.body, 'idempotency_key': str(uuid4())})
        self.assertEqual(fresh.status_code, 409, fresh.text)
        self.assertEqual(await self.issued_count(), 1)

    async def test_identity_scope_separation_and_immutable_audit(self):
        self.assertEqual((await self.http.post(PREFIX + '/work-items', json=self.body)).status_code, 401)
        for changed, expected in (({'connection_id': str(uuid4())}, 404), ({'design_id': str(uuid4())}, 404),
                ({'schema_version_id': str(uuid4())}, 409), ({'target_id': str(uuid4())}, 404),
                ({'reviewer_user_id': str(self.engineer.id)}, 422),
                ({'assigned_user_id': str(uuid4())}, 403), ({'bearer_token': 'client-supplied'}, 422)):
            response = await self.issue({**self.body, **changed})
            self.assertEqual(response.status_code, expected, response.text)
        issued = await self.issue()
        self.assertEqual(issued.status_code, 201, issued.text)
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():
                await self.db.execute(text('DELETE FROM fc_inbox.work_issuances WHERE idempotency_key=:k'),
                                      {'k': UUID(self.body['idempotency_key'])})
        await self.db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {'t': str(ref.TENANT_B)})
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.work_issuances')), 0)
        await self.db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {'t': str(ref.TENANT_A)})
