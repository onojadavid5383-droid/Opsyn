"""A box code or submitter alone cannot resolve a shared form to a work item."""
from dataclasses import replace
import unittest

from app.modules.field_collection.api_contracts import CaptureRequest, IntakeBindingRequest
from app.modules.field_collection.intake_values import matches_assignment
from app.modules.field_collection.receipts import prepare_receipt
from tests.unit.test_field_collection_receipts import receipt_inputs


class IntakeAssignmentJourney(unittest.TestCase):
    def prepared(self):
        artifact, scope, source = receipt_inputs()
        prepared = prepare_receipt(artifact, scope, replace(source,
            metadata={'currentVersion': {'submitterId': 123}}))
        return replace(prepared, reported_values={**prepared.reported_values, 'work_ref': 'work-a'})

    def matches(self, prepared, **changes):
        args = dict(actor_id=123, reference_field='work_ref', work_item_id='work-a', code_field='box_id', asset_code='BOX-1')
        return matches_assignment(prepared, **(args | changes))

    def test_exact_reference_collector_and_box_are_required(self):
        prepared = self.prepared()
        self.assertTrue(self.matches(prepared))
        for changed in ({'work_item_id': 'work-b'}, {'actor_id': 124}, {'asset_code': 'BOX-2'}, {'asset_code': None}):
            with self.subTest(changed=changed):
                self.assertFalse(self.matches(prepared, **changed))

    def test_reissued_assignment_accepts_its_predecessor_reference_only_from_its_own_app_user(self):
        # 26C-L: a form filled under the old setup code is sent by the replacement App User but names the old work.
        old = replace(self.prepared(), reported_values={**self.prepared().reported_values, 'work_ref': 'work-old'})
        self.assertFalse(self.matches(old))
        self.assertTrue(self.matches(old, previous_references=('work-old',)))
        for changed in ({'actor_id': 124}, {'asset_code': 'BOX-2'}, {'previous_references': ('work-other',)}):
            with self.subTest(changed=changed):
                self.assertFalse(self.matches(old, **({'previous_references': ('work-old',)} | changed)))
        missing = replace(old, reported_values={'box_id': 'BOX-1'})
        self.assertFalse(self.matches(missing, previous_references=('work-old',)))

    def test_malformed_or_boolean_submitters_fail_closed(self):
        prepared = self.prepared()
        for metadata in ({}, {'currentVersion': []}, {'currentVersion': {'submitterId': True}},
                         {'currentVersion': {'submitterId': '123'}}):
            self.assertFalse(self.matches(replace(prepared, snapshot=replace(prepared.snapshot, metadata=metadata))))

    def test_missing_reference_does_not_fall_back_to_box_or_submitter(self):
        prepared = self.prepared()
        self.assertFalse(self.matches(replace(prepared, reported_values={'box_id': 'BOX-1'})))

    def test_intake_request_identity_and_field_contracts(self):
        self.assertEqual(CaptureRequest(instance_id='uuid:00000000-0000-0000-0000-000000000011').instance_id,
                         'uuid:00000000-0000-0000-0000-000000000011')
        for value in ('invalid', '../../elsewhere', 'uuid:00000000-0000-0000-0000-00000000000A'):
            with self.assertRaises(ValueError):
                CaptureRequest(instance_id=value)
        with self.assertRaises(ValueError):
            CaptureRequest(instance_id='uuid:00000000-0000-0000-0000-000000000011', base_url='https://other.test')
        with self.assertRaises(ValueError):
            IntakeBindingRequest(reference_field='../box_id')
