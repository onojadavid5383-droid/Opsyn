"""Diagnose only the synthetic local fixture's rejected publication; no secrets logged."""
import json
from pathlib import Path
import ssl
import sys

import httpx

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'backend'))
from app.modules.field_collection.artifact import build_artifact
from app.modules.field_collection.compiler import ExportContext, PublishedForm

private = ROOT / '.if-tools/central-pilot'
values = json.loads((private / 'credentials.json').read_text(encoding='utf-8'))
fixture = ROOT / 'backend/tests/fixtures/field_collection/published_installation.json'
form = PublishedForm(**json.loads(fixture.read_text(encoding='utf-8')))
artifact = build_artifact(form, ExportContext(form.tenant_id, frozenset(f['field_key'] for f in form.field_snapshot), 'diagnostic'))
with httpx.Client(base_url='https://localhost:8443', verify=ssl.create_default_context(cafile=str(private / 'root.crt')),
                  trust_env=False, timeout=45) as client:
    login = client.post('/v1/sessions', json={'email': values['email'], 'password': values['password']})
    if login.status_code != 200:
        raise RuntimeError('Diagnostic login failed; body withheld.')
    client.headers['Authorization'] = 'Bearer ' + login.json()['token']
    projects = client.get('/v1/projects').json()
    project = next(p['id'] for p in reversed(projects) if p['name'].startswith('IF pilot '))
    response = client.post(f'/v1/projects/{project}/forms', params={'publish': 'true'},
                           content=artifact.xml, headers={'Content-Type': 'application/xml'})
    problem = response.json()
    # Request contains only the reviewed synthetic fixture, no field/default secrets.
    safe = {'status': response.status_code, 'code': problem.get('code'), 'message': problem.get('message')}
    print(json.dumps(safe, indent=2))
    target = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-3/publication-diagnostic.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(safe, indent=2), encoding='utf-8')
    client.delete('/v1/sessions/current')
