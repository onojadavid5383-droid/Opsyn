#!/usr/bin/env python3
"""Actual managed publication host, real validator and controlled Central writes."""
import asyncio
import base64
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote, unquote
import xml.etree.ElementTree as ET

import httpx
import uvicorn

PRIVATE = Path('/workspace-private')
SOURCE = Path('/workspace-source')
TOOLS = Path('/field-tools')


def application():
    metadata = json.loads((TOOLS/'publication-browser/current.json').read_text())
    database = metadata['database']
    if not re.fullmatch(r'if_publication_[0-9a-f]{16}',database):
        raise RuntimeError('Only the generated disposable publication database is permitted.')
    credentials = json.loads((TOOLS/'inbox-test/credentials.json').read_text())
    browser = json.loads((PRIVATE/'browser-credentials.json').read_text())
    os.environ.update(DATABASE_URL='postgresql+asyncpg://opsyn_app:'+quote(credentials['app_password'],safe='')+'@if-db:5432/'+database,
        SYSTEM_DATABASE_URL='postgresql+asyncpg://postgres:'+quote(credentials['admin_password'],safe='')+'@if-db:5432/'+database,
        ENVIRONMENT='testing',DEBUG='false',SECRET_KEY=browser['secret_key'],
        FIELD_COLLECTION_CONFIG_FILE=str(PRIVATE/'operator.json'),
        ALLOWED_ORIGINS_STR='http://127.0.0.1:5178,http://localhost:5178',
        SMTP_HOST='127.0.0.1',SMTP_PORT='9',SMTP_PASSWORD='',SENTRY_DSN='')
    sys.path.insert(0,str(SOURCE))
    import main
    from app.modules.field_collection.central import CentralAdapter
    app = main.create_app()
    lock = asyncio.Lock()

    async def provider(request):
        async with lock:
            file = PRIVATE/'publication-provider.json'
            state = json.loads(await asyncio.to_thread(file.read_text))
            path = unquote(request.url.path)
            base = '/v1/projects/7/forms'
            if path==base and request.method=='POST':
                assert request.url.params.get('publish')=='true'
                source = ET.fromstring(request.content)
                instance = source.find('.//{http://www.w3.org/2002/xforms}instance')
                data = list(instance)[0]
                state['posts'] += 1
                if state['remote'] is not None:
                    return httpx.Response(409)
                state['creates'] += 1
                state['remote'] = {'xmlFormId':data.attrib['id'],'version':data.attrib['version'],
                    'publishedAt':'2026-11-14T00:00:00Z','state':'open',
                    'xml_b64':base64.b64encode(request.content).decode()}
                lost = state['lose_create_once']
                state['lose_create_once'] = False
                await asyncio.to_thread(file.write_text,json.dumps(state,indent=2)+'\n')
                # An uncertain HTTP result follows a durable remote create; retry must reconcile.
                return httpx.Response(503 if lost else 201,json={})
            remote = state['remote']
            if remote and path==base+'/'+remote['xmlFormId'] and request.method=='GET':
                return httpx.Response(200,json={key:value for key,value in remote.items() if key!='xml_b64'})
            if remote and path==base+'/'+remote['xmlFormId']+'.xml' and request.method=='GET':
                return httpx.Response(200,content=base64.b64decode(remote['xml_b64']),headers={'content-type':'application/xml'})
            return httpx.Response(404)
    app.state.field_collection._adapter_factory = lambda config: CentralAdapter(config,transport=httpx.MockTransport(provider))
    return app


if __name__=='__main__':
    uvicorn.run(application(),host='0.0.0.0',port=8000,access_log=False,log_level='warning')
