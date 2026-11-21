"""Approved reference resolution rotates tokens without changing connection scope."""
import asyncio
from dataclasses import replace
import unittest
from uuid import UUID

from fastapi import HTTPException

from app.modules.field_collection.central import CentralError
from app.modules.field_collection.connections import CollectionRuntime
from app.modules.field_collection.startup_config import ProfileSpec, StartupConfig
from tests.unit.test_field_collection_connections import profile


class Rows:
    def __init__(self, row):
        self.row = row
    def mappings(self):
        return self
    def first(self):
        return self.row


class ConnectionDB:
    def __init__(self):
        self.row = {'profile_id': 'central', 'base_url': 'https://central.test', 'project_id': 7, 'active': True}
    async def execute(self, *args):
        return Rows(dict(self.row) if self.row is not None else None)


class CredentialRotationJourney(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.profile = profile()
        self.db = ConnectionDB()
        self.token = 'current-synthetic-token'
        self.created = []
        self.resolved = []
        self.connection_id = UUID('00000000-0000-0000-0000-000000000011')
        async def tokens(item):
            self.resolved.append((item.config.tenant_id, item.profile_id))
            if isinstance(self.token, Exception):
                raise self.token
            return self.token
        self.tokens = tokens
        self.runtime = CollectionRuntime((self.profile,), adapter_factory=self.factory, token_provider=tokens)

    def factory(self, config):
        self.created.append(config)
        return config

    async def adapter(self):
        return await self.runtime.adapter(self.db, self.profile.config.tenant_id, self.connection_id)

    async def test_each_adapter_uses_current_token_and_fixed_scope(self):
        first = await self.adapter()
        self.token = 'rotated-synthetic-token'
        second = await self.adapter()
        self.assertTrue(first.bearer_token != second.bearer_token, 'New adapter reused stale startup token')
        self.assertTrue(second.bearer_token == self.token, 'Current token was not used')
        self.assertEqual(len(self.resolved), 2)
        for config in self.created:
            self.assertEqual((config.tenant_id, config.base_url, config.project_id, config.connection_id),
                (self.profile.config.tenant_id, 'https://central.test', 7, str(self.connection_id)))

    async def test_missing_invalid_or_failed_secret_never_falls_back(self):
        await self.adapter()
        for value in (None, '', 'bad\nvalue', 'x' * 8193, RuntimeError('synthetic-private-detail')):
            self.token = value
            with self.assertRaises(CentralError) as error:
                await self.adapter()
            self.assertNotIn('synthetic-private-detail', str(error.exception))
            self.assertEqual(len(self.created), 1)
        self.token = 'restored-synthetic-token'
        await self.adapter()
        self.assertEqual(len(self.created), 2)

    async def test_resolution_timeout_and_cancellation_do_not_construct_client(self):
        entered = asyncio.Event()
        async def held(item):
            entered.set()
            await asyncio.Event().wait()
        self.runtime = CollectionRuntime((self.profile,), adapter_factory=self.factory,
                                         token_provider=held, credential_timeout=.02)
        with self.assertRaises(CentralError):
            await self.adapter()
        self.runtime = CollectionRuntime((self.profile,), adapter_factory=self.factory, token_provider=held)
        pending = asyncio.create_task(self.adapter())
        await entered.wait()
        await asyncio.sleep(0)
        pending.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await pending
        self.assertFalse(self.created)

    async def test_deactivation_during_resolution_prevents_client_creation(self):
        entered, release = asyncio.Event(), asyncio.Event()
        async def held(item):
            entered.set()
            await release.wait()
            return self.token
        self.runtime = CollectionRuntime((self.profile,), adapter_factory=self.factory, token_provider=held)
        pending = asyncio.create_task(self.adapter())
        await entered.wait()
        self.db.row['active'] = False
        release.set()
        with self.assertRaises(HTTPException) as error:
            await pending
        self.assertEqual(error.exception.status_code, 409)
        self.assertFalse(self.created)

    async def test_absent_disabled_changed_or_other_tenant_profile_never_resolves_token(self):
        for row in (None, dict(self.db.row, active=False), dict(self.db.row, base_url='https://elsewhere.test'),
                    dict(self.db.row, profile_id='unapproved')):
            self.db.row = row
            with self.assertRaises(HTTPException):
                await self.adapter()
        self.assertFalse(self.resolved)
        self.assertFalse(self.created)

    async def test_configuration_bounds_and_legacy_static_runtime_remain_explicit(self):
        for changes in ({'credential_timeout': True}, {'credential_timeout': float('nan')},
                        {'credential_timeout': 16}, {'token_provider': 'request-chosen'}):
            with self.assertRaises(ValueError):
                CollectionRuntime((self.profile,), **changes)
        spec = ProfileSpec('central', 'Approved', UUID(self.profile.config.tenant_id),
            self.profile.config.base_url, 7, 'approved.token', self.profile.config.allowed_origins)
        cfg = StartupConfig('inbox.database', (spec,))
        with self.assertRaises(ValueError):
            replace(cfg, credential_timeout=float('inf'))
        self.runtime = CollectionRuntime((self.profile,), adapter_factory=self.factory)
        config = await self.adapter()
        self.assertTrue(config.bearer_token == self.profile.config.bearer_token)
        self.assertFalse(self.resolved)
