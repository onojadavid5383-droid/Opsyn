"""Operator configuration is inert, explicit, bounded and contains references only."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.modules.field_collection.host_config import build_host_collection, load_operator_config
from app.modules.field_collection.startup import InstallationError


class HostConfigurationJourney(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.storage = tempfile.TemporaryDirectory(prefix='if-host-test-')
        self.path = Path(self.storage.name) / 'operator.json'
        self.token_path = Path(self.storage.name) / 'token'
        self.config = {'format': 1, 'inbox_dsn_ref': 'inbox.database', 'profiles': [{
            'profile_id': 'approved', 'label': 'Approved pilot', 'tenant_id': '00000000-0000-0000-0000-000000000001',
            'origin': 'https://central.test', 'project_id': 7, 'token_ref': 'central.publisher',
            'allowed_origins': ['https://central.test']}], 'secrets': {
                'inbox.database': {'env': 'OPSYN_COLLECTION_SECRET_INBOX'},
                'central.publisher': {'file': str(self.token_path)}}}

    async def asyncTearDown(self):
        self.storage.cleanup()

    def write(self, value=None):
        self.path.write_text(json.dumps(value or self.config), encoding='utf-8')

    async def test_loading_is_inert_and_disabled_host_needs_no_settings(self):
        self.assertIsNone(build_host_collection('', lambda: None))
        self.write()
        controller = build_host_collection(str(self.path), lambda: None)
        self.assertFalse(controller.ready)
        self.assertFalse(self.token_path.exists(), 'Configuration must not provision or read secrets')

    async def test_exact_file_reference_rotates_and_environment_is_allowlisted(self):
        self.write()
        config, secret = load_operator_config(self.path)
        self.assertEqual(config.profiles[0].project_id, 7)
        self.token_path.write_text('first-synthetic-token\n', encoding='utf-8')
        self.assertTrue(await secret('central.publisher') == 'first-synthetic-token')
        self.token_path.write_text('rotated-synthetic-token\n', encoding='utf-8')
        self.assertTrue(await secret('central.publisher') == 'rotated-synthetic-token')
        with patch.dict(os.environ, {'OPSYN_COLLECTION_SECRET_INBOX': 'synthetic-private-dsn'}):
            self.assertTrue(await secret('inbox.database') == 'synthetic-private-dsn')
        with patch.dict(os.environ, {'OPSYN_COLLECTION_SECRET_INBOX': ''}):
            with self.assertRaises(InstallationError):
                await secret('inbox.database')
        with self.assertRaises(KeyError):
            await secret('request-chosen-reference')

    async def test_plaintext_unknown_duplicate_or_cross_scope_settings_are_refused(self):
        changes = []
        for mutate in (lambda v: v.update(bearer_token='synthetic-private-token'),
                       lambda v: v['secrets']['central.publisher'].update(value='synthetic-private-token'),
                       lambda v: v['secrets'].update(unapproved={'env': 'DATABASE_URL'}),
                       lambda v: v['secrets'].update({'central.publisher': {'env': 'SYSTEM_DATABASE_URL'}}),
                       lambda v: v['profiles'][0].update(origin='https://unapproved.test'),
                       lambda v: v.update(format=True)):
            value = copy.deepcopy(self.config)
            mutate(value)
            changes.append(value)
        for value in changes:
            self.write(value)
            with self.assertRaises(InstallationError) as error:
                load_operator_config(self.path)
            self.assertNotIn('synthetic-private-token', str(error.exception))
        self.path.write_text('{"format":1,"format":1}', encoding='utf-8')
        with self.assertRaises(InstallationError):
            load_operator_config(self.path)

    async def test_bounds_missing_files_and_relative_paths_fail_closed(self):
        with self.assertRaises(InstallationError):
            load_operator_config(Path('relative.json'))
        with self.assertRaises(InstallationError):
            load_operator_config(self.path)
        self.path.write_bytes(b' ' * 65537)
        with self.assertRaises(InstallationError):
            load_operator_config(self.path)
        self.write()
        _, secret = load_operator_config(self.path)
        self.token_path.write_bytes(b'x' * 16385)
        with self.assertRaises(ValueError):
            await secret('central.publisher')
        self.config['resources'] = {'credential_timeout': 16}
        self.write()
        with self.assertRaises(InstallationError):
            load_operator_config(self.path)
