"""Real isolated PostgreSQL/RLS evidence tests; no application-wide pytest boot."""
import asyncio
from dataclasses import replace
import os
import unittest
from uuid import UUID, uuid4

import asyncpg

from app.modules.field_collection.inbox import ReceiptInbox
from app.modules.field_collection.artifact import build_artifact
from app.modules.field_collection.receipts import Attachment, ReceiptError
from test_field_collection_artifact import publication
from test_field_collection_receipts import INSTANCE, receipt_inputs


@unittest.skipUnless(os.environ.get('IF_INBOX_APP_DSN'), 'Run verify_inbox.py with the isolated PostGIS test database.')
class InboxDatabaseJourney(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.pool = await asyncpg.create_pool(os.environ['IF_INBOX_APP_DSN'], min_size=1, max_size=8)
        self.inbox = ReceiptInbox(self.pool)
        self.artifact, self.scope, self.source = receipt_inputs()
        self.scope = replace(self.scope, connection_id=str(uuid4()))
        await self.inbox.register_publication(self.scope, self.artifact)

    async def asyncTearDown(self):
        await self.pool.close()

    async def query(self, sql, *args, tenant=None):
        async with self.pool.acquire() as connection, connection.transaction():
            await connection.execute("SELECT set_config('app.tenant_id',$1,true)", tenant or self.scope.tenant_id)
            return await connection.fetch(sql, *args)

    async def test_complete_receipt_replay_is_durable_and_not_accepted(self):
        result = await self.inbox.capture(self.scope, self.artifact, self.source)
        repeated = await self.inbox.capture(self.scope, self.artifact, self.source)
        self.assertEqual(result.receipt_id, repeated.receipt_id)
        self.assertEqual(result.observation_id, repeated.observation_id)
        self.assertTrue(repeated.duplicate)
        self.assertEqual(result.status, 'RECEIVED')
        rows = await self.query('SELECT * FROM fc_inbox.receipts WHERE id=$1', UUID(result.receipt_id))
        self.assertEqual(bytes(rows[0]['original_xml']), self.source.xml)
        media = await self.query('SELECT * FROM fc_inbox.media WHERE observation_id=$1', UUID(result.observation_id))
        self.assertEqual(len(media), 2)
        self.assertEqual({bytes(item['content']) for item in media}, {b'photo', b'report'})

    async def test_pending_media_can_complete_without_erasing_missing_observation(self):
        pending = replace(self.source, attachments=(Attachment('photo.png', None),))
        first = await self.inbox.capture(self.scope, self.artifact, pending)
        self.assertEqual(first.status, 'PENDING_MEDIA')
        completed = await self.inbox.capture(self.scope, self.artifact, self.source)
        self.assertEqual(completed.status, 'RECEIVED')
        self.assertEqual(first.receipt_id, completed.receipt_id)
        observations = await self.query('SELECT id FROM fc_inbox.observations WHERE receipt_id=$1', UUID(first.receipt_id))
        self.assertEqual(len(observations), 2)
        missing = await self.query('SELECT content FROM fc_inbox.media WHERE observation_id=$1', UUID(first.observation_id))
        self.assertTrue(all(item['content'] is None for item in missing))
        retried_old = await self.inbox.capture(self.scope, self.artifact, pending)
        self.assertEqual(retried_old.status, 'RECEIVED')

    async def test_conflicting_xml_and_media_are_retained_without_overwrite(self):
        for source in (replace(self.source, xml=self.source.xml.replace(b'BOX-1', b'BOX-2')),
                       replace(self.source, attachments=(Attachment('photo.png', b'different'), self.source.attachments[1]))):
            scope = replace(self.scope, connection_id=str(uuid4()))
            await self.inbox.register_publication(scope, self.artifact)
            first = await self.inbox.capture(scope, self.artifact, self.source)
            conflict = await self.inbox.capture(scope, self.artifact, source)
            self.assertEqual(conflict.receipt_id, first.receipt_id)
            self.assertEqual(conflict.status, 'CONFLICT')
            original = await self.query('SELECT original_xml FROM fc_inbox.receipts WHERE id=$1', UUID(first.receipt_id))
            self.assertEqual(bytes(original[0]['original_xml']), self.source.xml)
            observed = await self.query('SELECT raw_xml FROM fc_inbox.observations WHERE id=$1', UUID(conflict.observation_id))
            self.assertEqual(bytes(observed[0]['raw_xml']), source.xml)
            observed_media = await self.query('SELECT content FROM fc_inbox.media WHERE observation_id=$1', UUID(conflict.observation_id))
            self.assertEqual({bytes(item['content']) for item in observed_media}, {item.content for item in source.attachments})
            repeat = await self.inbox.capture(scope, self.artifact, self.source)
            self.assertEqual(repeat.status, 'CONFLICT')

    async def test_concurrent_replay_has_one_receipt_and_one_observation(self):
        results = await asyncio.gather(*[self.inbox.capture(self.scope, self.artifact, self.source) for _ in range(8)])
        self.assertEqual(len({r.receipt_id for r in results}), 1)
        self.assertEqual(len({r.observation_id for r in results}), 1)
        self.assertEqual(sum(not r.duplicate for r in results), 1)

    async def test_interrupted_media_write_rolls_back_and_retry_recovers(self):
        class Interrupted(ReceiptInbox):
            async def _write_media(self, connection, prepared, observation_id):
                await super()._write_media(connection, prepared, observation_id)
                raise RuntimeError('Injected failure after bytes were inserted, before commit')
        with self.assertRaises(RuntimeError):
            await Interrupted(self.pool).capture(self.scope, self.artifact, self.source)
        rows = await self.query('SELECT id FROM fc_inbox.receipts WHERE connection_id=$1', UUID(self.scope.connection_id))
        self.assertEqual(rows, [])
        self.assertEqual((await self.inbox.capture(self.scope, self.artifact, self.source)).status, 'RECEIVED')

    async def test_missing_context_other_tenant_and_cross_tenant_fk_are_denied(self):
        result = await self.inbox.capture(self.scope, self.artifact, self.source)
        other = str(uuid4())
        async with self.pool.acquire() as connection:
            role = await connection.fetchrow('SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user')
            self.assertFalse(role['rolsuper'])
            self.assertFalse(role['rolbypassrls'])
            self.assertEqual(await connection.fetch('SELECT id FROM fc_inbox.receipts'), [])
        self.assertEqual(await self.query('SELECT id FROM fc_inbox.receipts', tenant=other), [])
        with self.assertRaises(asyncpg.ForeignKeyViolationError):
            await self.query('''INSERT INTO fc_inbox.observations
                (id,tenant_id,receipt_id,fingerprint,raw_xml,source_metadata,reported_values,issues)
                VALUES ($1,$2,$3,$4,$5,'{}','{}','{}') RETURNING id''',
                uuid4(), UUID(other), UUID(result.receipt_id), '0' * 64, b'<data/>', tenant=other)

    async def test_evidence_is_append_only_and_no_accepted_status_exists(self):
        result = await self.inbox.capture(self.scope, self.artifact, self.source)
        with self.assertRaises(asyncpg.InsufficientPrivilegeError):
            await self.query('UPDATE fc_inbox.media SET content=$1 WHERE observation_id=$2 RETURNING name', b'changed', UUID(result.observation_id))
        with self.assertRaises(asyncpg.CheckViolationError):
            await self.query("UPDATE fc_inbox.receipts SET status='ACCEPTED' WHERE id=$1 RETURNING id", UUID(result.receipt_id))
        with self.assertRaises(asyncpg.InsufficientPrivilegeError):
            await self.query('DELETE FROM fc_inbox.observations WHERE id=$1 RETURNING id', UUID(result.observation_id))

    async def test_distinct_revision_and_malformed_xml_do_not_overwrite_original(self):
        first = await self.inbox.capture(self.scope, self.artifact, self.source)
        revision = 'uuid:' + str(uuid4())
        changed = replace(self.source, revision_id=revision, xml=self.source.xml.replace(INSTANCE.encode(), revision.encode()))
        later = await self.inbox.capture(self.scope, self.artifact, changed)
        self.assertNotEqual(first.receipt_id, later.receipt_id)
        malformed = replace(changed, revision_id='uuid:' + str(uuid4()), xml=b'invalid XML')
        reviewed = await self.inbox.capture(self.scope, self.artifact, malformed)
        self.assertEqual(reviewed.status, 'REVIEW_REQUIRED')

    async def test_unregistered_or_changed_publication_cannot_receive(self):
        with self.assertRaises(ReceiptError):
            await self.inbox.capture(replace(self.scope, connection_id=str(uuid4())), self.artifact, self.source)
        form, context = publication()
        altered = build_artifact(replace(form, title='Different XML with reused version'), context)
        with self.assertRaises(ReceiptError):
            await self.inbox.register_publication(self.scope, altered)
        self.assertEqual((await self.inbox.capture(self.scope, self.artifact, self.source)).status, 'RECEIVED')


if __name__ == '__main__':
    unittest.main()
