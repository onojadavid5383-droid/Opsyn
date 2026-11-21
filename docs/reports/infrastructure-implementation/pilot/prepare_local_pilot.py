"""Generate ignored synthetic pilot credentials/config; never print their values."""
import json
from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parents[4]
target = ROOT / '.if-tools/central-pilot'
target.mkdir(parents=True, exist_ok=True)
credentials = target / 'credentials.json'
if credentials.exists():
    values = json.loads(credentials.read_text(encoding='utf-8'))
else:
    values = {'email': 'if-pilot@example.invalid', 'password': secrets.token_urlsafe(36),
              'database_password': secrets.token_urlsafe(32)}
    credentials.write_text(json.dumps(values), encoding='utf-8')
configuration = {'default': {
    'database': {'host': 'db', 'user': 'odk', 'password': values['database_password'],
                 'database': 'odk', 'maximumPoolSize': 3},
    'server': {'port': 8383},
    'email': {'serviceAccount': 'no-reply@example.invalid', 'transport': 'json'},
    'env': {'domain': 'https://localhost:8443', 'sysadminAccount': values['email']},
    # Web-renderer and XLS conversion are outside this API/OpenRosa pilot.
    'enketo': {'url': 'http://127.0.0.1:9/-', 'apiKey': secrets.token_urlsafe(32)},
    'external': {'sentry': {'orgSubdomain': '', 'key': '', 'project': '', 'traceRate': '0'},
                 'analytics': {'url': ''}, 'mailingListOptIn': {'url': ''}},
}}
(target / 'config.json').write_text(json.dumps(configuration), encoding='utf-8')
(target / '.env').write_text('POSTGRES_PASSWORD=' + values['database_password'] + '\n', encoding='utf-8')
print('Ignored local pilot credentials/configuration prepared; secret values not printed.')
