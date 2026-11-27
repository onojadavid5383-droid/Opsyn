#!/usr/bin/env python3
"""IF-4B.26C-B: real shared HTTP host at if_collection_0004 (verified 26C-A source); only provider transport controlled.

Form grants are real provider state: POST/DELETE on assignments/app-user/{actor} change it; every write is
appended to /workspace-private/provider-writes.json for evidence.

Adds the App User directory: one active collector (123, starting WITHOUT the form grant) and one revoked App User (300).
`python serve_onboarding_browser.py upgrade` upgrades the fixture DB 0130 -> if_collection_0004 first (owner role)."""
import asyncio
import base64
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote, unquote

import httpx
import uvicorn

PRIVATE = Path('/workspace-private')
TOOLS = Path('/field-tools')
SOURCE = Path('/workspace-source')


def application():
    metadata = json.loads((TOOLS / 'onboarding-browser/current.json').read_text())
    database = metadata['database']
    if not re.fullmatch(r'if_assignment_[0-9a-f]{16}', database):
        raise RuntimeError('Browser host requires a generated disposable workspace database.')
    credentials = json.loads((TOOLS / 'inbox-test/credentials.json').read_text())
    browser = json.loads((PRIVATE / 'browser-credentials.json').read_text())
    app_dsn = 'postgresql+asyncpg://opsyn_app:' + quote(credentials['app_password'], safe='') + '@if-db:5432/' + database
    system_dsn = 'postgresql+asyncpg://postgres:' + quote(credentials['admin_password'], safe='') + '@if-db:5432/' + database
    os.environ.update(DATABASE_URL=app_dsn, SYSTEM_DATABASE_URL=system_dsn,
        ENVIRONMENT='testing', DEBUG='false', SECRET_KEY=browser['secret_key'],
        FIELD_COLLECTION_CONFIG_FILE=str(PRIVATE / 'operator.json'),
        ALLOWED_ORIGINS_STR='http://127.0.0.1:5181,http://localhost:5181',
        SMTP_HOST='127.0.0.1', SMTP_PORT='9', SMTP_PASSWORD='', SENTRY_DSN='')
    sys.path.insert(0, str(SOURCE))
    import main
    from app.modules.field_collection.central import CentralAdapter
    app = main.create_app()

    granted = set()

    async def provider(request):
        state = json.loads(await asyncio.to_thread((PRIVATE / 'provider-state.json').read_text))
        path = unquote(request.url.path)
        grant = re.fullmatch(r'/v1/projects/\d+/forms/[^/]+/assignments/app-user/(\d+)', path)
        if grant and request.method in ('POST', 'DELETE'):
            actor = int(grant.group(1))
            (granted.add if request.method == 'POST' else granted.discard)(actor)
            log = PRIVATE / 'provider-writes.json'
            writes = json.loads(log.read_text()) if log.exists() else []
            writes.append({'method': request.method, 'actor': actor})
            log.write_text(json.dumps(writes, indent=2) + '\n')
            return httpx.Response(200, json={'success': True})
        # IF-4B.26C: a stateful App User directory (private file), with create and session revocation.
        users_file = PRIVATE / 'app-users.json'
        users = json.loads(users_file.read_text()) if users_file.exists() else {
            '300': {'displayName': 'Retired crew', 'token': None}, '123': {'displayName': 'Field crew 123', 'token': 'synthetic-collector-token'}}
        def record(entry):
            log = PRIVATE / 'provider-writes.json'
            writes = json.loads(log.read_text()) if log.exists() else []
            writes.append(entry)
            log.write_text(json.dumps(writes, indent=2) + '\n')
        if path == '/v1/projects/7/app-users' and request.method == 'GET':
            return httpx.Response(200, json=[{'id': int(i), 'displayName': u['displayName'], 'projectId': 7, 'token': u['token'],
                'deletedAt': None} for i, u in sorted(users.items(), key=lambda item: int(item[0]))])
        if path == '/v1/projects/7/app-users' and request.method == 'POST':
            actor = str(max(700, *(int(i) + 1 for i in users)))
            users[actor] = {'displayName': json.loads(request.content)['displayName'], 'token': f'SyntheticLiveToken{actor}x' + 'a' * 40}
            users_file.write_text(json.dumps(users, indent=2) + '\n')
            record({'method': 'POST', 'path': 'app-users', 'actor': int(actor)})
            return httpx.Response(200, json={'id': int(actor), 'token': users[actor]['token']})
        found = re.fullmatch(r'/v1/projects/7/app-users/(\d+)', path)
        if found and request.method == 'GET':
            user = users.get(found.group(1))
            if user is None:
                return httpx.Response(404)
            return httpx.Response(200, json={'id': int(found.group(1)), 'projectId': 7, 'displayName': user['displayName'],
                                             'token': user['token'], 'deletedAt': None})
        if path.startswith('/v1/sessions/') and request.method == 'DELETE':
            token = path.removeprefix('/v1/sessions/')
            for actor, user in users.items():
                if user['token'] and user['token'] == token:
                    user['token'] = None
                    record({'method': 'DELETE', 'path': 'sessions', 'actor': int(actor)})
            users_file.write_text(json.dumps(users, indent=2) + '\n')
            return httpx.Response(200, json={'success': True})
        for entry in state['entries']:
            form = f'/v1/projects/{entry["project_id"]}/forms/{entry["form_id"]}'
            if path in (form, form + '.xml', form + '/assignments/app-user', form + '.svc/Submissions'):
                if entry['provider_failure']:
                    return httpx.Response(503)
                if path == form:
                    return httpx.Response(200, json={'xmlFormId':entry['form_id'], 'version':entry.get('form_version','1'),
                        'publishedAt':'2026-11-14T00:00:00Z','state':'open'})
                if path == form + '.xml':
                    return httpx.Response(200, content=base64.b64decode(entry['artifact_xml_b64']))
                if path.endswith('/assignments/app-user'):
                    return httpx.Response(200, json=[{'id':actor,'type':'field_key','deletedAt':None} for actor in sorted(granted)])
                assert request.url.params['$top']=='5'
                assert request.url.params['$filter']=='__system/submitterId eq 123'
                assert request.url.params['$select']=='__id,work_item_ref,box_id,__system/submitterId'
                return httpx.Response(200, json={'value':[{'__id':entry['instance_id'],'__system':{'submitterId':'123'},
                    'work_item_ref':entry['work_id'],'box_id':entry['target_code']}]})
            base = f'/v1/projects/{entry["project_id"]}/forms/{entry["form_id"]}/submissions/{entry["instance_id"]}'
            version = base + '/versions/' + entry['revision_id']
            if not path.startswith(base):
                continue
            if entry['provider_failure']:
                return httpx.Response(503)
            if path == base:
                return httpx.Response(200, json=entry['metadata'])
            if path == version + '.xml':
                return httpx.Response(200, content=base64.b64decode(entry['xml_b64']), headers={'content-type':'application/xml'})
            if path == version + '/attachments':
                return httpx.Response(200, json=[{'name':value['name'], 'exists':value['name'] not in entry['missing_media']}
                    for value in entry['attachments']])
            for media in entry['attachments']:
                if path == version + '/attachments/' + media['name']:
                    if media['name'] in entry['missing_media']:
                        return httpx.Response(404)
                    return httpx.Response(200, content=base64.b64decode(media['content_b64']), headers={'content-type':media['media_type']})
        return httpx.Response(404)

    app.state.field_collection._adapter_factory = lambda config: CentralAdapter(config, transport=httpx.MockTransport(provider))
    return app


def upgrade():
    metadata = json.loads((TOOLS / 'onboarding-browser/current.json').read_text())
    database = metadata['database']
    if not re.fullmatch(r'if_assignment_[0-9a-f]{16}', database):
        raise RuntimeError('Upgrade requires the generated disposable browser database.')
    credentials = json.loads((TOOLS / 'inbox-test/credentials.json').read_text())
    from alembic import command
    from alembic.config import Config
    owner = 'postgresql+asyncpg://postgres:' + quote(credentials['admin_password'], safe='') + '@if-db:5432/' + database
    os.environ.update(DATABASE_URL=owner, SYSTEM_DATABASE_URL=owner, ENVIRONMENT='testing', FIELD_COLLECTION_CONFIG_FILE='',
                      SECRET_KEY='ci-test-secret-key-minimum-32-characters-long')
    sys.path.insert(0, str(SOURCE))
    cfg = Config(str(SOURCE / 'alembic.ini'))
    cfg.set_main_option('script_location', str(SOURCE / 'alembic'))
    cfg.attributes['field_collection_application_role'] = 'opsyn_app'
    command.upgrade(cfg, 'if_collection_0004')
    print(json.dumps({'database': database, 'head': 'if_collection_0004'}))


if __name__ == '__main__':
    if sys.argv[1:] == ['upgrade']:
        upgrade()
    else:
        uvicorn.run(application(), host='0.0.0.0', port=8000, access_log=False, log_level='warning')
