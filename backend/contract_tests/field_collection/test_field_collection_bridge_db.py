"""Actual existing lifecycle services, restricted PostGIS role, isolated fixtures."""
import asyncio
from dataclasses import replace
import json
import os
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4
import xml.etree.ElementTree as ET

import asyncpg
import httpx
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.context import tenant_id_ctx
from app.modules.approval import service as approval
from app.modules.deployment import service as deployment, quality
from app.modules.design import operations, service as designs
from app.modules.field_collection.central import CentralAdapter, CentralConfig
from app.modules.field_collection.deployment_bridge import register_position_work_item, forward_position, review_position
from app.modules.field_collection.inbox import ReceiptInbox
from scripts import seed_fttx_reference as ref
from test_field_collection_artifact import publication
from test_field_collection_receipts import receipt_inputs


class BridgeFixture:
    async def asyncSetUp(self):
        tenant_id_ctx.set(ref.TENANT_A)
        self.engine = create_async_engine(os.environ['DATABASE_URL'], connect_args={'command_timeout': 25})
        self.connection = await self.engine.connect()
        self.transaction = await self.connection.begin()
        self.db = AsyncSession(bind=self.connection, expire_on_commit=False)
        self.engineer = await ref.person(self.db, ref.ENGINEER)
        self.admin = await ref.person(self.db, ref.ADMIN)
        for feature in ('asbuilt.capture', 'deployment.verify'):
            await self.db.execute(text('''INSERT INTO role_feature_overrides (tenant_id,role_id,feature_key,is_granted)
                VALUES (:t,:r,:f,true) ON CONFLICT (tenant_id,role_id,feature_key) DO UPDATE SET is_granted=true'''),
                {'t': ref.TENANT_A, 'r': self.engineer.role_id, 'f': feature})
        self.design_id = await ref.new_design(self.db, self.engineer, 'IF bridge ' + uuid4().hex)
        design = await self.design()
        x, y = ref.X0 - .003, ref.Y0 - .002
        async def op(**body):
            return (await operations.apply_operation(self.db, ref.TENANT_A, self.engineer, design, body))['operation']
        fdt = (await op(op='ADD_ASSET', asset_type='FDT', lng=x, lat=y))['asset_id']
        self.target = UUID((await op(op='ADD_ASSET', asset_type='FAT', lng=x, lat=y+.0008))['asset_id'])
        fat2 = (await op(op='ADD_ASSET', asset_type='FAT', lng=x+.0006, lat=y+.0008))['asset_id']
        for fat in (str(self.target), fat2):
            await op(op='DRAW_CABLE', cable_category='BOX_TO_BOX', route='straight', fiber_count=12,
                     **{'from': {'asset_id': fdt}, 'to': {'asset_id': fat}})
        for submit in (approval.submit_design, approval.submit_boq):
            request = await submit(self.db, ref.TENANT_A, self.engineer, await self.design(), None)
            for _ in range(2):
                await approval.decide(self.db, ref.TENANT_A, self.admin, str(request['id']), 'APPROVE', None)
        await deployment.deploy(self.db, ref.TENANT_A, self.admin, await self.design(), None)
        await deployment.advance(self.db, ref.TENANT_A, self.engineer, await self.design(),
                                 [{'kind': 'asset', 'id': str(self.target)}], 'install', None)
        self.asset = (await self.db.execute(text('''SELECT asset_code,ST_X(geom) x,ST_Y(geom) y,updated_at
            FROM net_assets WHERE id=:id'''), {'id': self.target})).mappings().one()
        self.artifact, scope, original = receipt_inputs()
        self.scope = replace(scope, connection_id=str(uuid4()))
        form, _ = publication()
        await self.db.execute(text('''INSERT INTO form_schemas
            (id,tenant_id,name,machine_name,module,status,current_version)
            VALUES (:i,:t,:n,'if_bridge','field_ops','published',1) ON CONFLICT (id) DO NOTHING'''),
            {'i': UUID(form.schema_id), 't': ref.TENANT_A, 'n': form.title})
        await self.db.execute(text('''INSERT INTO form_schema_versions
            (id,schema_id,tenant_id,version_number,published_at,field_snapshot,is_current)
            VALUES (:i,:s,:t,1,clock_timestamp(),CAST(:fields AS jsonb),true) ON CONFLICT (id) DO NOTHING'''),
            {'i': UUID(form.version_id), 's': UUID(form.schema_id), 't': ref.TENANT_A,
             'fields': json.dumps(form.field_snapshot)})
        root = ET.fromstring(original.xml)
        root.find('box_id').text = self.asset['asset_code']
        root.find('position').text = f'{self.asset["y"]+.000001} {self.asset["x"]} 0 5'
        self.source = replace(original, xml=ET.tostring(root, encoding='utf-8'),
                              metadata={'instanceId': original.instance_id,
                                        'currentVersion': {'instanceId': original.revision_id, 'submitterId': 123}})
        self.pool = await asyncpg.create_pool(os.environ['DATABASE_URL'].replace('postgresql+asyncpg:', 'postgresql:'), min_size=1, max_size=2)
        self.raw_pool = (await asyncpg.create_pool(os.environ['IF_RAW_DATABASE_URL'], min_size=1, max_size=2)
                         if os.environ.get('IF_RAW_DATABASE_URL') else None)
        self.inbox = ReceiptInbox(self.raw_pool or self.pool)
        await self.prepare_connection_fixture()
        if self.raw_pool is not None:
            await self.commit_request()  # publication FK must see committed form/version
        await self.inbox.register_publication(self.scope, self.artifact)
        self.receipt = await self.inbox.capture(self.scope, self.artifact, self.source)
        self.active = True
        def handler(request):
            return httpx.Response(200, json={'id': 123, 'projectId': self.scope.project_id,
                                             'token': 'synthetic-active-token' if self.active else None})
        self.central = CentralAdapter(CentralConfig('https://central.test', self.scope.project_id,
            self.scope.tenant_id, 'synthetic-session', frozenset({'https://central.test'}),
            connection_id=self.scope.connection_id), transport=httpx.MockTransport(handler))
        self.work = await register_position_work_item(self.db, self.scope, self.admin.id, self.artifact, self.central,
            design_id=self.design_id, target_id=self.target, assigned_user_id=self.engineer.id,
            reviewer_user_id=self.admin.id, central_actor_id=123, max_accuracy_m=10)

    async def prepare_connection_fixture(self):
        if await self.db.scalar(text("SELECT to_regclass('fc_inbox.connections') IS NOT NULL")):
            async with self.pool.acquire() as connection, connection.transaction():
                await connection.execute("SELECT set_config('app.tenant_id',$1,true)", self.scope.tenant_id)
                await connection.execute('''INSERT INTO fc_inbox.connections
                    (id,tenant_id,profile_id,base_url,project_id,created_by)
                    VALUES ($1,$2,$3,'https://central.test',$4,$5)''', UUID(self.scope.connection_id),
                    UUID(self.scope.tenant_id), 'fixture-' + UUID(self.scope.connection_id).hex,
                    self.scope.project_id, self.admin.id)

    async def asyncTearDown(self):
        await self.central.__aexit__()
        if self.raw_pool is not None:
            await self.raw_pool.close()
        await self.pool.close()
        await self.db.close()
        if self.transaction.is_active:
            await self.transaction.rollback()
        await self.connection.close()
        await self.engine.dispose()

    async def design(self):
        return await designs.load_design(self.db, ref.TENANT_A, str(self.design_id))

    async def forward(self, receipt=None, caller=None):
        return await forward_position(self.db, self.scope, caller or self.engineer.id,
                                      self.work, (receipt or self.receipt).receipt_id, self.central)

    async def count(self, table):
        assert table in ('field_submissions', 'field_evidence')
        return await self.db.scalar(text(f'SELECT count(*) FROM {table} WHERE design_id=:d'), {'d': self.design_id})

    async def commit_request(self):
        await self.db.commit()
        await self.transaction.commit()
        self.transaction = await self.connection.begin()


class BridgeDatabaseJourney(BridgeFixture, unittest.IsolatedAsyncioTestCase):
    async def test_complete_receipt_is_pending_until_existing_review_accepts(self):
        before = await self.db.scalar(text('SELECT ST_AsText(geom) FROM net_assets WHERE id=:a'), {'a': self.target})
        first = await self.forward()
        again = await self.forward()
        self.assertEqual(first['submission_id'], again['submission_id'])
        self.assertTrue(again['duplicate'])
        self.assertEqual(await self.count('field_submissions'), 1)
        self.assertEqual(await self.count('field_evidence'), 2)
        self.assertEqual(await self.db.scalar(text('SELECT ST_AsText(geom) FROM net_assets WHERE id=:a'), {'a': self.target}), before)
        accepted = await review_position(self.db, self.scope, self.admin.id, self.work, self.receipt.receipt_id, 'ACCEPT', 'Reviewed field position')
        self.assertEqual(accepted['status'], 'ACCEPTED')
        coords = json.loads(await self.db.scalar(text('SELECT ST_AsGeoJSON(geom) FROM net_assets WHERE id=:a'), {'a': self.target}))['coordinates']
        self.assertAlmostEqual(coords[0], self.asset['x'])
        self.assertAlmostEqual(coords[1], self.asset['y']+.000001)
        row = await quality._item(self.db, await self.design(), 'asset', self.target)
        self.assertIn('no OPTICAL_POWER test', await quality.missing_for(self.db, ref.TENANT_A, 'asset', row))

    async def test_assignment_capability_and_source_revocation_are_independent(self):
        with self.assertRaises(HTTPException) as error:
            await self.forward(caller=self.admin.id)
        self.assertEqual(error.exception.status_code, 403)
        self.active = False
        with self.assertRaises(HTTPException) as error:
            await self.forward()
        self.assertEqual(error.exception.status_code, 403)
        self.active = True
        await self.db.execute(text('DELETE FROM department_feature_grants WHERE tenant_id=:t AND feature_key=:f'),
                              {'t': ref.TENANT_A, 'f': 'asbuilt.capture'})
        await self.db.execute(text('DELETE FROM role_feature_overrides WHERE tenant_id=:t AND role_id=:r AND feature_key=:f'),
                              {'t': ref.TENANT_A, 'r': self.engineer.role_id, 'f': 'asbuilt.capture'})
        with self.assertRaises(HTTPException) as error:
            await self.forward()
        self.assertEqual(error.exception.status_code, 403)
        self.assertEqual(await self.count('field_submissions'), 0)

    async def test_reviewer_assignment_and_installer_duties_are_preserved(self):
        await self.forward()
        with self.assertRaises(HTTPException) as error:
            await review_position(self.db, self.scope, self.engineer.id, self.work, self.receipt.receipt_id, 'ACCEPT')
        self.assertEqual(error.exception.status_code, 403)
        result = await deployment.advance(self.db, ref.TENANT_A, self.engineer, await self.design(),
            [{'kind': 'asset', 'id': str(self.target)}], 'verify', None)
        self.assertIn('installed', str(result['refused']).lower())

    async def test_stale_work_item_is_blocked_before_submission(self):
        await self.db.execute(text('UPDATE net_assets SET updated_at=clock_timestamp() WHERE id=:a'), {'a': self.target})
        with self.assertRaises(HTTPException) as error:
            await self.forward()
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(await self.count('field_submissions'), 0)

    async def test_target_change_after_dispatch_uses_existing_stale_review_gate(self):
        await self.forward()
        await self.db.execute(text('UPDATE net_assets SET updated_at=clock_timestamp() WHERE id=:a'), {'a': self.target})
        with self.assertRaises(HTTPException) as error:
            await review_position(self.db, self.scope, self.admin.id, self.work, self.receipt.receipt_id, 'ACCEPT')
        self.assertEqual(error.exception.status_code, 409)

    async def test_pending_media_and_invalid_gps_cannot_forward(self):
        for kind in ('pending', 'gps'):
            new_id = 'uuid:' + str(uuid4())
            raw = self.source.xml.replace(self.source.instance_id.encode(), new_id.encode())
            if kind == 'gps':
                root = ET.fromstring(raw)
                root.find('position').text = 'NaN 3.42 0 5'
                raw = ET.tostring(root, encoding='utf-8')
            source = replace(self.source, instance_id=new_id, revision_id=new_id, xml=raw,
                             attachments=() if kind == 'pending' else self.source.attachments)
            receipt = await self.inbox.capture(self.scope, self.artifact, source)
            with self.assertRaises(HTTPException) as error:
                await self.forward(receipt)
            self.assertEqual(error.exception.status_code, 409 if kind == 'pending' else 422)
        self.assertEqual(await self.count('field_submissions'), 0)

    async def test_failed_evidence_upload_rolls_back_submission_and_link(self):
        original = quality.upload_evidence
        async def fail(*args, **kwargs):
            await original(*args, **kwargs)
            raise RuntimeError('Injected failure after actual evidence write')
        with patch.object(quality, 'upload_evidence', fail), self.assertRaises(RuntimeError):
            await self.forward()
        self.assertEqual(await self.count('field_submissions'), 0)
        self.assertEqual(await self.count('field_evidence'), 0)
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.dispatches WHERE work_item_id=:w'), {'w': UUID(self.work)}), 0)
        await self.forward()
        self.assertEqual(await self.count('field_submissions'), 1)

    async def test_conflicting_receipt_blocks_acceptance_but_can_be_rejected(self):
        await self.forward()
        await self.commit_request()
        changed = replace(self.source, xml=self.source.xml.replace(self.asset['asset_code'].encode(), b'WRONG'))
        conflict = await self.inbox.capture(self.scope, self.artifact, changed)
        self.assertEqual(conflict.status, 'CONFLICT')
        with self.assertRaises(HTTPException) as error:
            await review_position(self.db, self.scope, self.admin.id, self.work, self.receipt.receipt_id, 'ACCEPT')
        self.assertEqual(error.exception.status_code, 409)
        rejected = await review_position(self.db, self.scope, self.admin.id, self.work, self.receipt.receipt_id, 'REJECT', 'Conflicting source evidence')
        self.assertEqual(rejected['status'], 'REJECTED')

    async def test_existing_variation_gate_is_not_bypassed(self):
        new_id = 'uuid:' + str(uuid4())
        root = ET.fromstring(self.source.xml.replace(self.source.instance_id.encode(), new_id.encode()))
        root.find('position').text = f'{self.asset["y"]+.001} {self.asset["x"]} 0 5'
        source = replace(self.source, instance_id=new_id, revision_id=new_id, xml=ET.tostring(root, encoding='utf-8'))
        receipt = await self.inbox.capture(self.scope, self.artifact, source)
        await self.forward(receipt)
        with self.assertRaises(HTTPException) as error:
            await review_position(self.db, self.scope, self.admin.id, self.work, receipt.receipt_id, 'ACCEPT')
        self.assertEqual(error.exception.status_code, 409)
        self.assertIn('variation', error.exception.detail.lower())

    async def test_concurrent_requests_dispatch_one_submission_and_evidence_set(self):
        await self.commit_request()
        async def request():
            async with AsyncSession(self.engine) as db, db.begin():
                return await forward_position(db, self.scope, self.engineer.id,
                                              self.work, self.receipt.receipt_id, self.central)
        results = await asyncio.gather(request(), request())
        self.assertEqual(results[0]['submission_id'], results[1]['submission_id'])
        self.assertEqual(sorted(r['duplicate'] for r in results), [False, True])
        self.assertEqual(await self.count('field_submissions'), 1)
        self.assertEqual(await self.count('field_evidence'), 2)

    async def test_new_revision_requires_rejection_of_previous_pending_revision(self):
        await self.forward()
        revision = 'uuid:' + str(uuid4())
        source = replace(self.source, revision_id=revision,
                         xml=self.source.xml.replace(self.source.revision_id.encode(), revision.encode()),
                         metadata={'instanceId': self.source.instance_id,
                                   'currentVersion': {'instanceId': revision, 'submitterId': 123}})
        receipt = await self.inbox.capture(self.scope, self.artifact, source)
        with self.assertRaises(HTTPException) as error:
            await self.forward(receipt)
        self.assertEqual(error.exception.status_code, 409)
        await review_position(self.db, self.scope, self.admin.id, self.work,
                              self.receipt.receipt_id, 'REJECT', 'New corrected observation required')
        await self.forward(receipt)
        self.assertEqual(await self.count('field_submissions'), 2)

    async def test_disabled_staff_and_wrong_source_submitter_cannot_forward(self):
        await self.db.execute(text('UPDATE users SET is_active=false WHERE id=:u'), {'u': self.engineer.id})
        with self.assertRaises(HTTPException) as error:
            await self.forward()
        self.assertEqual(error.exception.status_code, 403)
        await self.db.execute(text('UPDATE users SET is_active=true WHERE id=:u'), {'u': self.engineer.id})
        new_id = 'uuid:' + str(uuid4())
        source = replace(self.source, instance_id=new_id, revision_id=new_id,
                         xml=self.source.xml.replace(self.source.instance_id.encode(), new_id.encode()),
                         metadata={'instanceId': new_id, 'currentVersion': {'instanceId': new_id, 'submitterId': 999}})
        receipt = await self.inbox.capture(self.scope, self.artifact, source)
        with self.assertRaises(HTTPException) as error:
            await self.forward(receipt)
        self.assertEqual(error.exception.status_code, 403)
        self.assertEqual(await self.count('field_submissions'), 0)

    async def test_wrong_tenant_context_cannot_read_or_forward_work_item(self):
        await self.db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {'t': str(uuid4())})
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.work_items')), 0)
        with self.assertRaises(HTTPException) as error:
            await self.forward()
        self.assertEqual(error.exception.status_code, 403)
