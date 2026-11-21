"""Current JWT -> durable job/lease -> existing discovery -> separate review."""
import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.modules.field_collection import jobs
from scripts import seed_fttx_reference as ref
from test_field_collection_discovery_db import DiscoveryFixture


class JobJourney(DiscoveryFixture, unittest.IsolatedAsyncioTestCase):
    def job_url(self, job=None, action=None):
        return self.endpoint('discovery-jobs') + (f'/{job}' if job else '') + (f'/{action}' if action else '')

    async def make_job(self, key=None):
        response = await self.http.post(self.job_url(), headers=self.headers(self.engineer),
                                        json={'idempotency_key': key or str(uuid4())})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()['data']

    async def action(self, job, action, body=None, actor=None):
        return await self.http.post(self.job_url(job, action), headers=self.headers(actor or self.engineer), json=body or {})

    async def claim(self, job):
        response = await self.action(job, 'claim')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        return response.json()['data']['lease']['token']

    async def step(self, job, token):
        return await self.action(job, 'step', {'lease_token': token})

    async def advance(self, job):
        response = await self.step(job, await self.claim(job))
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()['data']

    async def due(self, job):
        await self.db.execute(text('''UPDATE fc_inbox.discovery_jobs SET next_attempt_at=clock_timestamp()-interval '1 second'
            WHERE tenant_id=:t AND id=:j'''), {'t': ref.TENANT_A, 'j': UUID(job)})
        await self.commit_request()

    async def state(self, job):
        response = await self.http.get(self.job_url(job), headers=self.headers(self.engineer))
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()['data']

    async def respond(self, request):
        if getattr(self, 'check_network_locks', False):
            async with self.pool.acquire() as connection:
                count = await connection.fetchval('''SELECT count(*) FROM pg_locks
                    WHERE database=(SELECT oid FROM pg_database WHERE datname=current_database())
                      AND relation='fc_inbox.discovery_jobs'::regclass
                      AND mode IN ('RowShareLock','RowExclusiveLock')''')
                self.assertEqual(count, 0, 'Provider I/O held a job mutation lock')
        return await super().respond(request)

    async def test_job_prepare_capture_and_separate_review(self):
        key = str(uuid4())
        data = await self.make_job(key)
        job = data['id']
        self.assertEqual((await self.make_job(key))['id'], job)
        self.assertTrue((await self.make_job(key))['reused'])
        self.check_network_locks = True
        self.assertEqual((await self.advance(job))['state'], 'READY')
        self.assertEqual((await self.advance(job))['state'], 'SUCCEEDED')
        state = await self.state(job)
        self.assertEqual((state['claims'], state['steps'], state['failures']), (2, 2, 0))
        self.assertEqual([e['action'] for e in state['events']], ['CREATED','CLAIMED','STEP','CLAIMED','STEP'])
        for private in ('lease_token', 'lease_until', 'page_id', 'cursor', self.source.instance_id, 'original_xml'):
            self.assertNotIn(private, str(state))
        self.assertEqual(await self.receipt_count(), 1)
        self.assertEqual(await self.count('field_submissions'), 0)
        self.receipt = replace(self.receipt, receipt_id=(await self.db.scalar(text(
            'SELECT receipt_id FROM fc_inbox.work_receipts WHERE work_item_id=:w'), {'w': UUID(self.work)})))
        self.assertEqual((await self.forward_api()).status_code, 200)
        reviewed = await self.http.post(self.receipt_path('review'), headers=self.headers(), json={'decision': 'ACCEPT'})
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.assertEqual(reviewed.json()['data']['status'], 'ACCEPTED')

    async def test_cancel_during_capture_rolls_back_progress_but_retains_raw(self):
        job = (await self.make_job())['id']
        await self.advance(job)
        token = await self.claim(job)
        self.hold_provider = True
        task = asyncio.create_task(self.step(job, token))
        try:
            await asyncio.wait_for(self.provider_entered.wait(), 15)
            self.assertEqual((await self.action(job, 'cancel')).json()['data']['state'], 'CANCELLED')
        finally:
            self.hold_provider = False
            self.provider_release.set()
        response = await asyncio.wait_for(task, 60)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual((await self.state(job))['state'], 'CANCELLED')
        self.assertEqual((await self.status()).json()['data']['checkpoint_version'], 0)
        self.assertEqual(await self.receipt_count(), 1)
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.work_receipts WHERE work_item_id=:w'),
                                             {'w': UUID(self.work)}), 0)
        page = (await self.status()).json()['data']['page']['id']
        self.assertEqual((await self.apply(page)).status_code, 200)
        self.assertEqual(await self.receipt_count(), 1)

    async def test_job_event_failure_rolls_back_checkpoint_then_lease_retries(self):
        job = (await self.make_job())['id']
        await self.advance(job)
        original = jobs._event
        failed = False
        async def fail_after_event(db, row, actor, action):
            nonlocal failed
            await original(db, row, actor, action)
            if action == 'STEP' and row['state'] == 'SUCCEEDED' and not failed:
                failed = True
                raise HTTPException(503, 'Synthetic local audit write failure; never export this detail')
        with patch.object(jobs, '_event', fail_after_event):
            result = await self.advance(job)
        self.assertEqual(result['state'], 'RETRY')
        self.assertEqual(result['code'], 'SOURCE_UNAVAILABLE')
        self.assertEqual((await self.status()).json()['data']['checkpoint_version'], 0)
        self.assertEqual(await self.receipt_count(), 1)
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.work_receipts WHERE work_item_id=:w'),
                                             {'w': UUID(self.work)}), 0)
        await self.due(job)
        self.assertEqual((await self.advance(job))['state'], 'SUCCEEDED')
        self.assertEqual((await self.status()).json()['data']['checkpoint_version'], 1)
        self.assertEqual(await self.receipt_count(), 1)

    async def test_exclusive_claim_expired_lease_and_duplicate_step_fencing(self):
        job = (await self.make_job())['id']
        another = await self.http.post(self.job_url(), headers=self.headers(self.engineer),
                                        json={'idempotency_key': str(uuid4())})
        self.assertEqual(another.status_code, 409)
        claims = await asyncio.gather(self.action(job, 'claim'), self.action(job, 'claim'))
        self.assertEqual(sorted(r.status_code for r in claims), [200, 409])
        old = next(r.json()['data']['lease']['token'] for r in claims if r.status_code == 200)
        async def later(db):
            return datetime.now(timezone.utc) + timedelta(minutes=6)
        with patch.object(jobs, '_now', later):
            token = await self.claim(job)
        calls = self.provider_calls
        self.assertEqual((await self.step(job, old)).status_code, 409)
        self.assertEqual(self.provider_calls, calls)
        self.assertEqual((await self.step(job, token)).json()['data']['state'], 'READY')
        token = await self.claim(job)
        results = await asyncio.gather(self.step(job, token), self.step(job, token))
        self.assertEqual(sorted(r.status_code for r in results), [200, 409])
        self.assertEqual((await self.state(job))['state'], 'SUCCEEDED')
        self.assertEqual(await self.receipt_count(), 1)

    async def test_transient_retry_due_time_exhaustion_and_sanitized_events(self):
        job = (await self.make_job())['id']
        self.provider_failure = True
        for attempt in range(1, 4):
            result = await self.advance(job)
            self.assertEqual(result['failures'], attempt)
            self.assertEqual(result['state'], 'RETRY' if attempt < 3 else 'PAUSED')
            self.assertEqual(result['code'], 'SOURCE_UNAVAILABLE')
            if attempt < 3:
                calls = self.provider_calls
                self.assertEqual((await self.action(job, 'claim')).status_code, 409)
                self.assertEqual(self.provider_calls, calls)
                await self.due(job)
        self.assertIsNone((await self.action(job, 'claim')).json()['data']['lease'])
        self.assertEqual(await self.receipt_count(), 0)
        self.assertEqual((await self.status()).json()['data']['checkpoint_version'], 0)
        state = await self.state(job)
        self.assertEqual(len(state['events']), 7)
        self.assertNotIn('central.test', str(state))
        self.assertEqual((await self.make_job())['state'], 'READY')

    async def test_pending_media_job_retries_same_saved_page_and_repairs(self):
        job = (await self.make_job())['id']
        await self.advance(job)
        original = self.source
        missing = replace(original.attachments[0], content=None)
        self.sources[original.instance_id] = replace(original, attachments=(missing, *original.attachments[1:]))
        result = await self.advance(job)
        self.assertEqual((result['state'], result['code']), ('RETRY', 'EVIDENCE_BLOCKED'))
        self.assertEqual((await self.status()).json()['data']['checkpoint_version'], 0)
        self.sources[original.instance_id] = original
        await self.due(job)
        self.assertEqual((await self.advance(job))['state'], 'SUCCEEDED')
        self.assertEqual(self.feed_calls, 1)
        self.assertEqual(await self.receipt_count(), 1)

    async def test_current_authority_strict_contracts_rls_and_immutable_audit(self):
        self.assertEqual((await self.http.post(self.job_url(), json={'idempotency_key': str(uuid4())})).status_code, 401)
        self.assertEqual((await self.http.post(self.job_url(), headers=self.headers(),
            json={'idempotency_key': str(uuid4())})).status_code, 403)
        for extra in ({'actor_id': str(self.admin.id)}, {'cursor': 'x'}, {'expires_in': 999999}, {'token': 'secret'}):
            response = await self.http.post(self.job_url(), headers=self.headers(self.engineer),
                json={'idempotency_key': str(uuid4()), **extra})
            self.assertEqual(response.status_code, 422, response.text)
        job = (await self.make_job())['id']
        self.assertEqual((await self.http.get(self.job_url(job), headers=self.headers(tenant=ref.TENANT_B))).status_code, 401)
        self.assertEqual((await self.action(job, 'claim', {'lease_token': str(uuid4())})).status_code, 422)
        for statement in ('UPDATE fc_inbox.discovery_job_events SET code=NULL WHERE job_id=:j',
                          'DELETE FROM fc_inbox.discovery_jobs WHERE id=:j',
                          "UPDATE fc_inbox.discovery_jobs SET expires_at=clock_timestamp()+interval '2 days' WHERE id=:j"):
            with self.assertRaises(DBAPIError):
                async with self.db.begin_nested():
                    await self.db.execute(text(statement), {'j': UUID(job)})
        async with self.db.begin_nested() as nested:
            await self.db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {'t': str(ref.TENANT_B)})
            self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.discovery_jobs WHERE id=:j'), {'j': UUID(job)}), 0)
            self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.discovery_job_events WHERE job_id=:j'), {'j': UUID(job)}), 0)
            await nested.rollback()
        await self.commit_request()
        token = await self.claim(job)
        self.hold_provider = True
        task = asyncio.create_task(self.step(job, token))
        try:
            await asyncio.wait_for(self.provider_entered.wait(), 15)
            await self.db.execute(text('''UPDATE role_feature_overrides SET is_granted=false
                WHERE tenant_id=:t AND role_id=:r AND feature_key='asbuilt.capture' '''),
                {'t': ref.TENANT_A, 'r': self.engineer.role_id})
            await self.commit_request()
        finally:
            self.hold_provider = False
            self.provider_release.set()
        try:
            self.assertEqual((await asyncio.wait_for(task, 60)).status_code, 403)
        finally:
            await self.db.execute(text('''UPDATE role_feature_overrides SET is_granted=true
                WHERE tenant_id=:t AND role_id=:r AND feature_key='asbuilt.capture' '''),
                {'t': ref.TENANT_A, 'r': self.engineer.role_id})
            await self.commit_request()
        self.assertEqual((await self.state(job))['state'], 'RUNNING')
        self.assertEqual((await self.status()).json()['data']['checkpoint_version'], 0)
        self.assertEqual((await self.action(job, 'cancel')).json()['data']['state'], 'CANCELLED')

    async def test_expiry_and_claim_budget_pause_without_provider_calls(self):
        job = (await self.make_job())['id']
        calls = self.provider_calls
        async def expired(db):
            return datetime.now(timezone.utc) + timedelta(hours=2)
        with patch.object(jobs, '_now', expired):
            response = await self.action(job, 'claim')
        self.assertEqual(response.json()['data']['state'], 'EXPIRED')
        self.assertIsNone(response.json()['data']['lease'])
        self.assertEqual(self.provider_calls, calls)
        job = (await self.make_job())['id']
        await self.db.execute(text('UPDATE fc_inbox.discovery_jobs SET claims=50 WHERE id=:j'), {'j': UUID(job)})
        await self.commit_request()
        result = (await self.action(job, 'claim')).json()['data']
        self.assertEqual((result['state'], result['code']), ('PAUSED', 'STEP_LIMIT'))
        self.assertIsNone(result['lease'])
        self.assertEqual(self.provider_calls, calls)
