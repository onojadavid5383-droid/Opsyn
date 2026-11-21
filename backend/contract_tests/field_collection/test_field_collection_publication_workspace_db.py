"""Approved export metadata and own-intent visibility with actual JWT/RLS/ODK."""
from dataclasses import replace
from types import SimpleNamespace
import unittest
from uuid import uuid4

from sqlalchemy import text

from app.modules.field_collection.publication_runtime import PublicationRuntime
from app.modules.field_collection.startup import _Publication
from scripts import seed_fttx_reference as ref
from test_field_collection_api_db import PREFIX, PRIVATE_TOKEN
from test_field_collection_publication_db import PublicationFixture


class PublicationWorkspaceJourney(PublicationFixture, unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        await self.publications.close()
        await super().asyncTearDown()

    async def read(self, path, actor=None):
        response = await self.http.get(PREFIX+path,headers=self.headers(actor))
        for private in (PRIVATE_TOKEN,'policy_reference','artifact_xml','artifact_manifest','validator_sha256','bearer_token'):
            self.assertNotIn(private,response.text)
        if response.status_code==200:
            self.assertEqual(response.headers['cache-control'],'no-store')
        return response

    async def grant_forms(self, active=True):
        await self.db.execute(text('''INSERT INTO role_feature_overrides(tenant_id,role_id,feature_key,is_granted)
            VALUES (:t,:r,'forms.admin',:active) ON CONFLICT(tenant_id,role_id,feature_key) DO UPDATE SET is_granted=:active'''),
            {'t':ref.TENANT_A,'r':self.engineer.role_id,'active':active})
        await self.commit_request()

    async def test_tenant_policy_projection_proxy_cursor_and_unavailable_mapping(self):
        await self.publications.close()
        policies = (replace(self.policy,policy_id='a-approved'),self.policy,
            replace(self.policy,policy_id='z-approved'),replace(self.policy,tenant_id=ref.TENANT_B,policy_id='other-tenant'))
        self.publications = PublicationRuntime(policies,self.validator)
        proxy = _Publication(SimpleNamespace(_get=lambda:(None,None,self.publications)))
        await self.http.aclose()
        self.serve_api(proxy)
        first = await self.read('/publication-policies?limit=1')
        self.assertEqual(first.status_code,200,first.text)
        self.assertEqual([row['policy_id'] for row in first.json()['data']],['a-approved'])
        self.assertTrue(first.json()['has_more'])
        row = first.json()['data'][0]
        self.assertEqual(row['allowed_field_keys'],sorted(self.policy.allowed_field_keys))
        self.assertEqual(row['form_name'],'Publication pilot')
        self.assertTrue(row['source_published'] and row['transfer_active'] and row['approved_connection'])
        rest = await self.read('/publication-policies?after=a-approved&limit=100')
        self.assertEqual([row['policy_id'] for row in rest.json()['data']],['publication-pilot','z-approved'])
        self.assertFalse(rest.json()['has_more'])
        self.assertEqual((await self.read('/publication-policies?limit=101')).status_code,422)
        self.assertEqual((await self.read('/publication-policies?after=INVALID')).status_code,422)
        self.assertEqual((await self.transfer(False)).status_code,200)
        self.assertFalse((await self.read('/publication-policies')).json()['data'][0]['transfer_active'])
        # Trusted runtime mapping drift is a metadata warning, never a claim of validation.
        self.runtime = type(self.runtime)((replace(self.profile,config=replace(self.profile.config,project_id=99)),))
        await self.http.aclose()
        self.serve_api(proxy)
        self.assertFalse((await self.read('/publication-policies')).json()['data'][0]['approved_connection'])
        self.assertEqual(self.provider_calls,0)

    async def test_real_prepared_intent_is_private_to_preparer_and_survives_policy_removal(self):
        await self.grant_forms()
        identifier = await self.prepared(actor=self.engineer)
        self.assertEqual(self.provider_calls,0)
        own = await self.read('/publications',actor=self.engineer)
        self.assertEqual([row['id'] for row in own.json()['data']],[identifier])
        self.assertEqual(own.json()['data'][0]['status'],'PREPARED')
        outsider = uuid4()
        await self.db.execute(text('''INSERT INTO users(id,tenant_id,username,email,password_hash,role_id,is_active,is_deleted,created_at,updated_at)
            SELECT :i,tenant_id,:n,:email,password_hash,role_id,true,false,clock_timestamp(),clock_timestamp() FROM users WHERE id=:u'''),
            {'i':outsider,'n':'publication-reader-'+outsider.hex,'email':outsider.hex+'@example.test','u':self.engineer.id})
        await self.commit_request()
        self.assertEqual((await self.read('/publications',actor=outsider)).json()['data'],[])
        self.assertIn(identifier,[row['id'] for row in (await self.read('/publications')).json()['data']])
        published = await self.publish(identifier,actor=self.engineer)
        self.assertEqual(published.status_code,200,published.text)
        self.assertEqual((await self.read('/publications',actor=self.engineer)).json()['data'][0]['status'],'CONFIRMED')
        self.assertEqual(self.remote_creates,1)
        await self.publications.close()
        self.publications = PublicationRuntime((),self.validator)
        await self.http.aclose()
        self.serve_api(self.publications)
        self.assertEqual((await self.read('/publication-policies',actor=self.engineer)).json()['data'],[])
        retained = await self.read('/publications',actor=self.engineer)
        self.assertEqual(retained.json()['data'][0]['id'],identifier)
        self.assertEqual(retained.json()['data'][0]['status'],'CONFIRMED')
        self.assertEqual(self.remote_creates,1)

    async def test_unauthorized_tenant_and_revoked_reads_are_denied_without_provider_io(self):
        await self.grant_forms(False)
        for path in ('/publication-policies','/publications'):
            self.assertEqual((await self.read(path,actor=self.engineer)).status_code,403)
            wrong = await self.http.get(PREFIX+path,headers=self.headers(tenant=ref.TENANT_B))
            self.assertEqual(wrong.status_code,401)
        await self.grant_forms()
        self.assertEqual((await self.read('/publication-policies',actor=self.engineer)).status_code,200)
        await self.db.execute(text("UPDATE role_feature_overrides SET is_granted=false WHERE tenant_id=:t AND role_id=:r AND feature_key='forms.admin'"),
            {'t':ref.TENANT_A,'r':self.engineer.role_id})
        await self.commit_request()
        self.assertEqual((await self.read('/publications',actor=self.engineer)).status_code,403)
        self.assertEqual((await self.read('/publication-policies',actor=self.engineer)).status_code,403)
        self.assertEqual(self.provider_calls,0)
