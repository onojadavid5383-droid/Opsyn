"""Coordinator choices -> existing HTTP issuance; real roles and PostGIS."""
import copy
from dataclasses import replace
import json
import unittest
from uuid import UUID, uuid4

from sqlalchemy import text

from app.modules.field_collection.artifact import build_artifact
from app.modules.field_collection.compiler import CompileError, ExportContext
from app.modules.field_collection.connections import CollectionRuntime
from scripts import seed_fttx_reference as ref
from test_field_collection_api_db import PREFIX
from test_field_collection_delivery_db import DeliveryFixture


class AssignmentOptionsJourney(DeliveryFixture, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.grant_update(False)
        await self.owner(self.admin.id)

    async def asyncTearDown(self):
        try:
            await self.db.execute(text('UPDATE users SET is_active=true WHERE id=:u'),{'u':self.engineer.id})
            await self.commit_request()
        finally:
            await super().asyncTearDown()

    async def grant_update(self, enabled):
        await self.db.execute(text('''INSERT INTO role_feature_overrides(tenant_id,role_id,feature_key,is_granted)
            VALUES (:t,:r,'deployment.update',:enabled) ON CONFLICT(tenant_id,role_id,feature_key)
            DO UPDATE SET is_granted=:enabled'''), {'t':ref.TENANT_A,'r':self.engineer.role_id,'enabled':enabled})
        await self.commit_request()

    async def owner(self, user):
        await self.db.execute(text('UPDATE projects SET owner_id=:u WHERE id=:p AND tenant_id=:t'),
                              {'u':user,'p':ref.PROJECT_A,'t':ref.TENANT_A})
        await self.commit_request()

    async def choices(self, kind, *, actor=None, **params):
        if kind!='designs':
            params.setdefault('design_id',str(self.design_id))
        if kind=='publications':
            params.setdefault('connection_id',self.scope.connection_id)
        return await self.http.get(PREFIX+'/issuance-options/'+kind,headers=self.headers(actor),params=params)

    async def data(self, kind, **params):
        response=await self.choices(kind,**params)
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    async def test_returned_choices_issue_and_replay_the_same_pinned_assignment(self):
        designs=await self.data('designs',limit=50)
        self.assertIn(str(self.design_id),[row['id'] for row in designs['data']])
        targets=await self.data('targets',limit=50)
        target=next(row for row in targets['data'] if row['id']==str(self.target))
        connections=await self.data('connections',limit=50)
        self.assertEqual([row['id'] for row in connections['data']],[self.scope.connection_id])
        people=await self.data('staff',limit=50)
        collector=next(row for row in people['data'] if row['id']==str(self.engineer.id))
        reviewer=next(row for row in people['data'] if row['id']==str(self.admin.id))
        self.assertTrue(collector['can_capture'])
        self.assertFalse(collector['can_review'])
        self.assertTrue(reviewer['can_review'])
        forms=await self.data('publications',limit=50)
        form=next(row for row in forms['data'] if row['id']==self.form.version_id)
        self.assertEqual({field['key'] for field in form['fields']},{'box_id','position','work_item_ref'})
        self.assertEqual(self.provider_calls,0)
        body={'idempotency_key':str(uuid4()),'connection_id':connections['data'][0]['id'],
              'design_id':str(self.design_id),'target_id':target['id'],'schema_version_id':form['id'],
              'assigned_user_id':collector['id'],'reviewer_user_id':reviewer['id'],'central_actor_id':123,
              'max_accuracy_m':10.0,'reference_field':'work_item_ref'}
        first=await self.http.post(PREFIX+'/work-items',headers=self.headers(),json=body)
        self.assertEqual(first.status_code,201,first.text)
        replay=await self.http.post(PREFIX+'/work-items',headers=self.headers(),json=body)
        self.assertEqual(replay.status_code,201,replay.text)
        self.assertEqual(first.json()['data']['id'],replay.json()['data']['id'])
        self.assertTrue(replay.json()['data']['reused'])
        work=UUID(first.json()['data']['id'])
        self.assertEqual(await self.db.scalar(text('SELECT deployment_id FROM fc_inbox.work_items WHERE id=:w'),{'w':work}),
                         UUID(target['deployment_id']))

    async def test_current_capability_and_project_owner_are_both_required(self):
        self.assertEqual((await self.choices('designs',actor=self.engineer)).status_code,403)
        await self.grant_update(True)
        self.assertEqual((await self.choices('targets',actor=self.engineer)).status_code,403)
        await self.owner(self.engineer.id)
        own=await self.data('designs',actor=self.engineer,limit=50)
        self.assertIn(str(self.design_id),[row['id'] for row in own['data']])
        self.assertEqual((await self.choices('targets',actor=self.engineer)).status_code,200)
        await self.owner(self.admin.id)
        self.assertEqual((await self.choices('targets',actor=self.engineer)).status_code,403)
        own=await self.data('designs',actor=self.engineer,limit=50)
        self.assertNotIn(str(self.design_id),[row['id'] for row in own['data']])
        await self.owner(self.engineer.id)
        await self.grant_update(False)
        self.assertEqual((await self.choices('targets',actor=self.engineer)).status_code,403)
        response=await self.http.get(PREFIX+'/issuance-options/designs',headers=self.headers(tenant=ref.TENANT_B))
        self.assertEqual(response.status_code,401,response.text)
        self.assertEqual(self.provider_calls,0)

    async def test_bounded_targets_inactive_staff_and_closed_package_choices(self):
        seen=[]
        cursor=None
        while True:
            page=await self.data('targets',limit=1,**({'after':cursor} if cursor else {}))
            self.assertLessEqual(len(page['data']),1)
            seen.extend(row['id'] for row in page['data'])
            if not page['has_more']:
                break
            self.assertIsNotNone(page['next_cursor'])
            self.assertNotEqual(cursor,page['next_cursor'])
            cursor=page['next_cursor']
        self.assertEqual(len(seen),3)
        self.assertEqual(len(seen),len(set(seen)))
        self.assertIn(str(self.target),seen)
        self.assertEqual((await self.choices('targets',limit=51)).status_code,422)
        self.assertEqual((await self.choices('targets',after='not-a-uuid')).status_code,422)
        await self.db.execute(text('UPDATE users SET is_active=false WHERE id=:u'),{'u':self.engineer.id})
        await self.db.execute(text("UPDATE deployments SET status='ACCEPTED',accepted_at=clock_timestamp() WHERE design_id=:d"),{'d':self.design_id})
        await self.commit_request()
        self.assertNotIn(str(self.engineer.id),[row['id'] for row in (await self.data('staff',limit=50))['data']])
        self.assertEqual((await self.data('targets'))['data'],[])
        self.assertNotIn(str(self.design_id),[row['id'] for row in (await self.data('designs',limit=50))['data']])
        self.assertEqual(self.provider_calls,0)

    async def test_export_scope_privacy_retired_profiles_and_closed_forms(self):
        schema,version=uuid4(),uuid4()
        fields=copy.deepcopy(self.form.field_snapshot)
        for field in fields:
            if 'schema_id' in field:
                field['schema_id']=str(schema)
        fields.append({'field_key':'private_contact','label':'Protected customer contact','field_type':'integer','display_order':300})
        form=replace(self.form,schema_id=str(schema),version_id=str(version),field_snapshot=fields,title='Scoped field form')
        # Mapping v1 rejects subset exports, rather than silently omitting fields.
        with self.assertRaises(CompileError):
            build_artifact(form,ExportContext(self.scope.tenant_id,
                frozenset(field['field_key'] for field in self.form.field_snapshot),'private-scope-reference-not-for-ui'))
        artifact=build_artifact(form,ExportContext(self.scope.tenant_id,
            frozenset(field['field_key'] for field in fields),'private-scope-reference-not-for-ui'))
        await self.db.execute(text('''INSERT INTO form_schemas(id,tenant_id,name,machine_name,module,status,current_version)
            VALUES(:i,:t,'Scoped field form',:m,'field_ops','published',1)'''),
            {'i':schema,'t':ref.TENANT_A,'m':'scoped_'+schema.hex})
        await self.db.execute(text('''INSERT INTO form_schema_versions(id,schema_id,tenant_id,version_number,published_at,field_snapshot,is_current)
            VALUES(:i,:s,:t,1,clock_timestamp(),CAST(:fields AS jsonb),true)'''),
            {'i':version,'s':schema,'t':ref.TENANT_A,'fields':json.dumps(fields)})
        await self.commit_request()
        await self.inbox.register_publication(self.scope,artifact)
        response=await self.choices('publications',limit=50)
        self.assertEqual(response.status_code,200,response.text)
        self.assertIn(str(version),[row['id'] for row in response.json()['data']])
        for secret in ('private_contact','Protected customer contact','field_snapshot','artifact_xml','private-scope-reference-not-for-ui'):
            self.assertNotIn(secret,response.text)
        people=await self.choices('staff',limit=50)
        for secret in ('email','password_hash','phone'):
            self.assertNotIn(secret,people.text)
        connection=await self.choices('connections',limit=50)
        self.assertNotIn('base_url',connection.text)
        self.assertNotIn('bearer_token',connection.text)
        await self.db.execute(text("UPDATE form_schemas SET status='draft' WHERE id=:s"),{'s':schema})
        await self.commit_request()
        self.assertNotIn(str(version),[row['id'] for row in (await self.data('publications',limit=50))['data']])
        # A trusted configuration restart replaces the runtime; approved profile
        # maps are intentionally immutable and must never be cleared in place.
        await self.http.aclose()
        self.runtime=CollectionRuntime(())
        self.serve_api()
        self.assertEqual((await self.data('connections',limit=50))['data'],[])
        self.assertEqual((await self.choices('publications')).status_code,409)
        self.assertEqual(self.provider_calls,0)
