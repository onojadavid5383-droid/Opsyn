"""Create a fresh isolated inbox DB; prove receipts, RLS and optional live capture."""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import asdict
import io
import json
import os
from pathlib import Path
import ssl
import sys
import unittest
from urllib.parse import quote
from uuid import UUID, uuid4

import asyncpg
import httpx

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(ROOT / 'backend/tests/unit'))
sys.path.insert(0, str(ROOT / 'backend/tests/integration'))
PRIVATE = ROOT / '.if-tools/inbox-test'
EVIDENCE = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-4A'


async def setup_database() -> str:
    values = json.loads((PRIVATE / 'credentials.json').read_text(encoding='utf-8'))
    database = 'if_inbox_' + uuid4().hex[:16]
    admin_args = dict(host='127.0.0.1', port=55438, user='postgres', password=values['admin_password'])
    admin = await asyncpg.connect(database='postgres', **admin_args)
    try:
        if not await admin.fetchval("SELECT 1 FROM pg_roles WHERE rolname='if_inbox_app'"):
            password = values['app_password'].replace("'", "''")
            await admin.execute(f"CREATE ROLE if_inbox_app LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '{password}'")
        # Identifier is generated from a fixed prefix plus hex, never user input.
        await admin.execute(f'CREATE DATABASE "{database}"')
    finally:
        await admin.close()
    admin = await asyncpg.connect(database=database, **admin_args)
    try:
        await admin.execute((ROOT / 'backend/app/modules/field_collection/inbox_schema.sql').read_text(encoding='utf-8'))
        await admin.execute('''
            GRANT USAGE ON SCHEMA fc_inbox TO if_inbox_app;
            GRANT SELECT,INSERT ON ALL TABLES IN SCHEMA fc_inbox TO if_inbox_app;
            GRANT UPDATE (status,issues,updated_at) ON fc_inbox.receipts TO if_inbox_app;
        ''')
    finally:
        await admin.close()
    (PRIVATE / 'last-run.json').write_text(json.dumps({'database': database}), encoding='utf-8')
    return f'postgresql://if_inbox_app:{quote(values["app_password"], safe="")}@127.0.0.1:55438/{database}'


async def live_capture(dsn: str) -> dict:
    from app.modules.field_collection.artifact import build_artifact
    from app.modules.field_collection.central import CentralAdapter, CentralConfig
    from app.modules.field_collection.inbox import ReceiptInbox
    from app.modules.field_collection.receipts import InboxScope
    from test_field_collection_artifact import publication

    private = ROOT / '.if-tools/central-pilot'
    credentials = json.loads((private / 'credentials.json').read_text(encoding='utf-8'))
    pilot = json.loads((ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-3/central-api-pilot.json').read_text())
    project = pilot['project_id']
    artifact = build_artifact(*publication())
    form_id = pilot['publication']['xml_form_id']
    ca = private / 'root.crt'
    origin = 'https://localhost:8443'
    async with httpx.AsyncClient(base_url=origin, verify=ssl.create_default_context(cafile=str(ca)),
                                 trust_env=False, timeout=30) as admin:
        login = await admin.post('/v1/sessions', json={'email': credentials['email'], 'password': credentials['password']})
        if login.status_code != 200:
            raise RuntimeError('Live capture login failed; body withheld.')
        token = login.json()['token']
        admin.headers['Authorization'] = 'Bearer ' + token
        try:
            response = await admin.get(f'/v1/projects/{project}/forms/{form_id}/submissions')
            if response.status_code != 200 or not response.json():
                raise RuntimeError('Live capture source missing; rerun Central pilot first.')
            instance_id = response.json()[0]['instanceId']
            settings = CentralConfig(origin, project, publication()[0].tenant_id, token, frozenset({origin}), ca)
            async with CentralAdapter(settings) as adapter:
                source = await adapter.capture_submission(artifact, instance_id)
            pool = await asyncpg.create_pool(dsn, min_size=1, max_size=2)
            try:
                scope = InboxScope(settings.tenant_id, str(uuid4()), project)
                inbox = ReceiptInbox(pool)
                await inbox.register_publication(scope, artifact)
                first = await inbox.capture(scope, artifact, source)
                repeated = await inbox.capture(scope, artifact, source)
                assert first.status == 'RECEIVED' and repeated.duplicate
                async with pool.acquire() as connection, connection.transaction():
                    await connection.execute("SELECT set_config('app.tenant_id',$1,true)", scope.tenant_id)
                    saved = await connection.fetchrow('SELECT original_xml FROM fc_inbox.receipts WHERE id=$1', UUID(first.receipt_id))
                    media = await connection.fetch('SELECT content FROM fc_inbox.media WHERE observation_id=$1', UUID(first.observation_id))
                assert bytes(saved['original_xml']) == source.xml
                assert {bytes(row['content']) for row in media} == {item.content for item in source.attachments}
                return {'source': 'real Central version-specific XML and attachment API', 'result': asdict(first),
                        'replay_duplicate': repeated.duplicate, 'xml_bytes_match': True,
                        'attachment_bytes_match': True, 'attachment_count': len(media),
                        'deployment_or_inventory_updated': False}
            finally:
                await pool.close()
        finally:
            await admin.delete('/v1/sessions/current')


async def receipt_rls(enabled: bool) -> None:
    values = json.loads((PRIVATE / 'credentials.json').read_text(encoding='utf-8'))
    database = json.loads((PRIVATE / 'last-run.json').read_text(encoding='utf-8'))['database']
    if not database.startswith('if_inbox_') or len(database) != len('if_inbox_') + 16:
        raise RuntimeError('Refusing policy mutation outside the generated disposable test database.')
    admin = await asyncpg.connect(host='127.0.0.1', port=55438, user='postgres',
                                  password=values['admin_password'], database=database)
    try:
        command = 'ALTER TABLE fc_inbox.receipts ENABLE ROW LEVEL SECURITY' if enabled else 'ALTER TABLE fc_inbox.receipts DISABLE ROW LEVEL SECURITY'
        await admin.execute(command)
        if enabled:
            await admin.execute('ALTER TABLE fc_inbox.receipts FORCE ROW LEVEL SECURITY')
    finally:
        await admin.close()


def prove_rls_negative() -> bool:
    name = 'test_field_collection_inbox_db.InboxDatabaseJourney.test_missing_context_other_tenant_and_cross_tenant_fk_are_denied'
    asyncio.run(receipt_rls(False))
    red_log = io.StringIO()
    try:
        result = unittest.TextTestRunner(stream=red_log, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName(name))
    finally:
        asyncio.run(receipt_rls(True))
    (EVIDENCE / 'rls-red.txt').write_text(red_log.getvalue(), encoding='utf-8')
    if result.wasSuccessful() or not result.failures or result.errors:
        return False
    restored_log = io.StringIO()
    restored = unittest.TextTestRunner(stream=restored_log, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName(name))
    (EVIDENCE / 'rls-restored.txt').write_text(restored_log.getvalue(), encoding='utf-8')
    return restored.wasSuccessful()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live-central', action='store_true')
    args = parser.parse_args()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    dsn = asyncio.run(setup_database())
    os.environ['IF_INBOX_APP_DSN'] = dsn
    suite = unittest.defaultTestLoader.loadTestsFromName('test_field_collection_inbox_db')
    log = io.StringIO()
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    (EVIDENCE / 'database-tests.txt').write_text(log.getvalue(), encoding='utf-8')
    print(log.getvalue())
    if not result.wasSuccessful() or result.skipped:
        return 1
    if not prove_rls_negative():
        print('RLS negative/restored verification did not meet its expected outcome.')
        return 1
    summary = {'database_tests': result.testsRun, 'skipped': len(result.skipped),
               'restricted_role': 'if_inbox_app', 'rls_negative_and_restored': True, 'live_central': None}
    if args.live_central:
        summary['live_central'] = asyncio.run(live_capture(dsn))
    (EVIDENCE / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
