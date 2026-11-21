"""Guard errors are recognized by structured identity, never message text."""
import unittest

from app.modules.field_collection.review_guard import is_receipt_guard_error


class GuardErrorJourney(unittest.TestCase):
    def test_only_exact_structured_guard_identity_matches(self):
        for state, constraint, expected in (
            ('PIF01', 'if_receipt_review_guard', True),
            ('23514', 'if_receipt_review_guard', False),
            ('PIF01', 'different_constraint', False),
        ):
            original = RuntimeError('sensitive database statement')
            original.sqlstate, original.constraint_name = state, constraint
            wrapped = RuntimeError('wrapped')
            wrapped.__cause__ = original
            self.assertEqual(is_receipt_guard_error(wrapped), expected)
        self.assertFalse(is_receipt_guard_error(RuntimeError('PIF01 if_receipt_review_guard')))

    def test_cyclic_exception_chains_terminate(self):
        error = RuntimeError('cycle')
        error.__cause__ = error
        self.assertFalse(is_receipt_guard_error(error))
