"""Trusted startup configuration, private DSNs and structural policy checks."""
from dataclasses import replace
from pathlib import Path
import unittest
from uuid import UUID

from app.modules.field_collection.readiness import POLICY, ReadinessError, _verify_policies
from app.modules.field_collection.startup import InstallationError, ManagedCollection, _dsn
from app.modules.field_collection.startup_config import ProfileSpec, StartupConfig


def profile():
    return ProfileSpec('approved', 'Collection pilot', UUID('00000000-0000-0000-0000-000000000001'),
                       'https://central.test', 7, 'central.publisher', frozenset({'https://central.test'}))


class StartupConfigurationJourney(unittest.TestCase):
    def test_explicit_profiles_and_separate_secret_references_are_required(self):
        cfg = StartupConfig('inbox.database', (profile(),))
        for changes in ({'profiles': ()}, {'profiles': (profile(), profile())},
                        {'inbox_dsn_ref': 'central.publisher'}, {'inbox_dsn_ref': '../secret'},
                        {'profiles': [profile()]}):
            with self.assertRaises(ValueError):
                replace(cfg, **changes)
        for changes in ({'tenant_id': str(profile().tenant_id)}, {'origin': 'http://central.test'},
                        {'project_id': True}, {'token_ref': 'bad\nkey'}, {'tls_ca_file': Path('relative.pem')}):
            with self.assertRaises(ValueError):
                replace(profile(), **changes)

    def test_pool_and_timeout_bounds_reject_unbounded_or_boolean_values(self):
        cfg = StartupConfig('inbox.database', (profile(),))
        for changes in ({'pool_size': 0}, {'pool_size': 11}, {'pool_size': True},
                        {'startup_timeout': float('nan')}, {'startup_timeout': float('inf')},
                        {'connect_timeout': 16}, {'close_timeout': 0}, {'query_timeout': True}):
            with self.assertRaises(ValueError):
                replace(cfg, **changes)

    def test_private_dsn_validation_never_echoes_the_supplied_secret(self):
        secret = 'sensitive-password'
        for value in (f'https://raw:{secret}@db/test', f'postgresql://raw:{secret}@db/',
                      f'postgresql://raw:{secret}@db/test#fragment', 'user=raw password=' + secret, False):
            with self.assertRaises(InstallationError) as error:
                _dsn(value)
            self.assertNotIn(secret, str(error.exception))
        self.assertEqual(_dsn('postgresql://raw:private@db/test'), 'postgresql://raw:private@db/test')

    def test_controller_is_inert_until_explicit_registration_and_startup(self):
        async def secret(key):
            raise AssertionError('Construction must not resolve secrets')
        controller = ManagedCollection(StartupConfig('inbox.database', (profile(),)), lambda: None, secret)
        self.assertFalse(controller.ready)
        for operation in (controller.require_ready, lambda: controller.runtime.profiles(profile().tenant_id)):
            with self.assertRaises(Exception) as error:
                operation()
            self.assertEqual(error.exception.status_code, 503)

    def test_policy_shape_refuses_empty_duplicate_or_permissive_catalogs(self):
        row = {'name': 'connections', 'policy_name': 'tenant_isolation', 'command': '*',
               'permissive': True, 'roles': [0], 'qual': POLICY, 'check_expr': POLICY}
        _verify_policies([row], ('connections',))
        for rows in ([], [row, row], [dict(row, qual='true')], [dict(row, check_expr='true')],
                     [dict(row, roles=[123])], [dict(row, command='r')]):
            with self.assertRaises(ReadinessError):
                _verify_policies(rows, ('connections',))
