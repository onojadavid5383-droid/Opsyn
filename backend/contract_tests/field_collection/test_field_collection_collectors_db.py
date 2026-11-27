"""Source choices are read-only and recheck actual staff/owner after source I/O."""
import asyncio
import unittest
from dataclasses import replace
from uuid import uuid4

import httpx
from sqlalchemy import text

from app.modules.field_collection.connections import CollectionRuntime
from scripts import seed_fttx_reference as ref
from test_field_collection_api_db import PREFIX
from test_field_collection_delivery_db import DeliveryFixture


class CollectorChoicesJourney(DeliveryFixture, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.rows=[{'id':i,'displayName':'Field crew '+str(i),'projectId':self.scope.project_id,
            'token':'private-synthetic-directory-token','properties':{'not_public':'private'}} for i in (300,123,200)]
        self.rows[0]['token']=None
        self.directory_status=200
        fallback=self.provider_handler
        async def directory(request):
            if request.url.path==f'/v1/projects/{self.scope.project_id}/app-users':
                return httpx.Response(self.directory_status,json=self.rows)
            return await fallback(request)
        self.provider_handler=directory
        await self.grant(True)
        await self.owner(self.engineer.id)

    async def asyncTearDown(self):
        try:
            await self.db.execute(text('UPDATE users SET is_active=true WHERE id=:u'),{'u':self.engineer.id})
            await self.db.execute(text('UPDATE fc_inbox.connections SET active=true WHERE id=:c'),{'c':self.connection_id})
            await self.owner(self.admin.id)
        finally:
            await super().asyncTearDown()

    async def owner(self, identity):
        await self.db.execute(text('UPDATE projects SET owner_id=:u WHERE id=:p'),{'u':identity,'p':ref.PROJECT_A})
        await self.commit_request()

    async def grant(self, enabled):
        await self.db.execute(text('''INSERT INTO role_feature_overrides(tenant_id,role_id,feature_key,is_granted)
            VALUES(:t,:r,'deployment.update',:enabled) ON CONFLICT(tenant_id,role_id,feature_key)
            DO UPDATE SET is_granted=:enabled'''),{'t':ref.TENANT_A,'r':self.engineer.role_id,'enabled':enabled})
        await self.commit_request()

    async def choices(self, *, actor=None, tenant=None, **params):
        return await self.http.get(PREFIX+'/issuance-options/collectors',headers=self.headers(actor or self.engineer,tenant),
            params={'design_id':str(self.design_id),'connection_id':self.scope.connection_id,**params})

    async def counts(self):
        return {table:await self.db.scalar(text('SELECT count(*) FROM fc_inbox.'+table))
            for table in ('work_items','work_issuances','receipts','deliveries','connection_events','dispatches')}

    async def test_minimal_pages_make_no_writes_and_choices_issue_replay_with_existing_form_checks(self):
        before=await self.counts()
        first=await self.choices(limit=2)
        self.assertEqual(first.status_code,200,first.text)
        self.assertEqual([row['id'] for row in first.json()['data']],[123,200])
        self.assertEqual(first.json()['next_cursor'],200)
        last=await self.choices(after=200,limit=2)
        self.assertEqual(last.status_code,200,last.text)
        self.assertEqual(last.json()['data'],[{'id':300,'display_name':'Field crew 300','active':False}])
        self.assertFalse(last.json()['has_more'])
        for private in ('token','properties','not_public','private-synthetic-directory-token'):
            self.assertNotIn(private,first.text+last.text)
        self.assertEqual(await self.counts(),before)
        body={'idempotency_key':str(uuid4()),'connection_id':self.scope.connection_id,'design_id':str(self.design_id),
            'target_id':str(self.target),'schema_version_id':self.form.version_id,'assigned_user_id':str(self.engineer.id),
            'reviewer_user_id':str(self.admin.id),'central_actor_id':first.json()['data'][0]['id'],
            'max_accuracy_m':10.0,'reference_field':'work_item_ref'}
        issued=await self.http.post(PREFIX+'/work-items',headers=self.headers(self.engineer),json=body)
        self.assertEqual(issued.status_code,201,issued.text)
        replay=await self.http.post(PREFIX+'/work-items',headers=self.headers(self.engineer),json=body)
        self.assertEqual(replay.status_code,201,replay.text)
        self.assertEqual(issued.json()['data']['id'],replay.json()['data']['id'])
        self.assertTrue(replay.json()['data']['reused'])
        # Selecting an active App User grants nothing: the exact per-form grant is enforced where the
        # product checks it, at delivery (collector_form_access), not at issuance.
        work=issued.json()['data']['id']
        self.form_granted=False
        denied=await self.deliver(work=work,key=str(uuid4()))
        self.assertEqual(denied.status_code,403,denied.text)
        self.form_granted=True
        delivered=await self.deliver(work=work,key=str(uuid4()))
        self.assertEqual(delivered.status_code,201,delivered.text)

    async def test_capability_owner_tenant_and_request_bounds_apply_before_source_io(self):
        await self.owner(self.admin.id)
        calls=self.provider_calls
        self.assertEqual((await self.choices()).status_code,403)
        await self.owner(self.engineer.id)
        await self.grant(False)
        self.assertEqual((await self.choices()).status_code,403)
        self.assertEqual((await self.choices(tenant=ref.TENANT_B)).status_code,401)
        await self.grant(True)
        for params in ({'limit':51},{'after':0},{'after':2**53}):
            self.assertEqual((await self.choices(**params)).status_code,422)
        self.assertEqual(self.provider_calls,calls)

    async def test_pause_profile_drift_and_provider_refusal_are_explicit_and_sanitized(self):
        await self.db.execute(text('UPDATE fc_inbox.connections SET active=false WHERE id=:c'),{'c':self.connection_id})
        await self.commit_request()
        calls=self.provider_calls
        self.assertEqual((await self.choices()).status_code,409)
        self.assertEqual(self.provider_calls,calls)
        await self.db.execute(text('UPDATE fc_inbox.connections SET active=true WHERE id=:c'),{'c':self.connection_id})
        await self.commit_request()
        # Registered connection metadata is immutable to the app role (IF-4B.25A run 1 proved the
        # UPDATE is denied), so drift comes from the trusted side: a restarted runtime whose approved
        # profile now names another Central project. It must refuse before any source I/O.
        approved=self.runtime
        await self.http.aclose()
        self.runtime=CollectionRuntime((replace(self.profile,config=replace(self.profile.config,
            project_id=self.scope.project_id+1)),))
        self.serve_api()
        try:
            self.assertEqual((await self.choices()).status_code,409)
            self.assertEqual(self.provider_calls,calls)
        finally:
            await self.http.aclose()
            self.runtime=approved
            self.serve_api()
        for status,rows in ((403,{'secret':'private-synthetic-directory-token'}),(200,[{**self.rows[0],'projectId':999}])):
            self.directory_status,self.rows=status,rows
            response=await self.choices()
            self.assertEqual(response.status_code,502,response.text)
            self.assertNotIn('private-synthetic-directory-token',response.text)

    async def test_owner_permission_staff_and_connection_are_rechecked_after_source_io(self):
        for change,expected in (('owner',403),('grant',403),('staff',403),('connection',409)):
            with self.subTest(change=change):
                await self.grant(True)
                await self.owner(self.engineer.id)
                self.provider_entered.clear()
                self.provider_release.clear()
                self.hold_provider=True
                pending=asyncio.create_task(self.choices())
                try:
                    await asyncio.wait_for(self.provider_entered.wait(),15)
                    if change=='owner':
                        await self.owner(self.admin.id)
                    elif change=='grant':
                        await self.grant(False)
                    else:
                        statement=('UPDATE users SET is_active=false WHERE id=:id' if change=='staff'
                            else 'UPDATE fc_inbox.connections SET active=false WHERE id=:id')
                        await self.db.execute(text(statement),{'id':self.engineer.id if change=='staff' else self.connection_id})
                        await self.commit_request()
                finally:
                    self.provider_release.set()
                    self.hold_provider=False
                try:
                    response=await pending
                finally:
                    await self.db.execute(text('UPDATE users SET is_active=true WHERE id=:u'),{'u':self.engineer.id})
                    await self.db.execute(text('UPDATE fc_inbox.connections SET active=true WHERE id=:c'),{'c':self.connection_id})
                    await self.commit_request()
                self.assertEqual(response.status_code,expected,response.text)
                self.assertNotIn('Field crew',response.text)

    async def test_owner_loss_during_source_wait_refuses_already_fetched_choices(self):
        self.hold_provider=True
        pending=asyncio.create_task(self.choices())
        try:
            await asyncio.wait_for(self.provider_entered.wait(),15)
            await self.owner(self.admin.id)
        finally:
            self.provider_release.set()
            self.hold_provider=False
        response=await pending
        self.assertEqual(response.status_code,403,response.text)
        self.assertNotIn('Field crew',response.text)
