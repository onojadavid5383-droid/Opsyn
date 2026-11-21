"""Real disposable Central API/OpenRosa journey; no Android-client claim.

Reads ignored local credentials, never prints tokens/passwords or response bodies.
Only operates on the explicitly loopback-bound pilot Compose project.
"""
from __future__ import annotations

import asyncio
import base64
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import ssl
import subprocess
import sys
import time
from uuid import uuid4
import xml.etree.ElementTree as ET

import httpx

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'backend'))
PRIVATE = ROOT / '.if-tools/central-pilot'
COMPOSE = ['docker', 'compose', '--env-file', str(PRIVATE / '.env'), '-f',
           str(Path(__file__).with_name('compose.yml'))]
ORIGIN = 'https://localhost:8443'


def check(response: httpx.Response, statuses=(200, 201)) -> httpx.Response:
    if response.status_code not in statuses:
        raise RuntimeError(f'Pilot HTTP assertion failed: status {response.status_code}; response body withheld.')
    return response


def cli(*args: str, password: str | None = None) -> None:
    result = subprocess.run(COMPOSE + ['exec', '-T', 'api', 'node', 'lib/bin/cli.js', *args],
                            input=password + '\n' if password else None, capture_output=True,
                            text=True, encoding='utf-8', errors='replace', check=False, timeout=60)
    if result.returncode:
        raise RuntimeError('Pilot account bootstrap failed; CLI output withheld to protect credentials.')


async def run() -> None:
    from app.modules.field_collection.artifact import build_artifact, validate_with_odk
    from app.modules.field_collection.central import CentralAdapter, CentralConfig
    from app.modules.field_collection.compiler import ExportContext, PublishedForm

    values = json.loads((PRIVATE / 'credentials.json').read_text(encoding='utf-8'))
    ca = PRIVATE / 'root.crt'
    tls = ssl.create_default_context(cafile=str(ca))
    evidence = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-3'
    evidence.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(base_url=ORIGIN, verify=tls, trust_env=False, timeout=45) as admin:
        ready = False
        for _ in range(30):
            try:
                # Current Central requires authentication here. A real auth denial
                # proves readiness; it does not prove any publication permission.
                ready = (await admin.get('/v1/projects')).status_code in (200, 401, 403)
            except httpx.HTTPError:
                pass
            if ready:
                break
            await asyncio.sleep(2)
        if not ready:
            raise RuntimeError('Central API did not become ready in the isolated pilot.')
        login = await admin.post('/v1/sessions', json={'email': values['email'], 'password': values['password']})
        if login.status_code != 200:
            cli('-u', values['email'], 'user-create', password=values['password'])
            cli('-u', values['email'], 'user-promote')
            login = check(await admin.post('/v1/sessions', json={'email': values['email'], 'password': values['password']}))
        admin.headers['Authorization'] = 'Bearer ' + check(login).json()['token']
        run_id = uuid4().hex
        project = check(await admin.post('/v1/projects', json={'name': 'IF pilot ' + run_id})).json()['id']
        other_project = check(await admin.post('/v1/projects', json={'name': 'IF denied ' + run_id})).json()['id']
        publisher_password = uuid4().hex + uuid4().hex
        publisher_email = 'publisher-' + run_id + '@example.invalid'
        publisher = check(await admin.post('/v1/users', json={
            'email': publisher_email, 'password': publisher_password,
        })).json()['id']
        check(await admin.post(f'/v1/projects/{project}/assignments/manager/{publisher}'))
        publisher_token = check(await admin.post('/v1/sessions', json={
            'email': publisher_email, 'password': publisher_password,
        })).json()['token']

        source = ROOT / 'backend/tests/fixtures/field_collection/published_installation.json'
        form = PublishedForm(**json.loads(source.read_text(encoding='utf-8')))
        scope = ExportContext(form.tenant_id, frozenset(f['field_key'] for f in form.field_snapshot), 'local-pilot-v1')
        artifact = build_artifact(form, scope)
        validation = validate_with_odk(
            artifact, java_path=ROOT / '.if-tools/python/jdk4py/java-runtime/bin/java.exe',
            jar_path=ROOT / '.if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar',
            expected_jar_sha256='92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3',
        )
        settings = CentralConfig(ORIGIN, project, form.tenant_id, publisher_token,
                                 frozenset({ORIGIN}), tls_ca_file=ca)
        async with CentralAdapter(settings) as adapter:
            first = await adapter.ensure_published(artifact, validation)
            again = await adapter.ensure_published(artifact, validation)
        assert not first.reused and again.reused
        form_id = first.xml_form_id
        published_forms = check(await admin.get(f'/v1/projects/{project}/forms')).json()
        assert len(published_forms) == 1
        denied = await admin.get(f'/v1/projects/{other_project}', headers={'Authorization': 'Bearer ' + publisher_token})
        assert denied.status_code in (401, 403, 404)
        collector = check(await admin.post(f'/v1/projects/{project}/app-users', json={'displayName': 'IF collector'})).json()
        collector_base = f'/v1/key/{collector["token"]}/projects/{project}'
        async with httpx.AsyncClient(base_url=ORIGIN, verify=tls, trust_env=False, timeout=45,
                                     headers={'X-OpenRosa-Version': '1.0'}) as client:
            before = check(await client.get(collector_base + '/formList'))
            assert form_id not in before.text
            check(await admin.post(f'/v1/projects/{project}/forms/{form_id}/assignments/app-user/{collector["id"]}'))
            async with CentralAdapter(settings) as authority:
                assert await authority.collector_active(collector['id'])
            listing = check(await client.get(collector_base + '/formList'))
            assert form_id in listing.text
            downloaded = check(await client.get(collector_base + f'/forms/{form_id}.xml'))
            assert hashlib.sha256(downloaded.content).digest() == hashlib.sha256(artifact.xml).digest()

            # Store a synthetic completed instance locally without making a network request.
            instance = ET.fromstring(artifact.xml).find('{http://www.w3.org/1999/xhtml}head/{http://www.w3.org/2002/xforms}model/{http://www.w3.org/2002/xforms}instance')[0]
            answers = {'box_id': 'PILOT-BOX-001', 'outputs': '8', 'loss': '0.4',
                       'installed_on': '2026-11-11', 'position': '6.45 3.4 0 5',
                       'photo': 'photo.png', 'condition': 'good', 'tests': 'power continuity', 'report': 'report.txt'}
            for key, value in answers.items():
                instance.find(key).text = value
            instance_id = 'uuid:' + str(uuid4())
            instance.find('meta/instanceID').text = instance_id
            queued_xml = ET.tostring(instance, encoding='utf-8', xml_declaration=True)
            queue = PRIVATE / 'queued-submission.xml'
            queue.write_bytes(queued_xml)
            check(await client.head(collector_base + '/submission'), (204,))
            photo = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j4xkAAAAASUVORK5CYII=')
            files = {'xml_submission_file': ('submission.xml', queue.read_bytes(), 'text/xml'),
                     'photo.png': ('photo.png', photo, 'image/png'),
                     'report.txt': ('report.txt', b'Synthetic continuity test passed.', 'text/plain')}
            received = check(await client.post(collector_base + '/submission', files=files), (201, 202))
            assert 'OpenRosaResponse' in received.text
            repeated = check(await client.post(collector_base + '/submission', files=files), (201, 202))
            assert 'OpenRosaResponse' in repeated.text
            submissions = check(await admin.get(f'/v1/projects/{project}/forms/{form_id}/submissions')).json()
            assert len(submissions) == 1
            assert submissions[0]['instanceId'] == instance_id
            attachments = check(await admin.get(f'/v1/projects/{project}/forms/{form_id}/submissions/{instance_id}/attachments')).json()
            assert {a['name'] for a in attachments} == {'photo.png', 'report.txt'}
            assert all(a['exists'] for a in attachments)
            stored = check(await admin.get(f'/v1/projects/{project}/forms/{form_id}/submissions/{instance_id}.xml'))
            assert ET.fromstring(stored.content).find('box_id').text == answers['box_id']
            for name, expected in [('photo.png', photo), ('report.txt', b'Synthetic continuity test passed.')]:
                content = check(await admin.get(f'/v1/projects/{project}/forms/{form_id}/submissions/{instance_id}/attachments/{name}'))
                assert hashlib.sha256(content.content).digest() == hashlib.sha256(expected).digest()
            # Revocation must stop this token. Do not save the token or raw URLs in evidence.
            check(await admin.delete('/v1/sessions/' + collector['token']))
            revoked = await client.get(collector_base + '/formList')
            assert revoked.status_code in (401, 403, 404)
            async with CentralAdapter(settings) as authority:
                assert not await authority.collector_active(collector['id'])
        summary = {'provider': 'ODK Central v2026.3.1 API-only pilot', 'project_id': project,
                   'publication': asdict(first), 'replay_reused': again.reused,
                   'scoped_publisher_denied_other_project': True, 'unassigned_collector_form_hidden': True,
                   'downloaded_xml_exact': True, 'offline_queue_then_openrosa_upload': True,
                   'published_form_count_after_replay': len(published_forms),
                   'duplicate_upload_submission_count': len(submissions), 'complete_attachment_count': len(attachments),
                   'stored_answers_and_attachment_hashes_match': True,
                   'revoked_collector_denied': True, 'android_or_kobocollect_tested': False,
                   'collector_authority_adapter_checked_active_and_revoked': True,
                   'opsyn_inventory_modified': False}
        (evidence / 'central-api-pilot.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        print(json.dumps(summary, indent=2))
        # End transient sessions; the test data remains in isolated pilot volumes.
        check(await admin.delete('/v1/sessions/' + publisher_token))
        check(await admin.delete('/v1/sessions/current'))


if __name__ == '__main__':
    started = time.monotonic()
    asyncio.run(run())
    print(f'Local Central API/OpenRosa pilot passed in {time.monotonic() - started:.1f}s.')
