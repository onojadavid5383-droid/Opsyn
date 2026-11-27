"""Run the restructuring session's tenant sweep, unmodified, on main's current backend + IF owned delta.

Modes: upgrade (0130 -> 0134 on the run's own clone), sweep (pytest on the pinned sweep file with
field-collection registered via a trusted host config and started by tenant_sweep_host).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

SOURCE = Path('/workspace-source')
# IF-4B.26: evidence folder and head are harness-supplied; defaults keep the IF-4B.25A runs reproducible.
EVIDENCE = Path(os.environ.get('IF_SWEEP_EVIDENCE') or '/if-reports/evidence/IF-4B.25A/tenant-sweep')
HEAD = os.environ.get('IF_SWEEP_HEAD') or '0134'
SWEEP = 'tests/integration/test_tenant_sweep_api.py'
DEV_TENANT = '00000000-0000-0000-0000-000000000001'


def digests_hold(meta):
    return all(hashlib.sha256((SOURCE/n).read_bytes()).hexdigest() == d for n, d in meta['files'].items())


def run():
    mode, label = sys.argv[1], sys.argv[2]
    assert mode in ('upgrade', 'sweep', 'sweep-fc') and re.fullmatch(r'[a-z0-9-]{1,40}', label)
    meta = json.loads((EVIDENCE/'backend-source.json').read_text())
    assert digests_hold(meta)
    database = os.environ['IF_SWEEP_DATABASE']
    assert re.fullmatch(r'if_bridge_[0-9a-f]{16}', database)
    credentials = json.loads(Path('/field-tools/inbox-test/credentials.json').read_text())
    admin = 'postgresql+asyncpg://postgres:'+quote(credentials['admin_password'], safe='')+'@if-db:5432/'+database
    restricted = 'postgresql+asyncpg://opsyn_app:'+quote(credentials['app_password'], safe='')+'@if-db:5432/'+database
    raw = 'postgresql://if_inbox_raw:'+quote(credentials['raw_password'], safe='')+'@if-db:5432/'+database
    if mode == 'upgrade':
        from alembic import command
        from alembic.config import Config
        sys.path.insert(0, str(SOURCE))
        os.environ.update(DATABASE_URL=admin, SYSTEM_DATABASE_URL=admin, ENVIRONMENT='testing',
                          SECRET_KEY='ci-test-secret-key-minimum-32-characters-long', FIELD_COLLECTION_CONFIG_FILE='')
        cfg = Config(str(SOURCE/'alembic.ini'))
        cfg.set_main_option('script_location', str(SOURCE/'alembic'))
        cfg.attributes['field_collection_application_role'] = 'opsyn_app'
        command.upgrade(cfg, HEAD)
        print(json.dumps({'mode': mode, 'database': database, 'head': HEAD}))
        return 0
    config = {'format': 1, 'inbox_dsn_ref': 'inbox.database', 'profiles': [{
        'profile_id': 'sweep-tenant-a', 'label': 'Sweep tenant A', 'tenant_id': DEV_TENANT,
        'origin': 'https://central.test', 'project_id': 7, 'token_ref': 'central.publisher',
        'allowed_origins': ['https://central.test']}],
        # Policies and validator are configured together (StartupConfig). One synthetic tenant-A policy.
        'policies': [{'policy_id': 'sweep-policy', 'tenant_id': DEV_TENANT,
                      'connection_id': '5a5e0000-0000-4000-8000-000000000001',
                      'schema_version_id': '5a5e0000-0000-4000-8000-000000000002',
                      'allowed_field_keys': ['box_id'], 'policy_reference': 'sweep-policy-v1'}],
        # Full host: the pinned validator (same jar pin as the publication suite) enables publication routes,
        # so none of them answer the "not configured" 503 during the sweep.
        'validator': {'java_path': '/if_work/.if-tools/linux-validator/jdk4py/java-runtime/bin/java',
                      'jar_path': '/if_work/.if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar',
                      'jar_sha256': '92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3'},
        'secrets': {'inbox.database': {'env': 'OPSYN_COLLECTION_SECRET_INBOX'},
                    'central.publisher': {'env': 'OPSYN_COLLECTION_SECRET_PUBLISHER'}}}
    Path('/tmp/operator.json').write_text(json.dumps(config))
    env = {**os.environ, 'DATABASE_URL': admin, 'SYSTEM_DATABASE_URL': admin, 'ENVIRONMENT': 'testing',
           'FIELD_COLLECTION_CONFIG_FILE': '/tmp/operator.json', 'IF_SWEEP_APP_URL': restricted, 'OPSYN_COLLECTION_SECRET_INBOX': raw,
           'OPSYN_COLLECTION_SECRET_PUBLISHER': 'synthetic-sweep-token-never-sent',
           'PYTHONPATH': str(SOURCE)+':/if-reports/pilot', 'PYTHONDONTWRITEBYTECODE': '1'}
    # sweep-fc: the U32 proposal, run beside the unmodified sweep module (fixtures reused via -p tests.conftest).
    target = [SWEEP] if mode == 'sweep' else ['/if-reports/pilot/test_tenant_sweep_fc.py', '-p', 'tests.conftest',
                                               '--rootdir', str(SOURCE), '-c', str(SOURCE/'pytest.ini')]
    result = subprocess.run([sys.executable, '-m', 'pytest', *target, '-p', 'tenant_sweep_host', '-p', 'no:cacheprovider',
                             '-v', '-rA', '--tb=short', '--color=no'], check=False, cwd=SOURCE, env=env, capture_output=True, text=True)
    value = result.stdout + result.stderr
    for secret in credentials.values():
        value = value.replace(secret, '[REDACTED]')
    (EVIDENCE/(label+'-pytest.txt')).write_text(value)
    for name in ('tenant_sweep_api.txt', 'tenant_sweep_lists.txt', 'tenant_sweep_field_collection.json',
                 'tenant_sweep_fc.txt'):
        if Path('/tmp', name).exists():
            shutil.copy(Path('/tmp', name), EVIDENCE/(label+'-'+name))
    assert digests_hold(meta)
    print(json.dumps({'mode': mode, 'database': database, 'pytest_exit': result.returncode}))
    print(value[-3000:])
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(run())
