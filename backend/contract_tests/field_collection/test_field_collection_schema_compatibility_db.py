"""Shared-host startup must explicitly accept reviewed schema, refuse future heads."""
import os
import unittest

from sqlalchemy import text

from app.modules.field_collection.startup import InstallationError
from test_field_collection_api_db import PREFIX
from test_field_collection_application_db import SharedHost
from test_field_collection_publication_db import PublicationFixture
from test_field_collection_startup_db import ManagedHarness, protocol_lifespan

# The reviewed shared head this journey proves; raise it only with a fresh compatibility run.
# IF-4B.26 harnesses run at if_collection_0003 and name it explicitly; the default stays the IF-4B.24 head.
HEAD = os.environ.get('IF_REVIEWED_HEAD', '0134')


class SchemaCompatibilityJourney(SharedHost, ManagedHarness, PublicationFixture, unittest.IsolatedAsyncioTestCase):
    async def test_actual_reviewed_head_host_starts_without_provider_io_and_keeps_assignments_scoped(self):
        self.assertEqual(await self.db.scalar(text('SELECT version_num FROM alembic_version')),HEAD)
        await self.actual_host()
        calls=self.provider_calls
        async with protocol_lifespan(self.app):
            self.assertTrue(self.control.ready)
            response=await self.http.get(PREFIX+'/profiles',headers=self.headers())
            self.assertEqual(response.status_code,200,response.text)
            self.assertNotIn(self.profile.config.bearer_token,response.text)
            self.assertEqual(self.provider_calls,calls)
        self.closed()
        self.assertFalse(self.control.ready)

    async def test_unknown_future_stamp_is_refused_without_repair_or_provider_call(self):
        await self.actual_host()
        calls=self.provider_calls
        await self.owner("UPDATE public.alembic_version SET version_num='9999_unreviewed'")
        try:
            with self.assertRaises(InstallationError):
                async with protocol_lifespan(self.app):
                    self.fail('Unreviewed schema started')
            self.assertFalse(self.control.ready)
            self.closed()
            self.assertEqual(await self.db.scalar(text('SELECT version_num FROM alembic_version')),'9999_unreviewed')
            self.assertEqual(self.provider_calls,calls)
        finally:
            await self.owner("UPDATE public.alembic_version SET version_num='"+HEAD+"'")
