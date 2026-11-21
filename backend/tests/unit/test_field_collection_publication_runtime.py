"""An export scope and validator pin cannot be supplied as publication request data."""
from dataclasses import replace
from pathlib import Path
import unittest
from uuid import uuid4

from fastapi import HTTPException

from app.modules.field_collection.api_contracts import PreparePublicationRequest
from app.modules.field_collection.publication_runtime import ExportPolicy, PublicationRuntime, ValidatorConfig


class PublicationRuntimeJourney(unittest.TestCase):
    def policy(self):
        return ExportPolicy('approved-policy', uuid4(), uuid4(), uuid4(), frozenset({'box_id', 'position'}), 'review-v1')

    def validator(self):
        return ValidatorConfig(Path('trusted-java'), Path('trusted-validator.jar'), '0' * 64)

    def test_policy_identity_pins_target_version_fields_and_review_reference(self):
        policy = self.policy()
        for changes in ({'connection_id': uuid4()}, {'schema_version_id': uuid4()}, {'tenant_id': uuid4()},
                        {'allowed_field_keys': frozenset({'box_id'})}, {'policy_reference': 'review-v2'}):
            self.assertNotEqual(policy.fingerprint(), replace(policy, **changes).fingerprint())
        runtime = PublicationRuntime((policy,), self.validator())
        self.assertIs(runtime.policy(policy.tenant_id, policy.policy_id), policy)
        with self.assertRaises(HTTPException) as missing:
            runtime.policy(uuid4(), policy.policy_id)
        self.assertEqual(missing.exception.status_code, 404)
        with self.assertRaises(ValueError):
            PublicationRuntime((policy, policy), self.validator())
        with self.assertRaises(ValueError):
            replace(policy, allowed_field_keys={'box_id'})

    def test_prepare_contract_does_not_accept_unreviewed_export_or_validator_settings(self):
        body = {'policy_id': 'approved-policy', 'idempotency_key': str(uuid4())}
        self.assertEqual(PreparePublicationRequest(**body).policy_id, 'approved-policy')
        for extra in ({'allowed_field_keys': ['all']}, {'artifact_xml': '<data/>'}, {'java_path': 'caller'},
                      {'jar_sha256': '0' * 64}, {'validation': True}, {'tenant_id': str(uuid4())}, {'caller_id': str(uuid4())}):
            with self.assertRaises(ValueError):
                PreparePublicationRequest(**(body | extra))

    def test_validator_configuration_requires_bounded_execution_and_explicit_pin(self):
        validator = self.validator()
        for changes in ({'jar_sha256': 'unknown'}, {'timeout_seconds': 0}, {'timeout_seconds': 301},
                        {'timeout_seconds': float('nan')}, {'timeout_seconds': True}, {'java_path': 'caller'}):
            with self.assertRaises(ValueError):
                replace(validator, **changes)
