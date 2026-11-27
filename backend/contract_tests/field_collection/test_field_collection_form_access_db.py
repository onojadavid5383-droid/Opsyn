"""IF-4B.26 audited collector form access: real JWT, restricted roles and PostGIS; controlled Central."""
import asyncio
import unittest
from uuid import UUID, uuid4

import httpx
from sqlalchemy import text

from scripts import seed_fttx_reference as ref
from test_field_collection_api_db import PREFIX
from test_field_collection_delivery_db import DeliveryFixture


class FormAccessJourney(DeliveryFixture, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.form_granted = False
        self.write_mode = 'normal'
        self.writes = []
        fallback = self.provider_handler

        async def central(request):
            prefix = f'/v1/projects/{self.scope.project_id}/forms/{self.form_id}/assignments/app-user/'
            if request.method in ('POST', 'DELETE') and request.url.path.startswith(prefix):
                self.writes.append((request.method, int(request.url.path.removeprefix(prefix))))
                if self.write_mode == 'lost-before':
                    raise httpx.ConnectError('request never arrived')
                if self.write_mode == 'refused':
                    return httpx.Response(403, content=b'private source refusal')
                self.form_granted = request.method == 'POST'
                if self.write_mode == 'lost-after':
                    raise httpx.ReadTimeout('response lost after the write')
                return httpx.Response(200, json={'success': True})
            return await fallback(request)
        self.provider_handler = central

    async def asyncTearDown(self):
        try:
            await self.grant_update(False)
            await self.owner(self.admin.id)
        finally:
            await super().asyncTearDown()

    async def grant_update(self, enabled):
        await self.db.execute(text('''INSERT INTO role_feature_overrides(tenant_id,role_id,feature_key,is_granted)
            VALUES(:t,:r,'deployment.update',:e) ON CONFLICT(tenant_id,role_id,feature_key) DO UPDATE SET is_granted=:e'''),
            {'t': ref.TENANT_A, 'r': self.engineer.role_id, 'e': enabled})
        await self.commit_request()

    async def owner(self, user):
        await self.db.execute(text('UPDATE projects SET owner_id=:u WHERE id=:p'), {'u': user, 'p': ref.PROJECT_A})
        await self.commit_request()

    def url(self, suffix='', work=None):
        return f'{PREFIX}/issued-assignments/{work or self.work}/form-access{suffix}'

    async def request(self, action='GRANT', key=None, actor=None):
        return await self.http.post(self.url(), headers=self.headers(actor),
                                    json={'idempotency_key': key or str(uuid4()), 'action': action})

    async def apply(self, access, actor=None):
        return await self.http.post(self.url(f'/{access}/apply'), headers=self.headers(actor))

    async def change(self, action='GRANT'):
        made = await self.request(action)
        self.assertEqual(made.status_code, 201, made.text)
        applied = await self.apply(made.json()['data']['id'])
        self.assertEqual(applied.status_code, 200, applied.text)
        return applied.json()['data']

    async def outcome(self, access):
        return await self.db.scalar(text('SELECT outcome FROM fc_inbox.collector_grants WHERE id=:i'), {'i': UUID(access)})

    async def test_grant_enables_delivery_revoke_removes_it_and_replays_change_nothing(self):
        self.assertEqual((await self.deliver()).status_code, 403)
        key = str(uuid4())
        made = await self.request(key=key)
        self.assertEqual((made.status_code, made.json()['data']['outcome']), (201, 'PENDING'), made.text)
        self.assertEqual(self.writes, [])  # intent is durable before any provider write
        access = made.json()['data']['id']
        applied = await self.apply(access)
        self.assertEqual(applied.json()['data']['outcome'], 'CONFIRMED', applied.text)
        self.assertEqual((self.writes, self.form_granted), ([('POST', 123)], True))
        replay = await self.request(key=key)
        self.assertEqual((replay.status_code, replay.json()['data']['id'], replay.json()['data']['reused']), (201, access, True))
        again = await self.apply(access)
        self.assertEqual((again.json()['data']['outcome'], again.json()['data']['reused']), ('CONFIRMED', True))
        self.assertEqual(len(self.writes), 1)
        self.assertEqual((await self.deliver()).status_code, 201)
        self.assertEqual((await self.change('REVOKE'))['outcome'], 'CONFIRMED')
        self.assertEqual((self.writes[-1], self.form_granted), (('DELETE', 123), False))
        self.assertEqual((await self.deliver(key=str(uuid4()))).status_code, 403)
        history = await self.http.get(self.url(), headers=self.headers())
        self.assertEqual([row['action'] for row in history.json()['data']], ['REVOKE', 'GRANT'])
        for private in ('token', 'request_sha256', 'idempotency_key', 'private source'):
            self.assertNotIn(private, history.text)
        conflicting = await self.request('REVOKE', key=key)
        self.assertEqual(conflicting.status_code, 409, conflicting.text)

    async def test_already_granted_is_recorded_without_a_write(self):
        self.form_granted = True
        self.assertEqual((await self.change())['outcome'], 'ALREADY')
        self.assertEqual(self.writes, [])

    async def test_lost_response_after_success_confirms_with_one_write(self):
        self.write_mode = 'lost-after'
        self.assertEqual((await self.change())['outcome'], 'CONFIRMED')
        self.assertEqual(self.writes, [('POST', 123)])

    async def test_uncertain_outcome_is_recorded_then_reconciled_by_readback(self):
        self.write_mode = 'lost-before'
        made = await self.request()
        access = made.json()['data']['id']
        first = (await self.apply(access)).json()['data']
        self.assertEqual((first['outcome'], self.form_granted), ('UNCERTAIN', False))
        self.assertEqual(await self.outcome(access), 'UNCERTAIN')
        self.write_mode = 'normal'
        second = (await self.apply(access)).json()['data']
        self.assertEqual((second['outcome'], self.form_granted), ('CONFIRMED', True))
        self.assertEqual(self.writes, [('POST', 123), ('POST', 123)])  # each write preceded by a read

    async def test_provider_refusal_is_final_and_sanitized(self):
        self.write_mode = 'refused'
        made = await self.request()
        access = made.json()['data']['id']
        refused = await self.apply(access)
        self.assertEqual(refused.json()['data']['outcome'], 'REFUSED', refused.text)
        self.assertNotIn('private source refusal', refused.text)
        self.write_mode = 'normal'
        self.assertEqual((await self.apply(access)).json()['data']['reused'], True)
        self.assertEqual(self.writes, [('POST', 123)])

    async def test_shared_grant_is_not_revoked_while_another_active_assignment_needs_it(self):
        self.form_granted = True
        other = uuid4()
        await self.db.execute(text('''INSERT INTO fc_inbox.work_items (id,tenant_id,connection_id,project_id,form_id,form_version,
            schema_version_id,design_id,deployment_id,target_id,assigned_user_id,reviewer_user_id,central_origin,central_actor_id,
            position_field,code_field,max_accuracy_m,snapshot_sha256,base_updated_at,active)
            SELECT :o,tenant_id,connection_id,project_id,form_id,form_version,schema_version_id,design_id,deployment_id,target_id,
            assigned_user_id,reviewer_user_id,central_origin,central_actor_id,position_field,code_field,max_accuracy_m,
            snapshot_sha256,base_updated_at,true FROM fc_inbox.work_items WHERE id=:w'''), {'o': other, 'w': UUID(self.work)})
        await self.commit_request()
        refused = await self.request('REVOKE')
        self.assertEqual(refused.status_code, 409, refused.text)
        self.assertEqual((self.writes, self.form_granted), ([], True))

    async def test_capability_owner_tenant_and_missing_work_are_refused_before_provider_io(self):
        calls = self.provider_calls
        await self.grant_update(False)
        await self.owner(self.engineer.id)
        self.assertEqual((await self.request(actor=self.engineer)).status_code, 403)  # owner without capability
        await self.grant_update(True)
        await self.owner(self.admin.id)
        self.assertEqual((await self.request(actor=self.engineer)).status_code, 403)  # capability without ownership
        self.assertEqual((await self.http.post(self.url(), headers=self.headers(tenant=ref.TENANT_B),
                                               json={'idempotency_key': str(uuid4()), 'action': 'GRANT'})).status_code, 401)
        self.assertEqual((await self.request(actor=self.admin, key=None)).status_code, 201)
        self.assertEqual((await self.http.post(self.url(work=uuid4()), headers=self.headers(),
                                               json={'idempotency_key': str(uuid4()), 'action': 'GRANT'})).status_code, 404)
        bad = await self.http.post(self.url(), headers=self.headers(), json={'idempotency_key': str(uuid4()), 'action': 'DELETE'})
        self.assertEqual(bad.status_code, 422)
        self.assertEqual((await self.apply(uuid4())).status_code, 404)
        self.assertEqual(self.provider_calls, calls)

    async def test_owner_loss_during_provider_io_refuses_and_leaves_the_intent_unresolved(self):
        # A non-admin coordinator: settings admins keep authority regardless of project ownership.
        await self.grant_update(True)
        await self.owner(self.engineer.id)
        made = await self.request(actor=self.engineer)
        self.assertEqual(made.status_code, 201, made.text)
        access = made.json()['data']['id']
        self.provider_entered.clear()
        self.provider_release.clear()
        self.hold_provider = True
        pending = asyncio.create_task(self.apply(access, actor=self.engineer))
        try:
            await asyncio.wait_for(self.provider_entered.wait(), 15)
            await self.owner(self.admin.id)
        finally:
            self.hold_provider = False
            self.provider_release.set()
        response = await pending
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(await self.outcome(access), 'PENDING')
        await self.owner(self.engineer.id)
        reconciled = (await self.apply(access, actor=self.engineer)).json()['data']
        self.assertIn(reconciled['outcome'], ('CONFIRMED', 'ALREADY'))
        self.assertTrue(self.form_granted)


if __name__ == '__main__':
    unittest.main()
