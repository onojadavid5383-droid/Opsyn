"""Retained coordinator metadata never grants evidence/capture/review assignment."""
import unittest
from uuid import UUID, uuid4

from sqlalchemy import text

from scripts import seed_fttx_reference as ref
from test_field_collection_api_db import PREFIX
from test_field_collection_delivery_db import DeliveryFixture


class IssuanceWorkspaceJourney(DeliveryFixture, unittest.IsolatedAsyncioTestCase):
    async def create(self,actor=None):
        body={'idempotency_key':str(uuid4()),'connection_id':self.scope.connection_id,
              'design_id':str(self.design_id),'target_id':str(self.target),'schema_version_id':self.form.version_id,
              'assigned_user_id':str(self.engineer.id),'reviewer_user_id':str(self.admin.id),
              'central_actor_id':123,'max_accuracy_m':10.0,'reference_field':'work_item_ref'}
        response=await self.http.post(PREFIX+'/work-items',headers=self.headers(actor),json=body)
        self.assertEqual(response.status_code,201,response.text)
        return response.json()['data']['id']

    async def read(self,work,actor=None):
        return await self.http.get(PREFIX+'/issued-assignments/'+work,headers=self.headers(actor))

    async def test_unassigned_issuer_reads_safe_metadata_but_not_field_evidence(self):
        coordinator=uuid4()
        await self.db.execute(text('''INSERT INTO users(id,tenant_id,username,email,password_hash,role_id,is_active,is_deleted,created_at,updated_at)
            SELECT :u,tenant_id,:name,:email,password_hash,role_id,true,false,clock_timestamp(),clock_timestamp()
            FROM users WHERE id=:admin'''), {'u':coordinator,'name':'if-coordinator-'+coordinator.hex,
            'email':coordinator.hex+'@example.com','admin':self.admin.id})
        await self.commit_request()
        work=await self.create(coordinator)
        calls=self.provider_calls
        response=await self.read(work,coordinator)
        self.assertEqual(response.status_code,200,response.text)
        data=response.json()['data']
        self.assertEqual(data['id'],work)
        self.assertEqual(data['target_code'],self.asset['asset_code'])
        self.assertFalse(data['can_open_work'])
        self.assertFalse(data['target_changed'])
        self.assertEqual(data['package_status'],'IN_PROGRESS')
        for private in ('central_actor_id','idempotency_key','request_sha256','reported_values','original_xml','password_hash','email'):
            self.assertNotIn(private,response.text)
        denied=await self.http.get(PREFIX+'/work-items/'+work,headers=self.headers(coordinator))
        self.assertEqual(denied.status_code,404,denied.text)
        cursor=None
        found=False
        while True:
            page=await self.http.get(PREFIX+'/issued-assignments',headers=self.headers(coordinator),
                params={'limit':1,**({'after':cursor} if cursor else {})})
            self.assertEqual(page.status_code,200,page.text)
            result=page.json()
            self.assertLessEqual(len(result['data']),1)
            found |= any(row['id']==work for row in result['data'])
            if not result['has_more']:
                break
            self.assertNotEqual(cursor,result['next_cursor'])
            cursor=result['next_cursor']
        self.assertTrue(found)
        await self.db.execute(text('UPDATE net_assets SET updated_at=clock_timestamp() WHERE id=:a'),{'a':self.target})
        await self.db.execute(text("UPDATE deployments SET status='ACCEPTED',accepted_at=clock_timestamp() WHERE design_id=:d"),{'d':self.design_id})
        await self.commit_request()
        retained=await self.read(work,coordinator)
        self.assertEqual(retained.status_code,200,retained.text)
        self.assertTrue(retained.json()['data']['target_changed'])
        self.assertEqual(retained.json()['data']['package_status'],'ACCEPTED')
        self.assertEqual(self.provider_calls,calls)
        self.assertEqual(await self.count('field_submissions'),0)

    async def test_current_owner_capability_and_tenant_boundaries_apply_to_history(self):
        work=await self.create()
        await self.db.execute(text('''INSERT INTO role_feature_overrides(tenant_id,role_id,feature_key,is_granted)
            VALUES(:t,:r,'deployment.update',true) ON CONFLICT(tenant_id,role_id,feature_key) DO UPDATE SET is_granted=true'''),
            {'t':ref.TENANT_A,'r':self.engineer.role_id})
        await self.db.execute(text('UPDATE projects SET owner_id=:u WHERE id=:p'),{'u':self.engineer.id,'p':ref.PROJECT_A})
        await self.commit_request()
        allowed=await self.read(work,self.engineer)
        self.assertEqual(allowed.status_code,200,allowed.text)
        self.assertTrue(allowed.json()['data']['can_open_work'])
        await self.db.execute(text('UPDATE projects SET owner_id=:u WHERE id=:p'),{'u':self.admin.id,'p':ref.PROJECT_A})
        await self.commit_request()
        self.assertEqual((await self.read(work,self.engineer)).status_code,403)
        listed=await self.http.get(PREFIX+'/issued-assignments',headers=self.headers(self.engineer))
        self.assertEqual(listed.status_code,200,listed.text)
        self.assertNotIn(work,[row['id'] for row in listed.json()['data']])
        wrong=await self.http.get(PREFIX+'/issued-assignments/'+work,headers=self.headers(tenant=ref.TENANT_B))
        self.assertEqual(wrong.status_code,401,wrong.text)
        self.assertEqual((await self.http.get(PREFIX+'/issued-assignments?limit=51',headers=self.headers())).status_code,422)
        self.assertEqual((await self.http.get(PREFIX+'/issued-assignments?after=invalid',headers=self.headers())).status_code,422)
        self.assertEqual((await self.read(str(UUID(int=0)))).status_code,404)
