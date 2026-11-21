"""Audited assignment brief -> manual reference entry -> existing capture/review."""
import asyncio
from dataclasses import replace
import hashlib
import json
import unittest
from unittest.mock import patch
from urllib.parse import unquote
from uuid import UUID, uuid4
import xml.etree.ElementTree as ET

from fastapi import HTTPException
import httpx
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.modules.field_collection import delivery
from scripts import seed_fttx_reference as ref
from test_field_collection_intake_db import IntakeFixture
from test_field_collection_api_db import PREFIX


class DeliveryFixture(IntakeFixture):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.key = str(uuid4())
        self.form_open = True
        self.form_granted = True
        self.malformed_grants = False
        self.remote_xml = self.artifact.xml
        self.assertEqual((await self.configure()).status_code, 200)

    async def respond(self, request):
        path = unquote(request.url.path)
        if self.provider_failure:
            return httpx.Response(503)
        base = f'/v1/projects/{self.scope.project_id}/forms/{self.form_id}'
        if path == base:
            return httpx.Response(200, json={'xmlFormId': self.form_id, 'version': '1',
                'publishedAt': '2026-11-12T00:00:00Z', 'state': 'open' if self.form_open else 'closed'})
        if path == base + '.xml':
            return httpx.Response(200, content=self.remote_xml)
        if path == base + '/assignments/app-user':
            return httpx.Response(200, json={} if self.malformed_grants else
                [{'id': 123, 'type': 'field_key', 'deletedAt': None}] if self.form_granted else [])
        return await super().respond(request)

    async def deliver(self, *, key=None, work=None, actor=None, extra=None):
        return await self.http.post(f'{PREFIX}/work-items/{work or self.work}/deliveries',
            headers=self.headers(actor or self.engineer), json={'idempotency_key': key or self.key, **(extra or {})})

    async def count_deliveries(self):
        return await self.db.scalar(text('SELECT count(*) FROM fc_inbox.deliveries WHERE tenant_id=:t AND work_item_id=:w'),
                                    {'t': ref.TENANT_A, 'w': UUID(self.work)})


class DeliveryJourney(DeliveryFixture, unittest.IsolatedAsyncioTestCase):
    async def test_manual_assignment_brief_capture_forward_and_separate_review(self):
        response = await self.deliver()
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        data = response.json()['data']
        packet = data['packet']
        self.assertEqual(packet['entry_method'], 'manual')
        self.assertEqual(packet['entry_values'], {'work_item_ref': self.work, 'box_id': self.asset['asset_code']})
        self.assertEqual(packet['form']['id'], self.form_id)
        self.assertEqual(packet['form']['version'], '1')
        self.assertEqual(packet['form']['xml_sha256'], hashlib.sha256(self.artifact.xml).hexdigest())
        canonical = json.dumps(packet, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
        self.assertEqual(hashlib.sha256(canonical).hexdigest(), data['packet_sha256'])
        for private in ('synthetic-provider-secret', 'synthetic-collector-token', 'central_actor_id', 'reviewer_user_id', 'latitude', 'longitude'):
            self.assertNotIn(private, response.text)
        self.assertEqual(await self.count('field_submissions'), 0)
        # Simulate manual text entry only; no Android import/auto-prefill is claimed.
        root = ET.fromstring(self.source.xml)
        for key, value in packet['entry_values'].items():
            root.find(key).text = value
        self.source = replace(self.source, xml=ET.tostring(root, encoding='utf-8'))
        captured = await self.capture_api()
        self.assertEqual(captured.status_code, 200, captured.text)
        self.receipt = replace(self.receipt, receipt_id=captured.json()['data']['receipt_id'])
        self.assertEqual((await self.forward_api()).status_code, 200)
        reviewed = await self.http.post(self.receipt_path('review'), headers=self.headers(), json={'decision': 'ACCEPT'})
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.assertEqual(reviewed.json()['data']['status'], 'ACCEPTED')

    async def test_concurrent_delivery_retry_records_one_packet(self):
        responses = await asyncio.wait_for(asyncio.gather(self.deliver(), self.deliver()), timeout=30)
        self.assertTrue(all(r.status_code == 201 for r in responses), [r.text for r in responses])
        data = [r.json()['data'] for r in responses]
        self.assertEqual(data[0]['id'], data[1]['id'])
        self.assertEqual(data[0]['packet'], data[1]['packet'])
        self.assertEqual(sorted(d['reused'] for d in data), [False, True])
        self.assertEqual(await self.count_deliveries(), 1)
        self.form_granted = False
        denied = await self.deliver()
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(await self.count_deliveries(), 1)

    async def test_current_source_access_exact_form_and_outage_are_required(self):
        for change, expected in (({'form_granted': False}, 403), ({'form_open': False}, 403),
                ({'active': False}, 403), ({'remote_xml': b'changed'}, 409),
                ({'malformed_grants': True}, 503), ({'provider_failure': True}, 503)):
            name, value = next(iter(change.items()))
            original = getattr(self, name)
            setattr(self, name, value)
            try:
                response = await self.deliver()
                self.assertEqual(response.status_code, expected, response.text)
            finally:
                setattr(self, name, original)
        self.assertEqual(await self.count_deliveries(), 0)

    async def test_connection_deactivation_during_io_prevents_delivery(self):
        self.hold_provider = True
        pending = asyncio.create_task(self.deliver())
        try:
            await asyncio.wait_for(self.provider_entered.wait(), timeout=10)
            self.assertEqual((await self.transfer(False)).status_code, 200)
        finally:
            self.hold_provider = False
            self.provider_release.set()
        refused = await asyncio.wait_for(pending, timeout=20)
        self.assertEqual(refused.status_code, 409, refused.text)
        self.assertEqual(await self.count_deliveries(), 0)

    async def test_account_revocation_and_target_drift_after_io_are_rechecked(self):
        for changed in ('account', 'target'):
            self.hold_provider = True
            self.provider_entered.clear()
            self.provider_release.clear()
            pending = asyncio.create_task(self.deliver())
            try:
                await asyncio.wait_for(self.provider_entered.wait(), timeout=10)
                if changed == 'account':
                    await self.db.execute(text('UPDATE users SET is_active=false WHERE id=:i'), {'i': self.engineer.id})
                else:
                    await self.db.execute(text('UPDATE net_assets SET updated_at=clock_timestamp() WHERE id=:i'), {'i': self.target})
                await self.commit_request()
            finally:
                self.hold_provider = False
                self.provider_release.set()
            try:
                refused = await asyncio.wait_for(pending, timeout=20)
                self.assertEqual(refused.status_code, 403 if changed == 'account' else 409, refused.text)
            finally:
                if changed == 'account':
                    await self.db.execute(text('UPDATE users SET is_active=true WHERE id=:i'), {'i': self.engineer.id})
                    await self.commit_request()
        self.assertEqual(await self.count_deliveries(), 0)

    async def test_local_audit_failure_rolls_back_then_retry_succeeds(self):
        original = delivery._record
        async def fail_after_insert(*args):
            await original(*args)
            raise HTTPException(503, 'Synthetic audit storage failure')
        with patch.object(delivery, '_record', fail_after_insert):
            self.assertEqual((await self.deliver()).status_code, 503)
        self.assertEqual(await self.count_deliveries(), 0)
        retried = await self.deliver()
        self.assertEqual(retried.status_code, 201, retried.text)
        self.assertFalse(retried.json()['data']['reused'])

    async def test_assignment_scope_request_contract_and_immutable_tenant_audit(self):
        self.assertEqual((await self.http.post(f'{PREFIX}/work-items/{self.work}/deliveries',
                                             json={'idempotency_key': self.key})).status_code, 401)
        self.assertEqual((await self.deliver(actor=self.admin)).status_code, 403)
        self.assertEqual((await self.deliver(work=str(uuid4()))).status_code, 404)
        for extra in ({'entry_values': {}}, {'central_actor_id': 123}, {'url': 'https://other.test'}, {'tenant_id': str(ref.TENANT_B)}):
            self.assertEqual((await self.deliver(extra=extra)).status_code, 422)
        first = await self.deliver()
        self.assertEqual(first.status_code, 201, first.text)
        another = await self.issue_work()
        await self.commit_request()
        self.assertEqual((await self.configure(another)).status_code, 200)
        wrong_key = await self.deliver(work=another)
        self.assertEqual(wrong_key.status_code, 409, wrong_key.text)
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():
                await self.db.execute(text('DELETE FROM fc_inbox.deliveries WHERE work_item_id=:i'), {'i': UUID(self.work)})
        await self.db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {'t': str(ref.TENANT_B)})
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.deliveries')), 0)
        await self.db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {'t': str(ref.TENANT_A)})

    async def test_closed_package_and_inactive_work_do_not_issue_briefs(self):
        for statement in ("UPDATE fc_inbox.work_items SET active=false WHERE id=:i",
                          "UPDATE deployments SET status='ACCEPTED',accepted_at=clock_timestamp() WHERE design_id=:i"):
            if 'work_items' in statement:
                await self.db.execute(text(statement), {'i': UUID(self.work)})
            else:
                await self.db.execute(text('UPDATE fc_inbox.work_items SET active=true WHERE id=:i'), {'i': UUID(self.work)})
                await self.db.execute(text(statement), {'i': self.design_id})
            await self.commit_request()
            response = await self.deliver()
            self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(self.provider_calls, 0)
        self.assertEqual(await self.count_deliveries(), 0)
