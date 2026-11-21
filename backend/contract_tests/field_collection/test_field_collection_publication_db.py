"""Real pinned ODK parser + authenticated publication/recovery + actual lifecycle DB."""
import asyncio
import copy
from dataclasses import replace
import json
from pathlib import Path
import unittest
import traceback
from unittest.mock import patch
from urllib.parse import unquote
from uuid import UUID, uuid4
import xml.etree.ElementTree as ET

from fastapi import HTTPException
import httpx
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.modules.field_collection import publication as service
from app.modules.field_collection.artifact import OdkValidation, build_artifact
from app.modules.field_collection.compiler import publication_form_id
from app.modules.field_collection.publication_runtime import ExportPolicy, PublicationRuntime, ValidatorConfig
from scripts import seed_fttx_reference as ref
from test_field_collection_intake_db import IntakeFixture
from test_field_collection_api_db import PREFIX

JAR_PIN = '92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3'
ROOT = Path('/if_work')


class PublicationFixture(IntakeFixture):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        schema_id, version_id = uuid4(), uuid4()
        fields = copy.deepcopy(self.form.field_snapshot)
        for field in fields:
            if 'schema_id' in field:
                field['schema_id'] = str(schema_id)
        self.form = replace(self.form, schema_id=str(schema_id), version_id=str(version_id),
                            title='Publication pilot', field_snapshot=fields)
        await self.db.execute(text('''INSERT INTO form_schemas
            (id,tenant_id,name,machine_name,module,status,current_version)
            VALUES (:i,:t,'Publication pilot',:machine,'field_ops','published',1)'''),
            {'i': schema_id, 't': ref.TENANT_A, 'machine': 'if_publish_' + schema_id.hex})
        await self.db.execute(text('''INSERT INTO form_schema_versions
            (id,schema_id,tenant_id,version_number,published_at,field_snapshot,is_current)
            VALUES (:i,:s,:t,1,clock_timestamp(),CAST(:fields AS jsonb),true)'''),
            {'i': version_id, 's': schema_id, 't': ref.TENANT_A, 'fields': json.dumps(fields)})
        self.policy = ExportPolicy('publication-pilot', ref.TENANT_A, self.connection_id, version_id,
                                   frozenset(f['field_key'] for f in fields), 'reviewed-export-policy-v1')
        self.validator = ValidatorConfig(ROOT / '.if-tools/linux-validator/jdk4py/java-runtime/bin/java',
            ROOT / '.if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar', JAR_PIN)
        self.publications = PublicationRuntime((self.policy,), self.validator)
        self.artifact = build_artifact(self.form, self.policy.context())
        self.form_id = publication_form_id(self.scope.tenant_id, self.form.schema_id)
        root = ET.fromstring(self.source.xml)
        root.set('id', self.form_id)
        self.source = replace(self.source, xml=ET.tostring(root, encoding='utf-8'))
        self.remote_xml = None
        self.remote_creates = 0
        self.remote_posts = 0
        self.lose_create = False
        self.prepare_body = {'policy_id': self.policy.policy_id, 'idempotency_key': str(uuid4())}
        await self.http.aclose()
        self.serve_api(self.publications)
        fallback = self.app.exception_handlers[DBAPIError]
        async def diagnostic(request, error):
            cause = error
            while getattr(cause, '__cause__', None) is not None:
                cause = cause.__cause__
            report = {'error_type': type(cause).__name__, 'sqlstate': getattr(cause, 'sqlstate', None),
                      'constraint': getattr(cause, 'constraint_name', None),
                      'message': str(cause).splitlines()[0],
                      'frames': [{'file': f.filename, 'line': f.lineno, 'function': f.name}
                                 for f in traceback.extract_tb(error.__traceback__)
                                 if 'field_collection' in f.filename]}
            (ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-4B.6/db-diagnostic.json').write_text(json.dumps(report, indent=2))
            return await fallback(request, error)
        self.app.add_exception_handler(DBAPIError, diagnostic)
        await self.commit_request()

    async def respond(self, request):
        if self.provider_failure:
            return httpx.Response(503)
        path = unquote(request.url.path)
        base = f'/v1/projects/{self.scope.project_id}/forms'
        if path == base and request.method == 'POST':
            self.remote_posts += 1
            if self.remote_xml is not None:
                return httpx.Response(409)
            self.remote_xml = request.content
            self.remote_creates += 1
            if self.lose_create:
                self.provider_failure = True
                raise httpx.ReadError('Synthetic lost create response')
            return httpx.Response(201, json={})
        if path == base + '/' + self.form_id:
            return httpx.Response(404) if self.remote_xml is None else httpx.Response(200,
                json={'version': '1', 'publishedAt': '2026-11-12T00:00:00Z'})
        if path == base + '/' + self.form_id + '.xml':
            return httpx.Response(404) if self.remote_xml is None else httpx.Response(200, content=self.remote_xml)
        return await super().respond(request)

    async def prepare(self, body=None, actor=None):
        return await self.http.post(PREFIX + '/publications', headers=self.headers(actor),
                                    json=self.prepare_body if body is None else body)

    async def publish(self, job_id, actor=None, body=None):
        return await self.http.post(f'{PREFIX}/publications/{job_id}/publish', headers=self.headers(actor),
                                    json={} if body is None else body)

    async def prepared(self, actor=None):
        response = await self.prepare(actor=actor)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()['data']['status'], 'PREPARED')
        return response.json()['data']['id']

    async def mapping_count(self):
        return await self.db.scalar(text('SELECT count(*) FROM fc_inbox.publications WHERE tenant_id=:t AND form_id=:f'),
                                    {'t': ref.TENANT_A, 'f': self.form_id})

class PublicationJourney(PublicationFixture, unittest.IsolatedAsyncioTestCase):
    async def test_real_validator_prepare_publish_issue_capture_and_review(self):
        job = await self.prepared()
        self.assertEqual(self.provider_calls, 0)
        self.assertEqual(await self.mapping_count(), 0)
        published = await self.publish(job)
        self.assertEqual(published.status_code, 200, published.text)
        self.assertEqual(published.json()['data']['status'], 'CONFIRMED')
        self.assertEqual(self.remote_creates, 1)
        stored = (await self.db.execute(text('''SELECT artifact_xml,artifact_manifest,validator_sha256
            FROM fc_inbox.publication_jobs WHERE tenant_id=:t AND id=:i'''),
            {'t': ref.TENANT_A, 'i': UUID(job)})).mappings().one()
        self.assertEqual(bytes(stored['artifact_xml']), self.remote_xml)
        self.assertEqual(stored['validator_sha256'], JAR_PIN)
        # Mutable form name must not reconstruct a prepared export.
        await self.db.execute(text("UPDATE form_schemas SET name='Renamed' WHERE id=:s"), {'s': UUID(self.form.schema_id)})
        await self.commit_request()
        issued = await self.http.post(PREFIX + '/work-items', headers=self.headers(), json={
            'idempotency_key': str(uuid4()), 'connection_id': self.scope.connection_id,
            'design_id': str(self.design_id), 'target_id': str(self.target), 'schema_version_id': self.form.version_id,
            'assigned_user_id': str(self.engineer.id), 'reviewer_user_id': str(self.admin.id),
            'central_actor_id': 123, 'max_accuracy_m': 10, 'reference_field': 'work_item_ref'})
        self.assertEqual(issued.status_code, 201, issued.text)
        self.work = issued.json()['data']['id']
        root = ET.fromstring(self.source.xml)
        root.find('work_item_ref').text = self.work
        self.source = replace(self.source, xml=ET.tostring(root, encoding='utf-8'))
        captured = await self.capture_api()
        self.assertEqual(captured.status_code, 200, captured.text)
        self.receipt = replace(self.receipt, receipt_id=captured.json()['data']['receipt_id'])
        self.assertEqual((await self.forward_api()).status_code, 200)
        reviewed = await self.http.post(self.receipt_path('review'), headers=self.headers(), json={'decision': 'ACCEPT'})
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.assertEqual(reviewed.json()['data']['status'], 'ACCEPTED')

    async def test_remote_success_local_failure_recovers_without_second_create(self):
        job = await self.prepared()
        original = service._register
        async def fail_after_mapping(*args):
            await original(*args)
            raise HTTPException(503, 'Synthetic local confirmation failure')
        with patch.object(service, '_register', fail_after_mapping):
            failed = await self.publish(job)
        self.assertEqual(failed.status_code, 503, failed.text)
        self.assertEqual(await self.mapping_count(), 0)
        self.assertEqual(self.remote_creates, 1)
        status = await self.http.get(f'{PREFIX}/publications/{job}', headers=self.headers())
        self.assertEqual(status.json()['data']['status'], 'PREPARED')
        recovered = await self.publish(job)
        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertEqual(await self.mapping_count(), 1)
        self.assertEqual(self.remote_posts, 1)
        calls = self.provider_calls
        self.provider_failure = True
        self.assertEqual((await self.transfer(False)).status_code, 200)
        replay = await self.publish(job)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertTrue(replay.json()['data']['reused'])
        self.assertEqual(self.provider_calls, calls)

    async def test_concurrent_prepare_and_publish_produce_one_intent_and_confirmation(self):
        responses = await asyncio.wait_for(asyncio.gather(self.prepare(), self.prepare()), timeout=60)
        self.assertTrue(all(r.status_code == 201 for r in responses), [r.text for r in responses])
        ids = [r.json()['data']['id'] for r in responses]
        self.assertEqual(ids[0], ids[1])
        self.assertEqual(sorted(r.json()['data']['reused'] for r in responses), [False, True])
        published = await asyncio.wait_for(asyncio.gather(self.publish(ids[0]), self.publish(ids[0])), timeout=60)
        self.assertTrue(all(r.status_code == 200 for r in published), [r.text for r in published])
        self.assertEqual(self.remote_creates, 1)
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.publication_confirmations WHERE job_id=:i'),
                                             {'i': UUID(ids[0])}), 1)

    async def test_lost_create_response_and_remote_conflict_preserve_recoverable_intent(self):
        job = await self.prepared()
        self.remote_xml = b'different remote form'
        self.assertEqual((await self.publish(job)).status_code, 409)
        self.assertEqual(self.remote_posts, 0)
        self.remote_xml = None
        self.lose_create = True
        failed = await self.publish(job)
        self.assertEqual(failed.status_code, 503, failed.text)
        self.assertEqual(await self.mapping_count(), 0)
        self.provider_failure = False
        recovered = await self.publish(job)
        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertEqual(self.remote_posts, 1)

    async def test_connection_disabled_during_io_refuses_confirmation_then_reconciles(self):
        job = await self.prepared()
        self.hold_provider = True
        pending = asyncio.create_task(self.publish(job))
        try:
            await asyncio.wait_for(self.provider_entered.wait(), timeout=20)
            self.assertEqual((await self.transfer(False)).status_code, 200)
        finally:
            self.hold_provider = False
            self.provider_release.set()
        failed = await asyncio.wait_for(pending, timeout=30)
        self.assertEqual(failed.status_code, 409, failed.text)
        self.assertEqual(await self.mapping_count(), 0)
        self.assertEqual(self.remote_creates, 1)
        self.assertEqual((await self.transfer(True)).status_code, 200)
        self.assertEqual((await self.publish(job)).status_code, 200)
        self.assertEqual(self.remote_posts, 1)

    async def form_permission(self, active):
        await self.db.execute(text('''INSERT INTO role_feature_overrides (tenant_id,role_id,feature_key,is_granted)
            VALUES (:t,:r,'forms.admin',:active) ON CONFLICT (tenant_id,role_id,feature_key)
            DO UPDATE SET is_granted=:active'''), {'t': ref.TENANT_A, 'r': self.engineer.role_id, 'active': active})
        await self.commit_request()

    async def test_revoked_publisher_during_io_and_unassigned_form_admin_are_denied(self):
        await self.form_permission(True)
        admin_job = await self.prepared()
        denied = await self.publish(admin_job, actor=self.engineer)
        self.assertEqual(denied.status_code, 404, denied.text)
        # A new key/version cannot silently create a second intent.
        duplicate = await self.prepare({**self.prepare_body, 'idempotency_key': str(uuid4())}, actor=self.engineer)
        self.assertEqual(duplicate.status_code, 409, duplicate.text)
        # Revoke the in-flight publisher's active-account authority after remote I/O starts.
        self.hold_provider = True
        pending = asyncio.create_task(self.publish(admin_job))
        try:
            await asyncio.wait_for(self.provider_entered.wait(), timeout=20)
            await self.db.execute(text('UPDATE users SET is_active=false WHERE id=:u'), {'u': self.admin.id})
            await self.commit_request()
        finally:
            self.hold_provider = False
            self.provider_release.set()
        try:
            denied = await asyncio.wait_for(pending, timeout=30)
            self.assertEqual(denied.status_code, 403, denied.text)
            self.assertEqual(await self.mapping_count(), 0)
        finally:
            await self.db.execute(text('UPDATE users SET is_active=true WHERE id=:u'), {'u': self.admin.id})
            await self.commit_request()
        self.assertEqual((await self.publish(admin_job)).status_code, 200)

    async def test_validator_unavailable_rejection_and_export_policy_drift_do_not_publish(self):
        original = self.publications.validator
        self.publications.validator = replace(original, jar_sha256='0' * 64)
        unavailable = await self.prepare()
        self.assertEqual(unavailable.status_code, 503, unavailable.text)
        self.publications.validator = original
        async def rejected(artifact):
            return OdkValidation(False, 1, '', '', JAR_PIN, '0' * 64)
        with patch.object(self.publications, 'validate', rejected):
            self.assertEqual((await self.prepare()).status_code, 422)
        job = await self.prepared()
        changed = replace(self.policy, policy_reference='unapproved-policy-change')
        await self.http.aclose()
        self.serve_api(PublicationRuntime((changed,), original))
        drift = await self.publish(job)
        self.assertEqual(drift.status_code, 409, drift.text)
        self.assertEqual(self.remote_posts, 0)
        self.assertEqual(await self.mapping_count(), 0)

    async def test_strict_requests_tenant_isolation_and_immutable_prepared_bytes(self):
        self.assertEqual((await self.http.post(PREFIX + '/publications', json=self.prepare_body)).status_code, 401)
        await self.form_permission(False)
        self.assertEqual((await self.prepare(actor=self.engineer)).status_code, 403)
        for extra in ({'artifact_xml': '<data/>'}, {'validator_result': True}, {'bearer_token': 'caller'},
                      {'tenant_id': str(ref.TENANT_B)}, {'allowed_field_keys': ['box_id']}):
            self.assertEqual((await self.prepare(self.prepare_body | extra)).status_code, 422)
        self.assertEqual((await self.prepare(self.prepare_body | {'policy_id': 'other-policy'})).status_code, 404)
        job = await self.prepared()
        status = await self.http.get(f'{PREFIX}/publications/{job}', headers=self.headers())
        for private in ('artifact_xml', 'artifact_manifest', 'field_snapshot', 'reviewed-export-policy-v1', 'synthetic-provider-secret'):
            self.assertNotIn(private, status.text)
        self.assertEqual((await self.publish(job, body={'validation': True})).status_code, 422)
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():
                await self.db.execute(text("UPDATE fc_inbox.publication_jobs SET artifact_xml='x' WHERE id=:i"), {'i': UUID(job)})
        await self.db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {'t': str(ref.TENANT_B)})
        self.assertEqual(await self.db.scalar(text('SELECT count(*) FROM fc_inbox.publication_jobs')), 0)
        await self.db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {'t': str(ref.TENANT_A)})

    async def test_unsupported_export_and_changed_snapshot_are_refused(self):
        incomplete = replace(self.policy, allowed_field_keys=frozenset({'box_id'}))
        await self.http.aclose()
        self.serve_api(PublicationRuntime((incomplete,), self.validator))
        invalid = await self.prepare()
        self.assertEqual(invalid.status_code, 422, invalid.text)
        await self.http.aclose()
        self.serve_api(self.publications)
        job = await self.prepared()
        fields = copy.deepcopy(self.form.field_snapshot)
        fields[0]['label'] = 'Changed snapshot'
        await self.db.execute(text('UPDATE form_schema_versions SET field_snapshot=CAST(:f AS jsonb) WHERE id=:i'),
                              {'i': UUID(self.form.version_id), 'f': json.dumps(fields)})
        await self.commit_request()
        refused = await self.publish(job)
        self.assertEqual(refused.status_code, 409, refused.text)
        self.assertEqual(self.remote_posts, 0)
