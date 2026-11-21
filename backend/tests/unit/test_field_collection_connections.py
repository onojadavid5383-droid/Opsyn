"""Operator profiles are bounded, tenant scoped and never serialize credentials."""
from dataclasses import replace
import unittest

from fastapi import HTTPException

from app.modules.field_collection.central import CentralConfig
from app.modules.field_collection.connections import CollectionRuntime, ServerProfile
from app.modules.field_collection.api_contracts import ConnectionRequest, ForwardRequest, TransferRequest


def profile():
    return ServerProfile('central', 'Approved pilot', CentralConfig('https://central.test', 7,
        '00000000-0000-0000-0000-000000000001', 'synthetic-private-token', frozenset({'https://central.test'})))


class ConnectionProfileJourney(unittest.TestCase):
    def test_public_profiles_and_repr_exclude_private_configuration(self):
        item = profile()
        runtime = CollectionRuntime((item,))
        self.assertNotIn('synthetic-private-token', repr(item))
        self.assertNotIn('synthetic-private-token', str(runtime.profiles(item.config.tenant_id)))
        self.assertEqual(runtime.profiles('00000000-0000-0000-0000-000000000099'), [])
        with self.assertRaises(HTTPException):
            runtime.profile('00000000-0000-0000-0000-000000000099', 'central')

    def test_duplicate_invalid_or_prebound_profiles_fail(self):
        item = profile()
        with self.assertRaises(ValueError):
            CollectionRuntime((item, item))
        for changed in ({'profile_id': '../bad'}, {'label': 'bad\nlabel'}, {'config': None},
                        {'config': replace(item.config, connection_id='00000000-0000-0000-0000-000000000011')}):
            with self.subTest(changed=tuple(changed)), self.assertRaises(ValueError):
                replace(item, **changed)

    def test_request_contracts_reject_secret_actor_and_url_injection(self):
        for model, data in ((ConnectionRequest, {'profile_id': 'central', 'bearer_token': 'private'}),
                            (ForwardRequest, {'caller_id': 'someone'}),
                            (ForwardRequest, {'base_url': 'https://elsewhere.test'}),
                            (TransferRequest, {'active': 'false'})):
            with self.subTest(model=model.__name__), self.assertRaises(ValueError):
                model.model_validate(data)

    def test_runtime_registry_is_immutable_and_profile_export_is_detached(self):
        item = profile()
        runtime = CollectionRuntime((item,))
        with self.assertRaises(TypeError):
            runtime._profiles[(item.config.tenant_id, 'other')] = item
        exported = runtime.profiles(item.config.tenant_id)
        exported[0]['project_id'] = 99
        self.assertEqual(runtime.profile(item.config.tenant_id, 'central').config.project_id, 7)
