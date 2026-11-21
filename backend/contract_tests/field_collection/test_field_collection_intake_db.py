"""Assigned HTTP intake -> pinned provider bytes -> durable inbox -> guarded review."""
import asyncio
import copy
from dataclasses import replace
import json
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch
from urllib.parse import unquote
from uuid import UUID, uuid4
import xml.etree.ElementTree as ET

import asyncpg
import httpx
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.modules.field_collection.artifact import build_artifact
from app.modules.field_collection.compiler import ExportContext, publication_form_id
from app.modules.field_collection.deployment_bridge import register_position_work_item
from app.modules.field_collection import intake
from app.modules.field_collection.receipts import Attachment, ReceiptError
from scripts import seed_fttx_reference as ref
from test_field_collection_api_db import CollectionApiFixture, PREFIX
from test_field_collection_artifact import publication


class IntakeFixture(CollectionApiFixture):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        base, _ = publication()
        schema_id, version_id = uuid4(), uuid4()
        fields = copy.deepcopy(base.field_snapshot)
        for field in fields:
            if 'schema_id' in field:
                field['schema_id'] = str(schema_id)
        fields.append({'field_key': 'work_item_ref', 'field_type': 'string', 'label': 'Work item reference',
                       'display_order': 200, 'is_required': True})
        self.form = replace(base, schema_id=str(schema_id), version_id=str(version_id), title='Assigned intake', field_snapshot=fields)
        self.context = ExportContext(self.scope.tenant_id, frozenset(f['field_key'] for f in fields), 'intake-policy-v1')
        self.artifact = build_artifact(self.form, self.context)
        self.form_id = publication_form_id(self.scope.tenant_id, self.form.schema_id)
        await self.db.execute(text('''INSERT INTO form_schemas
            (id,tenant_id,name,machine_name,module,status,current_version)
            VALUES (:i,:t,'Assigned intake',:machine,'field_ops','published',1)'''),
            {'i': schema_id, 't': ref.TENANT_A, 'machine': 'if_intake_' + schema_id.hex})
        await self.db.execute(text('''INSERT INTO form_schema_versions
            (id,schema_id,tenant_id,version_number,published_at,field_snapshot,is_current)
            VALUES (:i,:s,:t,1,clock_timestamp(),CAST(:fields AS jsonb),true)'''),
            {'i': version_id, 's': schema_id, 't': ref.TENANT_A, 'fields': json.dumps(fields)})
        if os.environ.get('IF_RAW_DATABASE_URL'):
            await self.commit_request()
        await self.inbox.register_publication(self.scope, self.artifact)
        self.work = await self.issue_work()
        root = ET.fromstring(self.source.xml)
        root.set('id', self.form_id)
        ET.SubElement(root, 'work_item_ref').text = self.work
        instance_id = 'uuid:' + str(uuid4())
        root.find('meta/instanceID').text = instance_id
        self.source = replace(self.source, instance_id=instance_id, revision_id=instance_id,
            xml=ET.tostring(root, encoding='utf-8'), metadata={'instanceId': instance_id,
                'currentVersion': {'instanceId': instance_id, 'submitterId': 123}})
        self.provider_failure = False
        self.provider_handler = self.respond
        await self.commit_request()

    async def issue_work(self):
        return await register_position_work_item(self.db, self.scope, self.admin.id, self.artifact, self.central,
            design_id=self.design_id, target_id=self.target, assigned_user_id=self.engineer.id,
            reviewer_user_id=self.admin.id, central_actor_id=123, max_accuracy_m=10)

    async def respond(self, request):
        path = unquote(request.url.path)
        if self.provider_failure:
            return httpx.Response(503)
        if path == f'/v1/projects/{self.scope.project_id}/app-users/123':
            return httpx.Response(200, json={'id': 123, 'projectId': self.scope.project_id,
                                            'token': 'synthetic-collector-token' if self.active else None})
        base = f'/v1/projects/{self.scope.project_id}/forms/{self.form_id}/submissions/{self.source.instance_id}'
        version = base + f'/versions/{self.source.revision_id}'
        if path == base:
            return httpx.Response(200, json=self.source.metadata)
        if path == version + '.xml':
            return httpx.Response(200, content=self.source.xml, headers={'content-type': 'application/xml'})
        if path == version + '/attachments':
            return httpx.Response(200, json=[{'name': a.name, 'exists': a.content is not None} for a in self.source.attachments])
        for media in self.source.attachments:
            if path == version + '/attachments/' + media.name:
                return httpx.Response(200, content=media.content, headers={'content-type': media.media_type})
        return httpx.Response(404)

    async def configure(self, work=None, field='work_item_ref', actor=None):
        return await self.http.post(f'{PREFIX}/work-items/{work or self.work}/intake-binding',
            headers=self.headers(actor), json={'reference_field': field})

    async def capture_api(self, work=None, actor=None, body=None):
        return await self.http.post(f'{PREFIX}/work-items/{work or self.work}/capture',
            headers=self.headers(actor or self.engineer), json=body or {'instance_id': self.source.instance_id})

    async def receipt_count(self):
        return await self.db.scalar(text('SELECT count(*) FROM fc_inbox.receipts WHERE tenant_id=:t AND form_id=:f'),
                                    {'t': ref.TENANT_A, 'f': self.form_id})


class IntakeJourney(IntakeFixture, unittest.IsolatedAsyncioTestCase):
    async def test_capture_pending_status_forward_replay_and_existing_review(self):
        self.assertEqual((await self.configure()).status_code, 200)
        await self.db.execute(text('UPDATE form_schemas SET name=:n WHERE id=:i'),
                              {'n': 'Renamed after publication', 'i': UUID(self.form.schema_id)})
        await self.commit_request()
        captured = await self.capture_api()
        self.assertEqual(captured.status_code, 200, captured.text)
        data = captured.json()['data']
        self.assertEqual(data['status'], 'RECEIVED')
        replay = await self.capture_api()
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(replay.json()['data']['receipt_id'], data['receipt_id'])
        self.assertTrue(replay.json()['data']['duplicate'])
        self.assertEqual(await self.receipt_count(), 1)
        self.assertEqual(await self.count('field_submissions'), 0)
        status = await self.http.get(f'{PREFIX}/work-items/{self.work}/receipts', headers=self.headers(self.engineer))
        self.assertEqual(status.status_code, 200, status.text)
        self.assertEqual(status.json()['data'][0]['id'], data['receipt_id'])
        self.assertIsNone(status.json()['data'][0]['submission_id'])
        for secret in ('original_xml', 'reported_values', 'source_metadata', 'synthetic-provider-secret'):
            self.assertNotIn(secret, status.text)
        self.receipt = replace(self.receipt, receipt_id=data['receipt_id'])
        forward = await self.forward_api()
        self.assertEqual(forward.status_code, 200, forward.text)
        reviewed = await self.http.post(self.receipt_path('review'), headers=self.headers(),
                                        json={'decision': 'ACCEPT', 'note': 'Assigned field evidence reviewed'})
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.assertEqual(reviewed.json()['data']['status'], 'ACCEPTED')

    async def test_binding_contract_requires_reviewer_required_reference_and_exact_artifact(self):
        self.assertEqual((await self.capture_api()).status_code, 409)
        self.assertEqual(self.provider_calls, 0)
        self.assertEqual((await self.configure(actor=self.engineer)).status_code, 403)
        self.assertEqual((await self.configure(field='box_id')).status_code, 422)
        self.assertEqual((await self.configure(field='position')).status_code, 422)
        self.assertEqual((await self.configure()).status_code, 200)
        self.assertEqual((await self.configure()).status_code, 200)
        binding = await self.http.get(f'{PREFIX}/work-items/{self.work}/intake-binding', headers=self.headers(self.engineer))
        self.assertEqual(binding.status_code, 200, binding.text)
        self.assertEqual(binding.json()['data']['reference_field'], 'work_item_ref')
        changed = build_artifact(self.form, replace(self.context, policy_reference='different-policy'))
        with self.assertRaises(ReceiptError):
            await self.inbox.register_publication(self.scope, changed)
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():
                await self.db.execute(text("UPDATE fc_inbox.intake_bindings SET reference_field='box_id' WHERE work_item_id=:w"), {'w': UUID(self.work)})

    async def test_same_box_and_collector_do_not_allow_wrong_work_reference(self):
        other = await self.issue_work()
        await self.commit_request()
        self.assertEqual((await self.configure(other)).status_code, 200)
        wrong_work = await self.capture_api(other)
        self.assertEqual(wrong_work.status_code, 403, wrong_work.text)
        self.assertEqual(await self.receipt_count(), 0)
        self.assertEqual((await self.configure()).status_code, 200)
        captured = await self.capture_api()
        self.assertEqual(captured.status_code, 200, captured.text)
        receipt_id = captured.json()['data']['receipt_id']
        forwarded_wrong = await self.http.post(f'{PREFIX}/work-items/{other}/receipts/{receipt_id}/forward',
                                               headers=self.headers(self.engineer), json={})
        self.assertEqual(forwarded_wrong.status_code, 409, forwarded_wrong.text)
        other_status = await self.http.get(f'{PREFIX}/work-items/{other}/receipts', headers=self.headers(self.engineer))
        self.assertEqual(other_status.json()['data'], [])
        self.source = replace(self.source, metadata={**self.source.metadata,
            'currentVersion': {'instanceId': self.source.revision_id, 'submitterId': 999}})
        self.assertEqual((await self.capture_api()).status_code, 403)
        self.assertEqual(await self.receipt_count(), 1)

    async def test_concurrent_capture_requests_link_one_receipt(self):
        self.assertEqual((await self.configure()).status_code, 200)
        results = await asyncio.wait_for(asyncio.gather(self.capture_api(), self.capture_api()), timeout=20)
        self.assertTrue(all(result.status_code == 200 for result in results), [r.text for r in results])
        self.assertEqual(results[0].json()['data']['receipt_id'], results[1].json()['data']['receipt_id'])
        self.assertEqual(sorted(result.json()['data']['duplicate'] for result in results), [False, True])
        self.assertEqual(await self.receipt_count(), 1)

    async def test_partial_media_completes_and_conflicting_bytes_stay_conflicted(self):
        self.assertEqual((await self.configure()).status_code, 200)
        complete = self.source
        self.source = replace(complete, attachments=(replace(complete.attachments[0], content=None), complete.attachments[1]))
        partial = await self.capture_api()
        self.assertEqual(partial.status_code, 200, partial.text)
        self.assertEqual(partial.json()['data']['status'], 'PENDING_MEDIA')
        receipt_id = partial.json()['data']['receipt_id']
        self.receipt = replace(self.receipt, receipt_id=receipt_id)
        self.assertEqual((await self.forward_api()).status_code, 409)
        self.source = complete
        finished = await self.capture_api()
        self.assertEqual(finished.json()['data']['status'], 'RECEIVED')
        self.assertEqual(finished.json()['data']['receipt_id'], receipt_id)
        self.source = replace(complete, attachments=(Attachment('photo.png', b'contradiction', 'image/png'), complete.attachments[1]))
        conflict = await self.capture_api()
        self.assertEqual(conflict.status_code, 200, conflict.text)
        self.assertEqual(conflict.json()['data']['status'], 'CONFLICT')
        self.assertEqual((await self.forward_api()).status_code, 409)

    async def test_raw_commit_before_link_failure_is_recoverable_without_ack(self):
        self.assertEqual((await self.configure()).status_code, 200)
        async def fail_link(*args):
            raise HTTPException(503, 'Injected assignment-link failure')
        with patch.object(intake, 'link_receipt', fail_link):
            failed = await self.capture_api()
        self.assertEqual(failed.status_code, 503, failed.text)
        self.assertEqual(await self.receipt_count(), 1)
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.work_receipts WHERE work_item_id=:w'), {'w': UUID(self.work)}), 0)
        recovered = await self.capture_api()
        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertTrue(recovered.json()['data']['duplicate'])
        self.assertEqual(await self.receipt_count(), 1)

    async def test_deactivation_during_provider_wait_and_revoked_collector_do_not_store(self):
        self.assertEqual((await self.configure()).status_code, 200)
        self.hold_provider = True
        pending = asyncio.create_task(self.capture_api())
        try:
            await asyncio.wait_for(self.provider_entered.wait(), timeout=10)
            self.assertEqual((await self.transfer(False)).status_code, 200)
        finally:
            self.provider_release.set()
            result = await asyncio.wait_for(pending, timeout=15)
        self.assertEqual(result.status_code, 409, result.text)
        self.assertEqual(await self.receipt_count(), 0)
        self.assertEqual((await self.transfer(True)).status_code, 200)
        self.active = False
        self.assertEqual((await self.capture_api()).status_code, 403)
        self.assertEqual(await self.receipt_count(), 0)

    async def test_provider_failure_invalid_request_and_role_revocation_are_not_acknowledged(self):
        self.assertEqual((await self.configure()).status_code, 200)
        invalid = await self.capture_api(body={'instance_id': '../wrong', 'base_url': 'https://other.test'})
        self.assertEqual(invalid.status_code, 422, invalid.text)
        self.assertEqual(self.provider_calls, 0)
        self.provider_failure = True
        self.assertEqual((await self.capture_api()).status_code, 503)
        self.assertEqual(await self.receipt_count(), 0)
        self.provider_failure = False
        self.hold_provider = True
        pending = asyncio.create_task(self.capture_api())
        try:
            await asyncio.wait_for(self.provider_entered.wait(), timeout=10)
            await self.db.execute(text('UPDATE users SET is_deleted=true WHERE id=:u'), {'u': self.engineer.id})
            await self.commit_request()
        finally:
            self.provider_release.set()
            result = await asyncio.wait_for(pending, timeout=15)
            await self.db.execute(text('UPDATE users SET is_deleted=false WHERE id=:u'), {'u': self.engineer.id})
            await self.commit_request()
        self.assertEqual(result.status_code, 403, result.text)
        self.assertEqual(await self.receipt_count(), 0)

    async def test_privileged_inbox_pool_is_refused_and_tenant_artifacts_are_hidden(self):
        self.assertEqual((await self.configure()).status_code, 200)
        database = self.engine.url.database
        self.assertRegex(database, re.compile(r'^if_bridge_[0-9a-f]{16}$'))
        private = Path(__file__).resolve().parents[3] / '.if-tools/inbox-test/credentials.json'
        owner_pool = await asyncpg.create_pool(host=os.environ['IF_DB_HOST'], port=int(os.environ['IF_DB_PORT']),
            database=database, user='postgres', password=json.loads(private.read_text())['admin_password'], min_size=1, max_size=1)
        original_pool = self.inbox.pool
        self.inbox.pool = owner_pool
        try:
            refused = await self.capture_api()
            self.assertEqual(refused.status_code, 503, refused.text)
            self.assertEqual(self.provider_calls, 0)
        finally:
            self.inbox.pool = original_pool
            await owner_pool.close()
        await self.db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {'t': str(ref.TENANT_B)})
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.publication_artifacts')), 0)
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.intake_bindings')), 0)
