"""Committed discovery pages -> one durable receipt per call -> checkpoint recovery."""
import asyncio
from dataclasses import replace
import unittest
from unittest.mock import patch
from urllib.parse import urlencode, unquote
from uuid import UUID, uuid4
import xml.etree.ElementTree as ET

from fastapi import HTTPException
import httpx
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.modules.field_collection import discovery
from app.modules.field_collection.receipts import Attachment
from scripts import seed_fttx_reference as ref
from test_field_collection_delivery_db import DeliveryFixture
from test_field_collection_api_db import PREFIX


class DiscoveryFixture(DeliveryFixture):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.sources = {self.source.instance_id: self.source}
        self.pages = {None: ([self.feed_row(self.source)], None)}
        self.feed_calls = 0
        self.bad_link = None
        self.check_network_locks = False

    def feed_row(self, source, *, work=None):
        return {'__id': source.instance_id, '__system': {'submitterId': '123'},
                'work_item_ref': work or self.work, 'box_id': self.asset['asset_code']}

    def new_source(self, *, instance=None, revision=None):
        instance = instance or 'uuid:' + str(uuid4())
        revision = revision or instance
        root = ET.fromstring(self.source.xml)
        root.find('meta/instanceID').text = revision
        return replace(self.source, instance_id=instance, revision_id=revision, xml=ET.tostring(root, encoding='utf-8'),
            metadata={'instanceId': instance, 'currentVersion': {'instanceId': revision, 'submitterId': 123}})

    async def respond(self, request):
        if getattr(self, 'check_network_locks', False):
            async with self.pool.acquire() as connection:
                count = await connection.fetchval('''SELECT count(*) FROM pg_locks
                    WHERE database=(SELECT oid FROM pg_database WHERE datname=current_database())
                      AND relation IN ('public.designs'::regclass,'fc_inbox.work_items'::regclass,
                                       'fc_inbox.discovery_checkpoints'::regclass)
                      AND mode IN ('RowShareLock','RowExclusiveLock')''')
                self.assertEqual(count, 0, 'Provider I/O held local mutation/row-lock table locks')
        path = unquote(request.url.path)
        base = f'/v1/projects/{self.scope.project_id}/forms/{self.form_id}'
        if path == base + '.svc/Submissions':
            self.feed_calls += 1
            if self.provider_failure:
                return httpx.Response(503)
            self.assertEqual(request.url.params['$top'], '5')
            self.assertEqual(request.url.params['$filter'], '__system/submitterId eq 123')
            self.assertEqual(request.url.params['$select'], '__id,work_item_ref,box_id,__system/submitterId')
            rows, token = self.pages[request.url.params.get('$skiptoken')]
            payload = {'value': rows}
            if token is not None:
                payload['@odata.nextLink'] = self.bad_link or 'https://central.test' + base + '.svc/Submissions?' + urlencode({
                    '$top': '5', '$filter': '__system/submitterId eq 123',
                    '$select': '__id,work_item_ref,box_id,__system/submitterId', '$skiptoken': token})
            return httpx.Response(200, json=payload)
        for source in getattr(self, 'sources', {}).values():
            entry = base + '/submissions/' + source.instance_id
            version = entry + '/versions/' + source.revision_id
            if path == entry:
                return httpx.Response(200, json=source.metadata)
            if path == version + '.xml':
                return httpx.Response(200, content=source.xml)
            if path == version + '/attachments':
                return httpx.Response(200, json=[{'name': a.name, 'exists': a.content is not None} for a in source.attachments])
            for media in source.attachments:
                if path == version + '/attachments/' + media.name:
                    return httpx.Response(404) if media.content is None else httpx.Response(200,
                        content=media.content, headers={'content-type': media.media_type})
        return await super().respond(request)

    def endpoint(self, suffix):
        return f'{PREFIX}/work-items/{self.work}/{suffix}'

    async def status(self, actor=None):
        return await self.http.get(self.endpoint('discovery'), headers=self.headers(actor or self.engineer))

    async def prepare(self, version=0, *, actor=None, extra=None):
        return await self.http.post(self.endpoint('discovery-pages'), headers=self.headers(actor or self.engineer),
                                    json={'checkpoint_version': version, **(extra or {})})

    async def prepared(self, version=0):
        response = await self.prepare(version)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()['data']['id']

    async def apply(self, page, *, actor=None, extra=None):
        return await self.http.post(self.endpoint(f'discovery-pages/{page}/capture'),
            headers=self.headers(actor or self.engineer), json=extra or {})

class DiscoveryJourney(DiscoveryFixture, unittest.IsolatedAsyncioTestCase):
    async def test_discover_capture_checkpoint_and_existing_review(self):
        self.assertEqual((await self.status()).json()['data']['checkpoint_version'], 0)
        page = await self.prepared()
        self.assertEqual(await self.receipt_count(), 0)
        result = await self.apply(page)
        self.assertEqual(result.status_code, 200, result.text)
        data = result.json()['data']
        self.assertTrue(data['complete'])
        self.assertEqual(data['checkpoint_version'], 1)
        self.assertEqual(data['cycle'], 1)
        self.assertEqual(await self.count('field_submissions'), 0)
        receipts = await self.http.get(self.endpoint('receipts'), headers=self.headers(self.engineer))
        self.receipt = replace(self.receipt, receipt_id=receipts.json()['data'][0]['id'])
        self.assertEqual((await self.forward_api()).status_code, 200)
        reviewed = await self.http.post(self.receipt_path('review'), headers=self.headers(), json={'decision': 'ACCEPT'})
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.assertEqual(reviewed.json()['data']['status'], 'ACCEPTED')
        self.assertEqual((await self.prepare(0)).status_code, 409)

    async def test_raw_commit_then_checkpoint_failure_is_recoverable(self):
        page = await self.prepared()
        original = discovery._advance
        async def fail_after_advance(*args):
            await original(*args)
            raise HTTPException(503, 'Synthetic checkpoint commit failure')
        with patch.object(discovery, '_advance', fail_after_advance):
            failed = await self.apply(page)
        self.assertEqual(failed.status_code, 503, failed.text)
        self.assertEqual(await self.receipt_count(), 1)
        state = (await self.status()).json()['data']
        self.assertEqual(state['checkpoint_version'], 0)
        self.assertEqual(state['page']['processed'], 0)
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.work_receipts WHERE work_item_id=:w'),
                                             {'w': UUID(self.work)}), 0)
        # A retry uses the saved page even if discovery now returns another row.
        self.pages[None] = ([self.feed_row(self.new_source(), work=str(uuid4()))], None)
        calls = self.feed_calls
        self.assertEqual(await self.prepared(), page)
        self.assertEqual(self.feed_calls, calls)
        recovered = await self.apply(page)
        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertTrue(recovered.json()['data']['complete'])
        self.assertEqual(await self.receipt_count(), 1)

    async def test_concurrent_prepare_and_capture_advance_once(self):
        responses = await asyncio.wait_for(asyncio.gather(self.prepare(), self.prepare()), timeout=30)
        self.assertTrue(all(r.status_code == 201 for r in responses), [r.text for r in responses])
        page_ids = [r.json()['data']['id'] for r in responses]
        self.assertEqual(page_ids[0], page_ids[1])
        applied = await asyncio.wait_for(asyncio.gather(self.apply(page_ids[0]), self.apply(page_ids[0])), timeout=30)
        self.assertTrue(all(r.status_code == 200 for r in applied), [r.text for r in applied])
        self.assertEqual((await self.status()).json()['data']['checkpoint_version'], 1)
        self.assertEqual(await self.receipt_count(), 1)
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.discovery_completions WHERE page_id=:p'),
                                             {'p': UUID(page_ids[0])}), 1)

    async def test_paging_skips_other_work_and_new_cycle_recovers_later_revision(self):
        foreign_work = str(uuid4())
        foreign = self.new_source()
        self.pages = {None: ([self.feed_row(foreign, work=foreign_work)], 'next-page'),
                      'next-page': ([self.feed_row(self.source)], None)}
        page = await self.prepared()
        prepared = (await self.status()).text
        self.assertNotIn(foreign_work, prepared)
        self.assertNotIn(foreign.instance_id, prepared)
        first = await self.apply(page)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(await self.receipt_count(), 0)
        second = await self.prepared(1)
        self.assertEqual((await self.apply(second)).json()['data']['cycle'], 1)
        edited = self.new_source(instance=self.source.instance_id, revision='uuid:' + str(uuid4()))
        self.sources[edited.instance_id] = edited
        self.pages = {None: ([self.feed_row(edited)], None)}
        third = await self.prepared(2)
        final = await self.apply(third)
        self.assertEqual(final.status_code, 200, final.text)
        self.assertEqual(final.json()['data']['cycle'], 2)
        self.assertEqual(await self.receipt_count(), 2)

    async def test_one_candidate_per_request_keeps_provider_io_outside_row_locks(self):
        second = self.new_source()
        self.sources[second.instance_id] = second
        self.pages = {None: ([self.feed_row(self.source), self.feed_row(second)], None)}
        self.check_network_locks = True
        page = await self.prepared()
        first = await self.apply(page)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()['data']['processed'], 1)
        self.assertFalse(first.json()['data']['complete'])
        self.assertEqual(first.json()['data']['checkpoint_version'], 0)
        self.assertEqual(await self.receipt_count(), 1)
        second_result = await self.apply(page)
        self.assertEqual(second_result.status_code, 200, second_result.text)
        self.assertTrue(second_result.json()['data']['complete'])
        self.assertEqual(await self.receipt_count(), 2)

    async def test_partial_media_and_conflict_pause_until_correct_current_revision(self):
        page = await self.prepared()
        complete = self.source
        self.sources[complete.instance_id] = replace(complete, attachments=(replace(complete.attachments[0], content=None), complete.attachments[1]))
        partial = await self.apply(page)
        self.assertEqual(partial.status_code, 200, partial.text)
        self.assertEqual(partial.json()['data']['blocked_receipt']['receipt_status'], 'PENDING_MEDIA')
        self.assertEqual(partial.json()['data']['checkpoint_version'], 0)
        # Fill the missing slot, then change it to create a sticky conflict before advancing.
        self.sources[complete.instance_id] = complete
        self.assertEqual((await self.capture_api()).status_code, 200)
        self.sources[complete.instance_id] = replace(complete, attachments=(Attachment('photo.png', b'conflicting-media', 'image/png'), complete.attachments[1]))
        conflicted = await self.apply(page)
        self.assertEqual(conflicted.status_code, 200, conflicted.text)
        self.assertEqual(conflicted.json()['data']['blocked_receipt']['receipt_status'], 'CONFLICT')
        self.assertFalse(conflicted.json()['data']['complete'])
        revised = self.new_source(instance=complete.instance_id, revision='uuid:' + str(uuid4()))
        self.sources[revised.instance_id] = revised
        fixed = await self.apply(page)
        self.assertEqual(fixed.status_code, 200, fixed.text)
        self.assertTrue(fixed.json()['data']['complete'])

    async def test_untrusted_source_cursor_grant_and_filter_never_advance(self):
        self.pages[None] = ([self.feed_row(self.source)], 'valid-token')
        self.bad_link = 'https://other.test/steal?$skiptoken=secret'
        self.assertEqual((await self.prepare()).status_code, 503)
        self.bad_link = None
        self.form_granted = False
        self.assertEqual((await self.prepare()).status_code, 403)
        self.form_granted = True
        row = self.feed_row(self.source)
        row['__system']['submitterId'] = '999'
        self.pages[None] = ([row], None)
        self.assertEqual((await self.prepare()).status_code, 503)
        self.assertEqual((await self.status()).json()['data']['checkpoint_version'], 0)
        self.assertEqual(await self.receipt_count(), 0)

    async def test_ready_receipt_later_conflict_is_rechecked_and_new_revision_recovers(self):
        second = self.new_source()
        self.sources[second.instance_id] = second
        self.pages = {None: ([self.feed_row(self.source), self.feed_row(second)], None)}
        page = await self.prepared()
        self.assertEqual((await self.apply(page)).json()['data']['processed'], 1)
        self.sources[self.source.instance_id] = replace(self.source, attachments=(
            Attachment('photo.png', b'later-contradiction', 'image/png'), self.source.attachments[1]))
        conflicted = await self.capture_api()
        self.assertEqual(conflicted.status_code, 200, conflicted.text)
        self.assertEqual(conflicted.json()['data']['status'], 'CONFLICT')
        state = (await self.status()).json()['data']
        self.assertEqual(state['page']['processed'], 0)
        self.assertEqual(state['page']['blocked_receipt']['receipt_status'], 'CONFLICT')
        paused = await self.apply(page)
        self.assertEqual(paused.status_code, 200, paused.text)
        self.assertFalse(paused.json()['data']['complete'])
        self.assertEqual(await self.receipt_count(), 1)
        revised = self.new_source(instance=self.source.instance_id, revision='uuid:' + str(uuid4()))
        self.sources[revised.instance_id] = revised
        repaired = await self.apply(page)
        self.assertEqual(repaired.status_code, 200, repaired.text)
        self.assertEqual(repaired.json()['data']['processed'], 1)
        finished = await self.apply(page)
        self.assertEqual(finished.status_code, 200, finished.text)
        self.assertTrue(finished.json()['data']['complete'])
        self.assertEqual(finished.json()['data']['checkpoint_version'], 1)
        self.assertEqual(await self.receipt_count(), 3)

    async def test_deactivation_during_prepare_and_capture_stops_checkpoint(self):
        self.hold_provider = True
        pending = asyncio.create_task(self.prepare())
        try:
            await asyncio.wait_for(self.provider_entered.wait(), timeout=10)
            self.assertEqual((await self.transfer(False)).status_code, 200)
        finally:
            self.hold_provider = False
            self.provider_release.set()
        self.assertEqual((await pending).status_code, 409)
        self.assertEqual((await self.transfer(True)).status_code, 200)
        page = await self.prepared()
        self.provider_entered.clear()
        self.provider_release.clear()
        self.hold_provider = True
        pending = asyncio.create_task(self.apply(page))
        try:
            await asyncio.wait_for(self.provider_entered.wait(), timeout=10)
            self.assertEqual((await self.transfer(False)).status_code, 200)
        finally:
            self.hold_provider = False
            self.provider_release.set()
        self.assertEqual((await pending).status_code, 409)
        self.assertEqual((await self.status()).json()['data']['checkpoint_version'], 0)

    async def test_assignment_strict_contract_and_tenant_immutable_pages(self):
        self.assertEqual((await self.http.post(self.endpoint('discovery-pages'), json={'checkpoint_version': 0})).status_code, 401)
        self.assertEqual((await self.prepare(actor=self.admin)).status_code, 403)
        for extra in ({'cursor': 'caller'}, {'url': 'https://other.test'}, {'actor_id': 123}):
            self.assertEqual((await self.prepare(extra=extra)).status_code, 422)
        self.assertEqual((await self.prepare(True)).status_code, 422)
        page = await self.prepared()
        self.assertEqual((await self.apply(str(uuid4()))).status_code, 404)
        self.assertEqual((await self.apply(page, actor=self.admin)).status_code, 403)
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():
                await self.db.execute(text('DELETE FROM fc_inbox.discovery_pages WHERE id=:i'), {'i': UUID(page)})
        await self.db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {'t': str(ref.TENANT_B)})
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.discovery_pages')), 0)
        await self.db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {'t': str(ref.TENANT_A)})
        self.assertNotIn('next_cursor', (await self.status()).text)

    async def test_completed_page_replay_does_not_fetch_or_advance_again(self):
        page = await self.prepared()
        self.assertEqual((await self.apply(page)).status_code, 200)
        calls = self.provider_calls
        self.provider_failure = True
        replay = await self.apply(page)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertTrue(replay.json()['data']['reused'])
        self.assertEqual(self.provider_calls, calls)
        self.assertEqual(replay.json()['data']['checkpoint_version'], 1)
