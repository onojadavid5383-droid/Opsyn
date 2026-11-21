"""Generate ignored isolated inbox DB credentials, without printing values."""
import json
from pathlib import Path
import secrets

root = Path(__file__).resolve().parents[4]
private = root / '.if-tools/inbox-test'
private.mkdir(parents=True, exist_ok=True)
path = private / 'credentials.json'
if path.exists():
    values = json.loads(path.read_text(encoding='utf-8'))
else:
    values = {'admin_password': secrets.token_urlsafe(32), 'app_password': secrets.token_urlsafe(32)}
    path.write_text(json.dumps(values), encoding='utf-8')
(private / '.env').write_text('IF_INBOX_ADMIN_PASSWORD=' + values['admin_password'] + '\n', encoding='utf-8')
print('Isolated inbox database credentials prepared; values not printed.')
