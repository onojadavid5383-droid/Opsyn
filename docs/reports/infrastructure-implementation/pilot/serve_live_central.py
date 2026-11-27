#!/usr/bin/env python3
"""IF-4B.26C-L: the real shared app (verified 26C source) against the user's REAL ODK Central; nothing is mocked.

`python serve_live_central.py upgrade` upgrades the live fixture DB 0130 -> if_collection_0004 (owner role) first.
The Central token is read by the managed host from /workspace-private/central.token (approved file reference)."""
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote

import uvicorn

PRIVATE = Path('/workspace-private')
TOOLS = Path('/field-tools')
SOURCE = Path('/workspace-source')


def metadata():
    meta = json.loads((TOOLS/'live-central/current.json').read_text())
    if not re.fullmatch(r'if_assignment_[0-9a-f]{16}', meta['database']):
        raise RuntimeError('Live host requires the generated disposable database.')
    return meta


def application():
    meta = metadata()
    credentials = json.loads((TOOLS/'inbox-test/credentials.json').read_text())
    browser = json.loads((PRIVATE/'browser-credentials.json').read_text())
    app_dsn = 'postgresql+asyncpg://opsyn_app:'+quote(credentials['app_password'], safe='')+'@if-db:5432/'+meta['database']
    system_dsn = 'postgresql+asyncpg://postgres:'+quote(credentials['admin_password'], safe='')+'@if-db:5432/'+meta['database']
    os.environ.update(DATABASE_URL=app_dsn, SYSTEM_DATABASE_URL=system_dsn, ENVIRONMENT='testing', DEBUG='false',
                      SECRET_KEY=browser['secret_key'], FIELD_COLLECTION_CONFIG_FILE=str(PRIVATE/'operator.json'),
                      ALLOWED_ORIGINS_STR='http://127.0.0.1:5182,http://localhost:5182',
                      SMTP_HOST='127.0.0.1', SMTP_PORT='9', SMTP_PASSWORD='', SENTRY_DSN='')
    sys.path.insert(0, str(SOURCE))
    import main
    return main.create_app()


def upgrade():
    meta = metadata()
    credentials = json.loads((TOOLS/'inbox-test/credentials.json').read_text())
    from alembic import command
    from alembic.config import Config
    owner = 'postgresql+asyncpg://postgres:'+quote(credentials['admin_password'], safe='')+'@if-db:5432/'+meta['database']
    os.environ.update(DATABASE_URL=owner, SYSTEM_DATABASE_URL=owner, ENVIRONMENT='testing', FIELD_COLLECTION_CONFIG_FILE='',
                      SECRET_KEY='ci-test-secret-key-minimum-32-characters-long')
    sys.path.insert(0, str(SOURCE))
    cfg = Config(str(SOURCE/'alembic.ini'))
    cfg.set_main_option('script_location', str(SOURCE/'alembic'))
    cfg.attributes['field_collection_application_role'] = 'opsyn_app'
    command.upgrade(cfg, 'if_collection_0004')
    print(json.dumps({'database': meta['database'], 'head': 'if_collection_0004'}))


if __name__ == '__main__':
    if sys.argv[1:] == ['upgrade']:
        upgrade()
    else:
        uvicorn.run(application(), host='0.0.0.0', port=8000, access_log=False, log_level='warning')
