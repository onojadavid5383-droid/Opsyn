"""Actual owned Alembic upgrade/removal, tenant references and role boundaries.

Configured only by the disposable migration harness; never application startup.
"""
import asyncio
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

import asyncpg
from alembic import command

from app.modules.field_collection import migration_support as migration

ROOT = Path(__file__).resolve().parents[3]
REVISION = 'if_collection_0001'
TENANT = UUID('00000000-0000-0000-0000-000000000001')


class SchemaMigrationJourney(unittest.TestCase):
    configuration = None
    database = None
    owner_args = None
    app_args = None
    raw_args = None

    async def _query(self, sql, *args, role='owner'):
        connection = await asyncpg.connect(**getattr(self, role + '_args'))
        try:
            return [tuple(row) for row in await connection.fetch(sql, *args)]
        finally:
            await connection.close()

    def query(self, sql, *args, role='owner'):
        return asyncio.run(self._query(sql, *args, role=role))

    def stamp(self):
        return self.query('SELECT version_num FROM alembic_version')[0][0]

    def public_signature(self):
        constraints = self.query('''SELECT c.relname,k.conname,pg_get_constraintdef(k.oid)
            FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' ORDER BY 1,2''')
        tables = self.query("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename<>'alembic_version' ORDER BY 1")
        counts = [(name, self.query('SELECT count(*) FROM public.' + '"' + name.replace('"', '""') + '"')[0][0])
                  for (name,) in tables]
        return hashlib.sha256(json.dumps({'constraints': constraints, 'counts': counts}).encode()).hexdigest()

    def test_01_empty_round_trip_preserves_existing_public_schema_and_data(self):
        self.assertEqual(self.stamp(), '0129')
        before = self.public_signature()
        command.upgrade(self.configuration, REVISION)

        self.assertEqual(self.stamp(), REVISION)
        rows = self.query('''SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity FROM pg_class c
            JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='fc_inbox' AND c.relkind='r' ''')
        self.assertEqual(len(rows), 21)
        self.assertTrue(all(enabled and forced for _, enabled, forced in rows))
        command.downgrade(self.configuration, '0129')
        self.assertEqual(self.stamp(), '0129')
        self.assertEqual(self.query("SELECT to_regnamespace('fc_inbox') IS NULL")[0][0], True)
        self.assertEqual(self.public_signature(), before)
        command.upgrade(self.configuration, REVISION)
        self.assertEqual(self.stamp(), REVISION)

    def test_02_existing_namespace_and_mid_upgrade_failure_leave_no_partial_installation(self):
        command.downgrade(self.configuration, '0129')
        before = self.public_signature()
        self.query('CREATE SCHEMA fc_inbox')
        self.query('CREATE TABLE fc_inbox.migration_sentinel (value integer NOT NULL)')
        self.query('INSERT INTO fc_inbox.migration_sentinel VALUES (17)')
        with self.assertRaisesRegex(RuntimeError, 'Existing fc_inbox'):
            command.upgrade(self.configuration, REVISION)
        self.assertEqual(self.query('SELECT value FROM fc_inbox.migration_sentinel'), [(17,)])
        self.assertEqual(self.stamp(), '0129')
        # Remove only our known synthetic sentinel, no CASCADE or foreign data.
        self.query('DROP TABLE fc_inbox.migration_sentinel')
        self.query('DROP SCHEMA fc_inbox RESTRICT')
        original = migration._execute
        def fail(bind, statement, values=None):
            if 'CREATE TABLE fc_inbox.work_items' in statement:
                raise RuntimeError('Synthetic mid-upgrade failure')
            return original(bind, statement, values)
        with patch.object(migration, '_execute', fail), self.assertRaisesRegex(RuntimeError, 'Synthetic mid-upgrade'):
            command.upgrade(self.configuration, REVISION)
        self.assertEqual(self.stamp(), '0129')
        self.assertEqual(self.query("SELECT to_regnamespace('fc_inbox') IS NULL")[0][0], True)
        self.assertEqual(self.public_signature(), before)
        command.upgrade(self.configuration, REVISION)

    def test_03_cross_tenant_actor_fk_and_rls(self):
        foreign_tenant, foreign_actor, connection_id = uuid4(), uuid4(), uuid4()
        actor = self.query('SELECT id FROM users WHERE tenant_id=$1 LIMIT 1', TENANT)[0][0]
        self.query('INSERT INTO tenants (id,name,slug) VALUES ($1,$2,$3)', foreign_tenant,
                   'Migration synthetic tenant', 'if-migration-' + foreign_tenant.hex)
        self.query('''INSERT INTO users
            (id,tenant_id,username,email,password_hash,role_id,is_active,is_deleted,created_at,updated_at)
            SELECT $1,$2,$3,$4,password_hash,role_id,true,false,clock_timestamp(),clock_timestamp()
            FROM users WHERE id=$5''', foreign_actor, foreign_tenant, 'migration-' + foreign_actor.hex,
                   foreign_actor.hex + '@example.test', actor)
        async def attempt():
            app = await asyncpg.connect(**self.app_args)
            outer = app.transaction()
            await outer.start()
            try:
                await app.execute("SELECT set_config('app.tenant_id',$1,true)", str(TENANT))
                with self.assertRaises(asyncpg.ForeignKeyViolationError):
                    async with app.transaction():
                        await app.execute('''INSERT INTO fc_inbox.connections
                            (id,tenant_id,profile_id,base_url,project_id,created_by)
                            VALUES ($1,$2,$3,'https://central.test',7,$4)''',
                            connection_id, TENANT, 'if-fk-' + connection_id.hex, foreign_actor)
                await app.execute('''INSERT INTO fc_inbox.connections
                    (id,tenant_id,profile_id,base_url,project_id,created_by)
                    VALUES ($1,$2,$3,'https://central.test',7,$4)''',
                    connection_id, TENANT, 'if-fk-' + connection_id.hex, actor)
                await app.execute("SELECT set_config('app.tenant_id',$1,true)", str(foreign_tenant))
                self.assertEqual(await app.fetchval('SELECT count(*) FROM fc_inbox.connections WHERE id=$1', connection_id), 0)
                await app.execute("SELECT set_config('app.tenant_id','',true)")
                self.assertEqual(await app.fetchval('SELECT count(*) FROM fc_inbox.connections'), 0)
            finally:
                await outer.rollback()
                await app.close()
        try:
            asyncio.run(attempt())
        finally:
            self.query('DELETE FROM users WHERE id=$1', foreign_actor)
            self.query('DELETE FROM tenants WHERE id=$1', foreign_tenant)

    def test_04_nonempty_evidence_namespace_refuses_downgrade(self):
        connection_id = uuid4()
        actor = self.query('SELECT id FROM users WHERE tenant_id=$1 LIMIT 1', TENANT)[0][0]
        self.query('''INSERT INTO fc_inbox.connections
            (id,tenant_id,profile_id,base_url,project_id,created_by)
            VALUES ($1,$2,$3,'https://central.test',7,$4)''', connection_id, TENANT,
                   'migration-' + connection_id.hex, actor)
        try:
            with self.assertRaisesRegex(RuntimeError, 'evidence remains'):
                command.downgrade(self.configuration, '0129')
            self.assertEqual(self.stamp(), REVISION)
            self.assertEqual(self.query('SELECT id FROM fc_inbox.connections WHERE id=$1', connection_id), [(connection_id,)])
            self.assertTrue(self.query("SELECT to_regprocedure('fc_inbox.guard_receipt_review()') IS NOT NULL")[0][0])
        finally:
            self.query('DELETE FROM fc_inbox.connections WHERE id=$1', connection_id)

    def test_05_distinct_role_grants_preserve_immutable_evidence_and_events(self):
        for role in ('app', 'raw'):
            flags = self.query('SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user', role=role)[0]
            self.assertEqual(flags, (False, False))
        self.assertNotEqual(self.app_args['user'], self.raw_args['user'])
        async def denied(sql, role):
            connection = await asyncpg.connect(**getattr(self, role + '_args'))
            try:
                with self.assertRaises(asyncpg.InsufficientPrivilegeError):
                    await connection.execute(sql)
            finally:
                await connection.close()
        for sql in ('INSERT INTO fc_inbox.receipts (id) VALUES (gen_random_uuid())',
                    'UPDATE fc_inbox.receipts SET original_xml=original_xml WHERE false',
                    'DELETE FROM fc_inbox.discovery_job_events WHERE false',
                    'UPDATE fc_inbox.discovery_jobs SET expires_at=clock_timestamp() WHERE false'):
            asyncio.run(denied(sql, 'app'))
        for sql in ('SELECT count(*) FROM public.users', 'SELECT count(*) FROM fc_inbox.work_items',
                    'UPDATE fc_inbox.connections SET active=false WHERE false'):
            asyncio.run(denied(sql, 'raw'))

    def test_06_unsafe_role_configuration_rolls_back_entire_upgrade(self):
        command.downgrade(self.configuration, '0129')
        configured = self.configuration.attributes['field_collection_roles']
        self.configuration.attributes['field_collection_roles'] = {'application': 'postgres', 'inbox': self.raw_args['user']}
        try:
            with self.assertRaisesRegex(ValueError, 'restricted non-owner'):
                command.upgrade(self.configuration, REVISION)
            self.assertEqual(self.stamp(), '0129')
            self.assertTrue(self.query("SELECT to_regnamespace('fc_inbox') IS NULL")[0][0])
        finally:
            self.configuration.attributes['field_collection_roles'] = configured
        command.upgrade(self.configuration, REVISION)

    def test_07_existing_legacy_source_marker_refuses_installation(self):
        command.downgrade(self.configuration, '0129')
        design = self.query('SELECT id FROM designs WHERE tenant_id=$1 LIMIT 1', TENANT)[0][0]
        actor = self.query('SELECT id FROM users WHERE tenant_id=$1 LIMIT 1', TENANT)[0][0]
        target = self.query('SELECT id FROM net_assets WHERE tenant_id=$1 LIMIT 1', TENANT)[0][0]
        package, submission = uuid4(), uuid4()
        try:
            self.query('''INSERT INTO deployments (id,tenant_id,design_id,package_number,package_seq)
                VALUES ($1,$2,$3,$4,1)''', package, TENANT, design, 'IF-MIG-' + package.hex.upper())
            self.query('''INSERT INTO field_submissions
                (id,tenant_id,deployment_id,design_id,kind,target_kind,target_id,payload,client_op_id,submitted_by)
                VALUES ($1,$2,$3,$4,'ASSET_POSITION','asset',$5,'{}'::jsonb,$6,$7)''',
                submission, TENANT, package, design, target, 'if:legacy-' + submission.hex, actor)
            with self.assertRaisesRegex(RuntimeError, 'Legacy if:'):
                command.upgrade(self.configuration, REVISION)
            self.assertEqual(self.stamp(), '0129')
            self.assertTrue(self.query("SELECT to_regnamespace('fc_inbox') IS NULL")[0][0])
            self.assertEqual(self.query('SELECT id FROM field_submissions WHERE id=$1', submission), [(submission,)])
        finally:
            self.query('DELETE FROM field_submissions WHERE id=$1', submission)
            self.query('DELETE FROM deployments WHERE id=$1', package)
        command.upgrade(self.configuration, REVISION)
