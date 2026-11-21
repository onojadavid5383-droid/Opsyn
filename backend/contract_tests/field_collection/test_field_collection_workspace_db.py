"""Assignment-scoped workspace labels, retained evidence, media and separate review."""
import hashlib
import unittest
from uuid import uuid4

from sqlalchemy import text
from app.modules.field_collection.readiness import verify_installation

from test_field_collection_api_db import CollectionApiFixture, PREFIX, PRIVATE_TOKEN
from scripts import seed_fttx_reference as ref


class WorkspaceJourney(CollectionApiFixture, unittest.IsolatedAsyncioTestCase):
    def path(self, suffix=''):
        return f'{PREFIX}/work-items/{self.work}' + suffix

    async def request(self, suffix='', actor=None):
        response = await self.http.get(self.path(suffix), headers=self.headers(actor))
        self.assertNotIn(PRIVATE_TOKEN, response.text)
        if response.status_code == 200:
            self.assertEqual(response.headers.get('cache-control'), 'no-store')
        return response

    async def forward_http(self):
        await self.commit_request()
        response = await self.http.post(self.receipt_path('forward'), headers=self.headers(self.engineer), json={})
        self.assertEqual(response.status_code, 200, response.text)

    async def test_labels_and_actions_require_current_capability_and_exact_assignment(self):
        await self.commit_request()
        collector = await self.request(actor=self.engineer)
        self.assertEqual(collector.status_code, 200, collector.text)
        data = collector.json()['data']
        self.assertEqual(data['target_code'], self.asset['asset_code'])
        self.assertTrue(data['design_name'].startswith('IF bridge '))
        self.assertEqual(data['available_actions'], ['forward'])
        reviewer = await self.request()
        self.assertEqual(reviewer.json()['data']['available_actions'], ['review'])
        outsider = uuid4()
        await self.db.execute(text('''INSERT INTO users
            (id,tenant_id,username,email,password_hash,role_id,is_active,is_deleted,created_at,updated_at)
            SELECT :i,tenant_id,:n,:email,password_hash,role_id,true,false,clock_timestamp(),clock_timestamp()
            FROM users WHERE id=:a'''), {'i': outsider, 'n': 'workspace-outsider-' + outsider.hex,
            'email': outsider.hex + '@example.test', 'a': self.admin.id})
        await self.commit_request()
        denied = await self.request(actor=outsider)
        self.assertEqual(denied.status_code, 404)
        self.assertNotIn(self.asset['asset_code'], denied.text)
        listed = await self.http.get(PREFIX + '/work-items', headers=self.headers(outsider))
        self.assertEqual(listed.json()['data'], [])
        wrong_tenant = await self.http.get(self.path(), headers=self.headers(tenant=ref.TENANT_B))
        self.assertEqual(wrong_tenant.status_code, 401)
        await self.db.execute(text('''UPDATE role_feature_overrides SET is_granted=false
            WHERE tenant_id=:t AND role_id=:r AND feature_key='asbuilt.capture' '''),
            {'t': ref.TENANT_A, 'r': self.engineer.role_id})
        await self.commit_request()
        self.assertEqual((await self.request(actor=self.engineer)).status_code, 403)

    async def test_preview_download_and_review_use_retained_assigned_evidence(self):
        await self.forward_http()
        suffix = f'/receipts/{self.receipt.receipt_id}'
        preview = await self.request(suffix)
        self.assertEqual(preview.status_code, 200, preview.text)
        data = preview.json()['data']
        self.assertEqual(data['review_status'], 'SUBMITTED')
        self.assertEqual(data['reported_position']['type'], 'Point')
        self.assertNotEqual(data['reported_position']['coordinates'], data['current_position']['coordinates'])
        self.assertEqual(len(data['media']), len(data['expected_media']))
        media = data['media'][0]
        download = await self.http.get(self.path(suffix + f'/media/{media["observation_id"]}/{media["name"]}'), headers=self.headers())
        self.assertEqual(download.status_code, 200)
        self.assertEqual(hashlib.sha256(download.content).hexdigest(), media['content_sha256'])
        self.assertEqual(download.headers['cache-control'], 'no-store')
        self.assertEqual(download.headers['x-content-type-options'], 'nosniff')
        self.assertTrue(download.headers['content-disposition'].startswith('attachment;'))
        denied = await self.http.post(self.receipt_path('review'), headers=self.headers(self.engineer), json={'decision':'ACCEPT'})
        self.assertEqual(denied.status_code, 403, denied.text)
        accepted = await self.http.post(self.receipt_path('review'), headers=self.headers(),
            json={'decision':'ACCEPT','note':'Reviewed retained field position and attachments'})
        self.assertEqual(accepted.status_code, 200, accepted.text)
        after = (await self.request(suffix)).json()['data']
        self.assertEqual(after['review_status'], 'ACCEPTED')
        for actual, expected in zip(after['current_position']['coordinates'], after['reported_position']['coordinates'], strict=True):
            self.assertAlmostEqual(actual, expected, places=9)

    async def test_known_receipt_and_media_ids_from_other_work_do_not_authorize_read(self):
        await self.commit_request()
        other = (await self.db.execute(text('''SELECT r.id,o.id AS observation_id,m.name
            FROM fc_inbox.receipts r JOIN fc_inbox.observations o ON o.tenant_id=r.tenant_id AND o.receipt_id=r.id
            JOIN fc_inbox.media m ON m.tenant_id=o.tenant_id AND m.observation_id=o.id
            WHERE r.tenant_id=:t AND r.id<>:r LIMIT 1'''),
            {'t': ref.TENANT_A, 'r': self.receipt.receipt_id})).mappings().first()
        self.assertIsNotNone(other, 'The verified clone must retain earlier unrelated evidence.')
        suffix = f'/receipts/{other["id"]}'
        self.assertEqual((await self.request(suffix)).status_code, 404)
        response = await self.http.get(self.path(suffix + f'/media/{other["observation_id"]}/{other["name"]}'), headers=self.headers())
        self.assertEqual(response.status_code, 404)

    async def test_transfer_off_preserves_reviewer_preview_and_separate_acceptance(self):
        await self.forward_http()
        self.assertEqual((await self.transfer(False)).status_code, 200)
        self.assertEqual((await self.request(actor=self.engineer)).json()['data']['available_actions'], [])
        self.assertEqual((await self.request()).json()['data']['available_actions'], ['review'])
        calls = self.provider_calls
        self.assertEqual((await self.request(f'/receipts/{self.receipt.receipt_id}')).status_code, 200)
        accepted = await self.http.post(self.receipt_path('review'), headers=self.headers(), json={'decision':'ACCEPT'})
        self.assertEqual(accepted.status_code, 200, accepted.text)
        self.assertEqual(self.provider_calls, calls)

    async def test_current_0130_schema_keeps_managed_readiness_and_raw_isolation(self):
        self.assertIsNotNone(self.raw_pool)
        async with self.raw_pool.acquire() as raw, raw.transaction():
            result = await verify_installation(self.db, raw)
        self.assertEqual(result, {'revision': '0130', 'tables_verified': 21, 'separate_roles': True})
