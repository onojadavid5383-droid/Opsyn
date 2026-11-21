"""Issuance rejects caller-supplied authority and verifies remote bytes read-only."""
import unittest
from uuid import uuid4

import httpx

from app.modules.field_collection.api_contracts import WorkIssuanceRequest
from app.modules.field_collection.central import CentralAdapter, PublicationConflict
from tests.unit.test_field_collection_central import artifact_and_validation, config


class IssuanceContractJourney(unittest.IsolatedAsyncioTestCase):
    def test_request_refuses_unbounded_policy_and_caller_supplied_authority(self):
        values = {key: str(uuid4()) for key in ('idempotency_key', 'connection_id', 'design_id', 'target_id',
                  'schema_version_id', 'assigned_user_id', 'reviewer_user_id')}
        values.update(central_actor_id=123, max_accuracy_m=10, reference_field='work_item_ref')
        self.assertEqual(WorkIssuanceRequest(**values).max_accuracy_m, 10)
        for changes in ({'central_actor_id': True}, {'central_actor_id': '123'}, {'central_actor_id': 0},
                {'max_accuracy_m': float('inf')}, {'max_accuracy_m': float('nan')}, {'max_accuracy_m': -1},
                {'max_accuracy_m': '10'}, {'reference_field': '../work'}, {'bearer_token': 'caller'},
                {'tenant_id': str(uuid4())}, {'artifact_xml': '<data/>'}, {'caller_id': str(uuid4())}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                WorkIssuanceRequest(**(values | changes))

    async def test_remote_preflight_is_read_only_and_checks_exact_published_bytes(self):
        artifact, _ = artifact_and_validation()
        for variant in ('matching', 'missing', 'version', 'xml', 'unpublished'):
            calls = []
            def handler(request):
                calls.append(request.method)
                if request.url.path.endswith('.xml'):
                    return httpx.Response(200, content=artifact.xml if variant != 'xml' else b'changed')
                if variant == 'missing':
                    return httpx.Response(404)
                return httpx.Response(200, json={'version': '2' if variant == 'version' else '1',
                    'publishedAt': None if variant == 'unpublished' else '2026-11-12T00:00:00Z'})
            async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
                if variant == 'matching':
                    await adapter.require_published(artifact)
                else:
                    with self.assertRaises(PublicationConflict):
                        await adapter.require_published(artifact)
            self.assertTrue(calls)
            self.assertEqual(set(calls), {'GET'})
