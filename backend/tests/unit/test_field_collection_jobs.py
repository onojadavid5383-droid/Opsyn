"""Strict job request scope; fixed retry bounds."""
import unittest
from uuid import uuid4

from pydantic import ValidationError

from app.modules.field_collection.api_contracts import DiscoveryJobRequest, DiscoveryJobStepRequest


class JobContractJourney(unittest.TestCase):
    def test_jobs_accept_no_identity_url_cursor_or_lifetime_overrides(self):
        for extra in ({'actor_id': str(uuid4())}, {'url': 'https://other.test'}, {'cursor': 'next'},
                      {'max_attempts': 100}, {'expires_at': '2099-01-01'}, {'token': 'secret'}):
            with self.assertRaises(ValidationError):
                DiscoveryJobRequest(idempotency_key=uuid4(), **extra)

    def test_steps_require_only_a_canonical_lease_uuid(self):
        value = uuid4()
        self.assertEqual(DiscoveryJobStepRequest(lease_token=str(value)).lease_token, value)
        for body in ({}, {'lease_token': 'wrong'}, {'lease_token': str(value), 'actor_id': str(uuid4())}):
            with self.assertRaises(ValidationError):
                DiscoveryJobStepRequest(**body)
