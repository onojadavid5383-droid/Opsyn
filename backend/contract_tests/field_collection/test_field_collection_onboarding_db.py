"""IF-4B.26C collector onboarding: real JWT, restricted roles and PostGIS; controlled Central (no real device).

The coordinator and self-service setup codes share one identity service. No App User token is stored, logged
or returned as text; each disclosure is audited before the image is returned."""
import asyncio
import json
import os
import unittest
from itertools import count
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

import asyncpg
import httpx
from sqlalchemy import text

from app.core.redis_client import redis_pool
from app.modules.field_collection.collector_identity import QR_PER_HOUR, require_identity_match
from app.modules.field_collection.reissue import previous_references
from scripts import seed_fttx_reference as ref
from test_field_collection_api_db import PREFIX
from test_field_collection_delivery_db import DeliveryFixture

LIVE = 'Synthetic!$LiveToken0123456789abcdef'


class FakeRedis:
    def __init__(self):
        self.counts = {}

    async def incr(self, key):
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    async def expire(self, key, seconds):
        return True


class OnboardingJourney(DeliveryFixture, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.app_users, self.ids, self.mode, self.writes = {}, count(700), 'normal', []
        self.redis = FakeRedis()
        self.redis_patch = patch.object(redis_pool, 'client', self.redis)
        self.redis_patch.start()
        await self.clear_identities()
        fallback = self.provider_handler

        async def central(request):
            path, method, project = request.url.path, request.method, self.scope.project_id
            listing = f'/v1/projects/{project}/app-users'
            if method == 'GET' and path == listing:
                return httpx.Response(200, json=[{'id': i, 'projectId': project, 'displayName': u['displayName'],
                    'token': u['token'], 'deletedAt': None} for i, u in sorted(self.app_users.items())])
            if method == 'GET' and path.startswith(listing + '/') and int(path.rsplit('/', 1)[1]) in self.app_users:
                actor = int(path.rsplit('/', 1)[1])
                user = self.app_users[actor]
                return httpx.Response(200, json={'id': actor, 'projectId': project, 'displayName': user['displayName'],
                                                 'token': user['token'], 'deletedAt': None})
            if method == 'POST' and path == listing:
                self.writes.append('create')
                if self.mode == 'lost-before':
                    raise httpx.ConnectError('request never arrived')
                if self.mode == 'refused':
                    return httpx.Response(403, content=b'private source refusal')
                actor = next(self.ids)
                self.app_users[actor] = {'displayName': json.loads(request.content)['displayName'],
                                         'token': f'{LIVE}-{actor}'}
                return httpx.Response(200, json={'id': actor, 'token': self.app_users[actor]['token']})
            if method == 'DELETE' and path.startswith('/v1/sessions/'):
                self.writes.append('revoke')
                token = path.removeprefix('/v1/sessions/')
                for user in self.app_users.values():
                    if user['token'] == token:
                        user['token'] = None
                return httpx.Response(200, json={'success': True})
            return await fallback(request)
        self.provider_handler = central

    async def asyncTearDown(self):
        try:
            self.redis_patch.stop()
            await self.clear_identities()
        finally:
            await super().asyncTearDown()

    async def clear_identities(self):
        # Disposable clone only: identities committed by one journey must not decide another's outcome. The app
        # role has no DELETE on these tables (by design), so cleanup uses the clone's owner connection.
        await self.commit_request()
        database = self.engine.url.database
        self.assertRegex(database, r'^if_bridge_[0-9a-f]{16}$')
        private = Path(__file__).resolve().parents[3] / '.if-tools/inbox-test/credentials.json'
        owner = await asyncpg.connect(host=os.environ['IF_DB_HOST'], port=int(os.environ['IF_DB_PORT']),
            database=database, user='postgres', password=json.loads(private.read_text())['admin_password'])
        try:
            await owner.execute('DELETE FROM fc_inbox.collector_credential_events WHERE tenant_id=$1', ref.TENANT_A)
            await owner.execute('DELETE FROM fc_inbox.collector_identities WHERE tenant_id=$1', ref.TENANT_A)
        finally:
            await owner.close()

    def body(self, user=None, key=None):
        return {'idempotency_key': key or str(uuid4()), 'design_id': str(self.design_id),
                'connection_id': str(self.connection_id), 'user_id': str(user or self.engineer.id)}

    async def request(self, user=None, key=None, actor=None):
        return await self.http.post(f'{PREFIX}/collector-identities', headers=self.headers(actor), json=self.body(user, key))

    async def act(self, identity, action, actor=None, body=None):
        return await self.http.post(f'{PREFIX}/collector-identities/{identity}/{action}', headers=self.headers(actor),
                                    json=body)

    async def provision(self, user=None):
        made = await self.request(user)
        self.assertEqual(made.status_code, 201, made.text)
        applied = await self.act(made.json()['data']['id'], 'apply')
        self.assertEqual(applied.status_code, 200, applied.text)
        self.assertEqual(applied.json()['data']['state'], 'ACTIVE', applied.text)
        return applied.json()['data']

    async def events(self, identity):
        rows = await self.http.get(f'{PREFIX}/collector-identities/{identity}/events', headers=self.headers())
        self.assertEqual(rows.status_code, 200, rows.text)
        return [(row['action'], row['outcome']) for row in reversed(rows.json()['data'])]

    async def setup(self, identity, actor=None):
        return await self.http.get(f'{PREFIX}/collector-identities/{identity}/setup-qr', headers=self.headers(actor))

    async def own(self, actor, save=False):
        return await self.http.get(f'{PREFIX}/me/setup-qr', headers=self.headers(actor),
                                   params={'connection_id': str(self.connection_id), 'save': str(save).lower()})

    def assert_credential_image(self, response, kind='png'):
        self.assertEqual(response.status_code, 200, response.text[:300])
        self.assertEqual(response.headers['content-type'], 'image/svg+xml' if kind == 'svg' else 'image/png')
        self.assertIn('no-store', response.headers['cache-control'])
        self.assertEqual(response.headers['x-content-type-options'], 'nosniff')
        self.assertIn('sandbox', response.headers['content-security-policy'])
        self.assertNotIn(LIVE.encode(), response.content)

    async def test_provision_is_a_durable_intent_then_one_confirmed_app_user_without_duplicates(self):
        key = str(uuid4())
        made = await self.request(key=key)
        self.assertEqual((made.status_code, made.json()['data']['state']), (201, 'PROVISIONING'), made.text)
        self.assertEqual(self.writes, [])
        identity = made.json()['data']['id']
        applied = (await self.act(identity, 'apply')).json()['data']
        self.assertEqual((applied['state'], applied['outcome'], applied['central_actor_id']), ('ACTIVE', 'CONFIRMED', 700))
        self.assertTrue(self.app_users[700]['displayName'].startswith(self.engineer.username))
        replay = await self.request(key=key)
        self.assertEqual((replay.status_code, replay.json()['data']['id'], replay.json()['data']['reused']),
                         (201, identity, True))
        self.assertEqual((await self.act(identity, 'apply')).json()['data']['reused'], True)
        self.assertEqual((await self.request()).status_code, 409, 'one current App User per collector and connection')
        self.assertEqual((await self.request(key=key, user=self.admin.id)).status_code, 409, 'key reused differently')
        self.assertEqual(self.writes, ['create'])
        self.assertEqual(await self.events(identity),
                         [('PROVISION_REQUESTED', 'RECORDED'), ('PROVISION', 'CONFIRMED')])
        listed = await self.http.get(f'{PREFIX}/collector-identities', headers=self.headers(),
                                     params={'design_id': str(self.design_id), 'connection_id': str(self.connection_id)})
        self.assertEqual([row['id'] for row in listed.json()['data']], [identity])
        for response in (made, replay, listed):
            for private in (LIVE, 'token', 'display_tag', 'request_sha256', 'idempotency_key'):
                self.assertNotIn(private, response.text)

    async def test_concurrent_requests_for_one_collector_create_one_identity(self):
        results = await asyncio.wait_for(asyncio.gather(self.request(), self.request()), timeout=20)
        self.assertEqual(sorted(r.status_code for r in results), [201, 409], [r.text for r in results])
        self.assertEqual(await self.db.scalar(text('''SELECT count(*) FROM fc_inbox.collector_identities
            WHERE tenant_id=:t AND user_id=:u'''), {'t': ref.TENANT_A, 'u': self.engineer.id}), 1)

    async def test_uncertain_create_is_reconciled_by_readback_and_refusal_frees_the_slot(self):
        self.mode = 'lost-before'
        identity = (await self.request()).json()['data']['id']
        first = (await self.act(identity, 'apply')).json()['data']
        self.assertEqual((first['state'], first['outcome']), ('PROVISIONING', 'UNCERTAIN'))
        self.mode = 'normal'
        second = (await self.act(identity, 'apply')).json()['data']
        self.assertEqual((second['state'], second['outcome']), ('ACTIVE', 'CONFIRMED'))
        self.assertEqual((self.writes, len(self.app_users)), (['create', 'create'], 1))
        self.mode = 'refused'
        other = (await self.request(user=self.admin.id)).json()['data']['id']
        refused = await self.act(other, 'apply')
        self.assertEqual((refused.json()['data']['state'], refused.json()['data']['outcome']), ('FAILED', 'REFUSED'))
        self.assertNotIn('private source refusal', refused.text)
        self.mode = 'normal'
        self.assertEqual((await self.request(user=self.admin.id)).status_code, 201, 'a refused attempt frees the slot')

    async def test_coordinator_setup_code_is_an_audited_no_store_image_and_rate_limited(self):
        identity = (await self.provision())['id']
        shown = await self.setup(identity)
        self.assert_credential_image(shown)
        self.assertTrue(shown.content.startswith(b'\x89PNG'), 'inert PNG, never active SVG')
        self.assertEqual((await self.events(identity))[-1], ('SHOW_QR', 'CONFIRMED'))
        for _ in range(QR_PER_HOUR - 1):
            self.assertEqual((await self.setup(identity)).status_code, 200)
        limited = await self.setup(identity)
        self.assertEqual((limited.status_code, limited.headers.get('retry-after')), (429, '3600'))
        shows = await self.db.scalar(text('''SELECT count(*) FROM fc_inbox.collector_credential_events
            WHERE identity_id=:i AND action='SHOW_QR' '''), {'i': UUID(identity)})
        self.assertEqual(shows, QR_PER_HOUR, 'a refused request discloses and records nothing')
        with patch.object(redis_pool, 'client', None):
            self.assertEqual((await self.setup(identity)).status_code, 503, 'fails closed without the limiter')

    async def test_self_service_shows_only_the_callers_own_setup_and_cannot_be_redirected(self):
        identity = (await self.provision())['id']
        own = await self.own(self.engineer)
        self.assert_credential_image(own)
        saved = await self.own(self.engineer, save=True)
        self.assert_credential_image(saved, 'png')
        self.assertTrue(saved.headers['content-disposition'].startswith('attachment;'))
        self.assertEqual((await self.events(identity))[-2:], [('SELF_SHOW_QR', 'CONFIRMED'), ('SELF_SAVE_QR', 'CONFIRMED')])
        self.assertEqual((await self.own(self.admin)).status_code, 404, 'no identity of their own')
        # The engineer cannot reach any identity by id: no coordinator authority.
        await self.grant(False)
        for action in ('setup-qr', 'events'):
            denied = await self.http.get(f'{PREFIX}/collector-identities/{identity}/{action}',
                                         headers=self.headers(self.engineer))
            self.assertIn(denied.status_code, (403, 404), denied.text)
        extra = await self.http.get(f'{PREFIX}/me/setup-qr', headers=self.headers(self.engineer),
            params={'connection_id': str(self.connection_id), 'identity_id': identity, 'user_id': str(self.admin.id)})
        self.assertEqual(extra.status_code, 200, 'unknown parameters select nothing; it is still the caller')
        other_tenant = await self.http.get(f'{PREFIX}/collector-identities/{identity}/setup-qr',
                                           headers=self.headers(tenant=ref.TENANT_B))
        self.assertIn(other_tenant.status_code, (401, 403, 404))

    async def grant(self, enabled):
        await self.db.execute(text('''INSERT INTO role_feature_overrides(tenant_id,role_id,feature_key,is_granted)
            VALUES(:t,:r,'deployment.update',:e) ON CONFLICT(tenant_id,role_id,feature_key) DO UPDATE SET is_granted=:e'''),
            {'t': ref.TENANT_A, 'r': self.engineer.role_id, 'e': enabled})
        await self.commit_request()

    async def test_revoke_is_refused_while_bound_then_replace_revokes_and_lists_reissue(self):
        self.ids = count(123)  # the fixture's active assignment uses App User 123
        old = (await self.provision())['id']
        refused = await self.act(old, 'revoke')
        self.assertEqual(refused.status_code, 409, refused.text)
        self.assertEqual(self.writes, ['create'])
        replaced = await self.act(old, 'replace', body={'idempotency_key': str(uuid4())})
        self.assertEqual(replaced.status_code, 201, replaced.text)
        data = replaced.json()['data']
        self.assertEqual((data['previous']['state'], data['replacement']['state']), ('REVOKING', 'PROVISIONING'))
        bound = await self.db.execute(text('''SELECT id::text FROM fc_inbox.work_items WHERE tenant_id=:t
            AND connection_id=:c AND central_actor_id=123 AND active ORDER BY id'''),
            {'t': ref.TENANT_A, 'c': self.connection_id})
        self.assertIn(self.work, data['reissue'])
        self.assertEqual(data['reissue'], bound.scalars().all(), 'exactly the active assignments on the old App User')
        new = data['replacement']['id']
        self.assertEqual((await self.act(new, 'apply')).json()['data']['central_actor_id'], 124)
        revoked = (await self.act(old, 'apply')).json()['data']
        self.assertEqual((revoked['state'], revoked['outcome']), ('REVOKED', 'CONFIRMED'))
        self.assertIsNone(self.app_users[123]['token'])
        self.assertEqual((await self.setup(old)).status_code, 409)
        self.assert_credential_image(await self.own(self.engineer))
        self.assertEqual((await self.events(old))[-1], ('REVOKE', 'CONFIRMED'))

    async def test_plain_revoke_of_an_unbound_app_user_and_revoked_on_central_refuses_a_code(self):
        identity = (await self.provision(self.admin.id))['id']
        self.assertEqual((await self.act(identity, 'revoke')).json()['data']['state'], 'REVOKING')
        self.assertEqual((await self.act(identity, 'apply')).json()['data']['state'], 'REVOKED')
        self.assertEqual(self.writes, ['create', 'revoke'])
        again = await self.act(identity, 'apply')
        self.assertEqual(again.json()['data']['reused'], True)
        other = (await self.provision(self.engineer.id))['id']
        actor = await self.db.scalar(text('SELECT central_actor_id FROM fc_inbox.collector_identities WHERE id=:i'),
                                     {'i': UUID(other)})
        self.app_users[actor]['token'] = None  # revoked directly on Central
        self.assertEqual((await self.setup(other)).status_code, 409)
        self.assertEqual((await self.events(other))[-1], ('SHOW_QR', 'REFUSED'))

    async def test_issuance_guard_keeps_each_collector_on_their_own_app_user(self):
        mine = await self.provision()
        actor = mine['central_actor_id']
        conn = self.connection_id
        await require_identity_match(self.db, ref.TENANT_A, conn, self.engineer.id, actor)
        for user, wrong in ((self.engineer.id, actor + 1), (self.admin.id, actor)):
            with self.assertRaises(Exception) as error:
                await require_identity_match(self.db, ref.TENANT_A, conn, user, wrong)
            self.assertEqual(getattr(error.exception, 'status_code', None), 409)

    async def copy_work(self, actor, **changes):
        columns = (await self.db.execute(text('''SELECT column_name FROM information_schema.columns
            WHERE table_schema='fc_inbox' AND table_name='work_items' ORDER BY ordinal_position'''))).scalars().all()
        new = uuid4()
        values = {'id': ':new', 'central_actor_id': ':actor', 'active': 'false'} | {k: f':{k}' for k in changes}
        await self.db.execute(text(f'''INSERT INTO fc_inbox.work_items ({','.join(columns)})
            SELECT {','.join(values.get(c, c) for c in columns)} FROM fc_inbox.work_items WHERE tenant_id=:t AND id=:old'''),
            {'t': ref.TENANT_A, 'old': UUID(self.work), 'new': new, 'actor': actor, **changes})
        return await self.work_row(new)

    async def work_row(self, work):
        return (await self.db.execute(text('SELECT * FROM fc_inbox.work_items WHERE tenant_id=:t AND id=:w'),
            {'t': ref.TENANT_A, 'w': UUID(str(work))})).mappings().one()

    async def test_reissued_assignment_accepts_only_its_replace_chain_predecessors(self):
        # 26C-L: forms filled under App User 123 are sent by its replacement 124 and still name the old work.
        self.ids = count(123)
        old = (await self.provision())['id']
        replaced = await self.act(old, 'replace', body={'idempotency_key': str(uuid4())})
        self.assertEqual(replaced.status_code, 201, replaced.text)
        await self.act(replaced.json()['data']['replacement']['id'], 'apply')
        await self.act(old, 'apply')
        savepoint = await self.db.begin_nested()  # the copied work items never outlive this test
        try:
            reissued = await self.copy_work(124)
            self.assertEqual(await previous_references(self.db, reissued), (self.work,))
            # The old assignment never accepts the replacement's forms: its chain has no predecessor.
            self.assertEqual(await previous_references(self.db, await self.work_row(self.work)), ())
            # Outside the chain: an App User that was never replaced into 124, or another collector's work.
            stranger = await self.copy_work(999)
            other_user = await self.copy_work(123, assigned_user_id=self.admin.id, reviewer_user_id=self.engineer.id)
            accepted = await previous_references(self.db, reissued)
            self.assertNotIn(str(stranger['id']), accepted)
            self.assertNotIn(str(other_user['id']), accepted)
            self.assertEqual(await previous_references(self.db, stranger), ())
        finally:
            await savepoint.rollback()

    async def test_requests_need_coordinator_authority(self):
        await self.grant(False)
        denied = await self.request(actor=self.engineer)
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(await self.db.scalar(text('''SELECT count(*) FROM fc_inbox.collector_identities
            WHERE tenant_id=:t AND created_by=:u'''), {'t': ref.TENANT_A, 'u': self.engineer.id}), 0)
