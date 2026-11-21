#!/usr/bin/env python3
"""Prepare synthetic real-domain browser assignments and private login/provider data."""
import asyncio
import base64
import io
import json
import os
import re
import secrets
import struct
import sys
import traceback
import xml.etree.ElementTree as ET
import zlib
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from urllib.parse import quote
from uuid import uuid4

ROOT = Path('/if_work')
SOURCE = Path('/workspace-source')
PRIVATE = Path('/workspace-private')
TOOLS = Path('/field-tools')
EVIDENCE = Path('/if-reports/evidence/IF-4B.17')


def png():
    def chunk(kind, value):
        return struct.pack('!I', len(value)) + kind + value + struct.pack('!I', zlib.crc32(kind + value))
    pixels = b''.join(b'\0' + bytes([30, 110, 100]) * 48 for _ in range(32))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!IIBBBBB', 48, 32, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(pixels)) + chunk(b'IEND', b'')


async def seed():
    metadata = json.loads((EVIDENCE / 'backend-source.json').read_text())
    if not re.fullmatch(r'if_workspace_[0-9a-f]{16}', metadata['database']):
        raise RuntimeError('Browser seed requires the recorded disposable workspace database.')
    if (PRIVATE / 'browser-credentials.json').exists():
        raise RuntimeError('Browser fixture already exists; preserve its private credentials.')
    creds = json.loads((TOOLS / 'inbox-test/credentials.json').read_text())
    signing_key = secrets.token_hex(32)
    database = metadata['database']
    app_dsn = 'postgresql+asyncpg://opsyn_app:' + quote(creds['app_password'], safe='') + '@if-db:5432/' + database
    raw_dsn = 'postgresql://if_inbox_raw:' + quote(creds['raw_password'], safe='') + '@if-db:5432/' + database
    os.environ.update(DATABASE_URL=app_dsn, SYSTEM_DATABASE_URL=app_dsn, IF_RAW_DATABASE_URL=raw_dsn,
        ENVIRONMENT='testing', SECRET_KEY=signing_key, FIELD_COLLECTION_CONFIG_FILE='')
    sys.path.insert(0, str(SOURCE))
    import main  # noqa: F401 -- registers actual ORM models without lifespan
    sys.path.insert(1, str(ROOT / 'backend'))
    sys.path.insert(0, str(ROOT / 'backend/tests/unit'))
    sys.path.insert(0, str(ROOT / 'backend/tests/integration'))
    from app.core.database import engine, system_engine
    from app.core.security import hash_password
    from app.modules.field_collection.deployment_bridge import (
        register_position_work_item,
    )
    from app.modules.field_collection.receipts import Attachment
    from scripts import seed_fttx_reference as ref
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from test_field_collection_intake_db import IntakeFixture

    class BrowserFixture(IntakeFixture, IsolatedAsyncioTestCase):
        async def test_fixture(self):
            pass

    passwords = {name: secrets.token_urlsafe(24) for name in ('collector', 'reviewer', 'observer')}
    accounts = {}
    actor_ids = {name: uuid4() for name in passwords}
    owner_dsn = 'postgresql+asyncpg://postgres:' + quote(creds['admin_password'], safe='') + '@if-db:5432/' + database
    owner = create_async_engine(owner_dsn)
    try:
        async with owner.begin() as db:
            for name, level in (('collector', 1), ('reviewer', 4), ('observer', 5)):
                role_id = (await db.execute(text('SELECT id FROM roles WHERE tenant_id=:t AND level=:level ORDER BY id LIMIT 1'),
                    {'t': ref.TENANT_A, 'level': level})).scalar_one()
                suffix = database[-16:] + '.' + actor_ids[name].hex[:6]
                email = 'workspace.' + name + '.' + suffix + '@example.com'
                await db.execute(text('''INSERT INTO users
                    (id,tenant_id,username,email,password_hash,role_id,is_active,is_deleted,created_at,updated_at)
                    VALUES (:i,:t,:n,:e,:p,:r,true,false,clock_timestamp(),clock_timestamp())'''),
                    {'i': actor_ids[name], 't': ref.TENANT_A, 'n': 'workspace.' + name + '.' + suffix,
                     'e': email, 'p': hash_password(passwords[name]), 'r': role_id})
                accounts[name] = {'id': str(actor_ids[name]), 'email': email, 'password': passwords[name]}
                feature = 'asbuilt.capture' if name == 'collector' else 'deployment.update'
                if name != 'observer':
                    await db.execute(text('''INSERT INTO role_feature_overrides (tenant_id,role_id,feature_key,is_granted)
                        VALUES (:t,:r,:feature,true) ON CONFLICT (tenant_id,role_id,feature_key) DO UPDATE SET is_granted=true'''),
                        {'t': ref.TENANT_A, 'r': role_id, 'feature': feature})
    finally:
        await owner.dispose()
    (PRIVATE / ('seed-attempt-' + uuid4().hex[:12] + '.json')).write_text(json.dumps({
        'accounts': accounts, 'secret_key': signing_key, 'status': 'accounts_created'}, indent=2) + '\n')
    entries, profiles = [], []
    authorization_proof = []
    for case in ('acceptance', 'rejection'):
        fixture = BrowserFixture('test_fixture')
        original_new_design = ref.new_design
        async def named_design(db, actor, label, *args, title=case, factory=original_new_design, **kwargs):
            return await factory(db, actor, 'Disposable field pilot: ' + title, *args, **kwargs)
        with patch.object(ref, 'new_design', named_design):
            await fixture.asyncSetUp()
        try:
            fixture.work = await register_position_work_item(fixture.db, fixture.scope, fixture.admin.id,
                fixture.artifact, fixture.central, design_id=fixture.design_id, target_id=fixture.target,
                assigned_user_id=actor_ids['collector'], reviewer_user_id=actor_ids['reviewer'],
                central_actor_id=123, max_accuracy_m=10)
            await fixture.commit_request()
            unassigned = await fixture.configure()
            if unassigned.status_code != 404:
                raise RuntimeError('Unassigned issuer unexpectedly configured browser intake.')
            response = await fixture.configure(actor=actor_ids['reviewer'])
            if response.status_code != 200:
                raise RuntimeError('Actual intake binding failed for the browser fixture.')
            authorization_proof.append({'case':case, 'unassigned_admin_issuer_status':unassigned.status_code,
                'assigned_manager_reviewer_status':response.status_code})
            source = fixture.source
            root = ET.fromstring(source.xml)
            root.find('work_item_ref').text = fixture.work
            names = {attachment.name: f'field-photo-{index + 1}.png' for index, attachment in enumerate(source.attachments)}
            for element in root.iter():
                if element.text in names:
                    element.text = names[element.text]
            attachments = tuple(Attachment(name=names[value.name], content=png(), media_type='image/png') for value in source.attachments)
            source = replace(source, xml=ET.tostring(root, encoding='utf-8'), attachments=attachments)
            entries.append({'case': case, 'work_id': fixture.work, 'design_id': str(fixture.design_id),
                'target_id': str(fixture.target), 'target_code': fixture.asset['asset_code'],
                'connection_id': str(fixture.connection_id), 'project_id': source.project_id if hasattr(source, 'project_id') else fixture.scope.project_id,
                'form_id': fixture.form_id, 'instance_id': source.instance_id, 'revision_id': source.revision_id,
                'metadata': source.metadata, 'xml_b64': base64.b64encode(source.xml).decode(),
                'attachments': [{'name': value.name, 'media_type': value.media_type,
                    'content_b64': base64.b64encode(value.content).decode()} for value in source.attachments],
                'missing_media': [attachments[-1].name] if case == 'acceptance' else [], 'provider_failure': False,
                'original_position': [fixture.asset['x'], fixture.asset['y']]})
            profile = fixture.profile
            profiles.append({'profile_id': profile.profile_id, 'label': 'Disposable ' + case,
                'tenant_id': profile.config.tenant_id, 'origin': profile.config.base_url,
                'project_id': profile.config.project_id, 'token_ref': 'central.publisher',
                'allowed_origins': sorted(profile.config.allowed_origins)})
            await fixture.commit_request()
        finally:
            await fixture.asyncTearDown()
    await engine.dispose()
    if system_engine is not engine:
        await system_engine.dispose()
    (PRIVATE / 'browser-credentials.json').write_text(json.dumps({'accounts': accounts, 'secret_key': signing_key}, indent=2) + '\n')
    (PRIVATE / 'provider-state.json').write_text(json.dumps({'entries': entries}, indent=2) + '\n')
    (PRIVATE / 'raw.dsn').write_text(raw_dsn)
    (PRIVATE / 'provider.token').write_text('synthetic-workspace-provider-token')
    (PRIVATE / 'operator.json').write_text(json.dumps({'format': 1, 'inbox_dsn_ref': 'inbox.database',
        'profiles': profiles, 'secrets': {'inbox.database': {'file': str(PRIVATE / 'raw.dsn')},
            'central.publisher': {'file': str(PRIVATE / 'provider.token')}}}, indent=2) + '\n')
    (EVIDENCE / 'browser-fixture.json').write_text(json.dumps({'database': database,
        'cases': [{key: entry[key] for key in ('case', 'work_id', 'design_id', 'target_code', 'instance_id')} for entry in entries],
        'collector_role_level': 1, 'reviewer_role_level': 4, 'unassigned_observer_role_level': 5,
        'controlled_provider_transport': True, 'original_source_databases_modified': False,
        'credentials_exported': False}, indent=2) + '\n')
    (EVIDENCE / 'browser-fixture-authorization.json').write_text(json.dumps(authorization_proof, indent=2) + '\n')


if __name__ == '__main__':
    buffer = io.StringIO()
    try:
        with redirect_stdout(buffer), redirect_stderr(buffer):
            asyncio.run(seed())
    except Exception:  # noqa: BLE001 -- retain arbitrary seed diagnostics privately without exporting credentials or hashes
        (PRIVATE / ('seed-failure-' + uuid4().hex[:12] + '.txt')).write_text(buffer.getvalue() + traceback.format_exc())
        print('Browser fixture preparation failed; diagnostic retained only in the private pilot directory.')
        raise SystemExit(1) from None
    # Seed helpers log synthetic domain events; keep their raw output private.
    (PRIVATE / 'seed.txt').write_text(buffer.getvalue())
    print('Prepared two synthetic browser assignments and private login/provider fixtures.')
