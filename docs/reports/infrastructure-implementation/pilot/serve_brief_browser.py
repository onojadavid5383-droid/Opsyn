"""Actual shared factory/lifespan; only Central form/collector transport controlled."""
import asyncio
import base64
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote, unquote

import httpx
import uvicorn

PRIVATE=Path('/workspace-private')
TOOLS=Path('/field-tools')
SOURCE=Path('/workspace-source')


def application():
    info=json.loads((TOOLS/'brief-browser/current.json').read_text())
    database=info['database']
    assert re.fullmatch(r'if_brief_[0-9a-f]{16}',database)
    credentials=json.loads((TOOLS/'inbox-test/credentials.json').read_text())
    browser=json.loads((PRIVATE/'browser-credentials.json').read_text())
    app_dsn='postgresql+asyncpg://opsyn_app:'+quote(credentials['app_password'],safe='')+'@if-db:5432/'+database
    system_dsn='postgresql+asyncpg://postgres:'+quote(credentials['admin_password'],safe='')+'@if-db:5432/'+database
    os.environ.update(DATABASE_URL=app_dsn,SYSTEM_DATABASE_URL=system_dsn,ENVIRONMENT='testing',DEBUG='false',
        SECRET_KEY=browser['secret_key'],FIELD_COLLECTION_CONFIG_FILE=str(PRIVATE/'operator.json'),
        ALLOWED_ORIGINS_STR='http://127.0.0.1:5178,http://localhost:5178',
        SMTP_HOST='127.0.0.1',SMTP_PORT='9',SMTP_PASSWORD='',SENTRY_DSN='')
    sys.path.insert(0,str(SOURCE))
    import main
    from app.modules.field_collection.central import CentralAdapter
    app=main.create_app()

    async def provider(request):
        state=json.loads(await asyncio.to_thread((PRIVATE/'provider-state.json').read_text))
        path=unquote(request.url.path)
        if request.method!='GET':
            return httpx.Response(405)
        if path=='/v1/projects/7/app-users/123':
            return httpx.Response(200,json={'id':123,'projectId':7,'token':'synthetic-collector-token'})
        for entry in state['entries']:
            form=f'/v1/projects/{entry["project_id"]}/forms/{entry["form_id"]}'
            if path==form:
                return httpx.Response(200,json={'xmlFormId':entry['form_id'],'version':entry.get('form_version','1'),
                    'publishedAt':'2026-11-14T00:00:00Z','state':'open'})
            if path==form+'.xml':
                return httpx.Response(200,content=base64.b64decode(entry['artifact_xml_b64']))
            if path==form+'/assignments/app-user':
                grants=[{'id':123,'type':'field_key','deletedAt':None}] if entry['form_granted'] else []
                return httpx.Response(200,json=grants)
        return httpx.Response(404)

    app.state.field_collection._adapter_factory=lambda config:CentralAdapter(config,transport=httpx.MockTransport(provider))
    return app


if __name__=='__main__':
    uvicorn.run(application(),host='0.0.0.0',port=8000,access_log=False,log_level='warning')
