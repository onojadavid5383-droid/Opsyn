"""Assigned job-list authorization, retained status and bounded public metadata."""
import unittest
from uuid import uuid4

from sqlalchemy import text

from scripts import seed_fttx_reference as ref
from test_field_collection_discovery_db import DiscoveryFixture


class DiscoveryUiJourney(DiscoveryFixture, unittest.IsolatedAsyncioTestCase):
    def url(self, job=None, action=None):
        return self.endpoint('discovery-jobs') + (f'/{job}' if job else '') + (f'/{action}' if action else '')

    async def make(self, key=None):
        response = await self.http.post(self.url(), headers=self.headers(self.engineer), json={'idempotency_key':key or str(uuid4())})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()['data']

    async def listing(self, suffix='', actor=None):
        return await self.http.get(self.url()+suffix, headers=self.headers(actor or self.engineer))

    async def test_public_list_and_cursor_do_not_expose_stored_leases(self):
        self.assertEqual((await self.listing()).json()['data'], [])
        key = str(uuid4())
        first = await self.make(key)
        self.assertEqual((await self.make(key))['id'], first['id'])
        claim = await self.http.post(self.url(first['id'],'claim'),headers=self.headers(self.engineer),json={})
        self.assertEqual(claim.status_code,200,claim.text)
        token = claim.json()['data']['lease']['token']
        listed = await self.listing()
        self.assertEqual(listed.headers['cache-control'],'no-store')
        self.assertEqual(listed.json()['data'][0]['state'],'RUNNING')
        for private in (token,'lease_token','lease_until','page_id','requested_by','idempotency_key'):
            self.assertNotIn(private,listed.text)
        await self.http.post(self.url(first['id'],'cancel'),headers=self.headers(self.engineer),json={})
        second = await self.make()
        ids = sorted([first['id'],second['id']])
        page = (await self.listing('?limit=1')).json()
        self.assertEqual([row['id'] for row in page['data']],ids[:1])
        self.assertTrue(page['has_more'])
        final = (await self.listing('?limit=1&after='+ids[0])).json()
        self.assertEqual([row['id'] for row in final['data']],ids[1:])
        self.assertFalse(final['has_more'])
        self.assertEqual((await self.listing('?limit=101')).status_code,422)
        self.assertEqual((await self.listing('?after=invalid')).status_code,422)

    async def test_separate_reviewer_unassigned_admin_other_tenant_and_revocation_are_denied(self):
        await self.make()
        self.assertEqual((await self.listing(actor=self.admin)).status_code,403)
        outsider = uuid4()
        await self.db.execute(text('''INSERT INTO users(id,tenant_id,username,email,password_hash,role_id,is_active,is_deleted,created_at,updated_at)
            SELECT :i,tenant_id,:n,:email,password_hash,role_id,true,false,clock_timestamp(),clock_timestamp() FROM users WHERE id=:a'''),
            {'i':outsider,'n':'discovery-outsider-'+outsider.hex,'email':outsider.hex+'@example.test','a':self.admin.id})
        await self.commit_request()
        self.assertEqual((await self.listing(actor=outsider)).status_code,404)
        wrong = await self.http.get(self.url(),headers=self.headers(tenant=ref.TENANT_B))
        self.assertEqual(wrong.status_code,401)
        await self.db.execute(text("UPDATE role_feature_overrides SET is_granted=false WHERE tenant_id=:t AND role_id=:r AND feature_key='asbuilt.capture'"),
            {'t':ref.TENANT_A,'r':self.engineer.role_id})
        await self.commit_request()
        self.assertEqual((await self.listing()).status_code,403)

    async def test_paused_transfer_retains_job_list_status_and_cancellation(self):
        job = await self.make()
        self.assertEqual((await self.transfer(False)).status_code,200)
        listed = await self.listing()
        self.assertEqual(listed.status_code,200,listed.text)
        self.assertEqual(listed.json()['data'][0]['id'],job['id'])
        status = await self.http.get(self.url(job['id']),headers=self.headers(self.engineer))
        self.assertEqual(status.status_code,200,status.text)
        cancel = await self.http.post(self.url(job['id'],'cancel'),headers=self.headers(self.engineer),json={})
        self.assertEqual(cancel.status_code,200,cancel.text)
        self.assertEqual(cancel.json()['data']['state'],'CANCELLED')
        self.assertEqual(await self.count('field_submissions'),0)
