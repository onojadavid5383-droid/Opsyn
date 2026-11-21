"""Assignment briefs contain two manual values, not credentials or invented field GPS."""
import copy
from dataclasses import replace
import hashlib
import json
import unittest
from uuid import uuid4

import httpx

from app.modules.field_collection.api_contracts import DeliveryRequest
from app.modules.field_collection.artifact import build_artifact
from app.modules.field_collection.central import CentralAdapter, CentralError
from app.modules.field_collection.compiler import publication_form_id
from app.modules.field_collection.delivery_packet import make_packet
from tests.unit.test_field_collection_artifact import publication
from tests.unit.test_field_collection_central import config


def brief_inputs():
    form, context = publication()
    fields = copy.deepcopy(form.field_snapshot)
    fields.append({'field_key': 'work_ref', 'field_type': 'string', 'label': 'Assignment', 'is_required': True})
    form = replace(form, field_snapshot=fields)
    context = replace(context, allowed_field_keys=frozenset(f['field_key'] for f in fields))
    artifact = build_artifact(form, context)
    item = {'id': uuid4(), 'form_id': publication_form_id(form.tenant_id, form.schema_id),
            'form_version': str(form.version_number), 'code_field': 'box_id', 'position_field': 'position',
            'max_accuracy_m': 10, 'central_actor_id': 123, 'private': 'never-export'}
    return item, artifact


class DeliveryPacketJourney(unittest.TestCase):
    def test_manual_values_are_minimal_deterministic_and_do_not_prefill_observations(self):
        item, artifact = brief_inputs()
        packet, digest = make_packet(item, artifact, 'BOX-1', 'work_ref')
        self.assertEqual(packet['entry_values'], {'box_id': 'BOX-1', 'work_ref': str(item['id'])})
        self.assertEqual(packet['entry_method'], 'manual')
        self.assertNotIn('position', packet['entry_values'])
        self.assertNotIn('central_actor_id', packet)
        self.assertNotIn('never-export', json.dumps(packet))
        self.assertEqual((packet, digest), make_packet(item, artifact, 'BOX-1', 'work_ref'))
        encoded = json.dumps(packet, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
        self.assertEqual(hashlib.sha256(encoded).hexdigest(), digest)

    def test_wrong_form_mapping_invalid_code_and_uncertain_accuracy_are_refused(self):
        item, artifact = brief_inputs()
        for change in ({'form_id': 'other'}, {'form_version': '99'}, {'code_field': 'private'},
                       {'max_accuracy_m': float('nan')}, {'max_accuracy_m': True}):
            with self.assertRaises(ValueError):
                make_packet(item | change, artifact, 'BOX-1', 'work_ref')
        for code in ('', ' ', 'x' * 256):
            with self.assertRaises(ValueError):
                make_packet(item, artifact, code, 'work_ref')
        with self.assertRaises(ValueError):
            make_packet(item, artifact, 'BOX-1', 'box_id')

    def test_delivery_body_cannot_choose_packet_or_source_authority(self):
        body = {'idempotency_key': str(uuid4())}
        self.assertIsNotNone(DeliveryRequest(**body).idempotency_key)
        for extra in ({'entry_values': {}}, {'form_id': 'other'}, {'central_actor_id': 123},
                      {'tenant_id': str(uuid4())}, {'bearer_token': 'caller'}):
            with self.assertRaises(ValueError):
                DeliveryRequest(**(body | extra))


class CollectorFormGrantJourney(unittest.IsolatedAsyncioTestCase):
    async def test_only_open_exact_form_and_explicit_live_app_user_grant_pass(self):
        item, artifact = brief_inputs()
        for change, expected in (({}, True), ({'state': 'closed'}, False), ({'version': '9'}, False),
                ({'actors': []}, False), ({'actors': [{'id': 123, 'type': 'user'}]}, False),
                ({'actors': [{'id': 123, 'type': 'field_key', 'deletedAt': '2026-11-12'}]}, False)):
            def handler(request):
                if request.url.path.endswith('/assignments/app-user'):
                    return httpx.Response(200, json=change.get('actors', [{'id': 123, 'type': 'field_key'}]))
                return httpx.Response(200, json={'xmlFormId': item['form_id'], 'version': change.get('version', '1'),
                    'state': change.get('state', 'open'), 'publishedAt': '2026-11-12T00:00:00Z'})
            async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
                self.assertEqual(await adapter.collector_form_access(123, artifact), expected)

    async def test_malformed_or_oversized_access_metadata_is_not_authority(self):
        _, artifact = brief_inputs()
        for content in (b'not json', b'{}', b'x' * 1048577):
            def handler(request):
                return httpx.Response(200, content=content)
            async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
                with self.assertRaises(CentralError):
                    await adapter.collector_form_access(123, artifact)
