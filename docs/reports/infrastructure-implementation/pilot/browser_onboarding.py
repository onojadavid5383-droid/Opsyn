"""IF-4B.26C-B actual browser journey (controlled Central; no device):

coordinator creates the collector's App User -> shows the setup code (no-store image, cleared from the page) ->
collector sees and saves their own code -> collector cannot reach the coordinator route -> coordinator replaces the
App User (old one revoked on Central) -> collector's code still works with the new one -> coordinator revokes ->
collector has no code. The DB audit and provider writes must match exactly; no token may reach any page text,
browser storage, the HTTP history or a screenshot file name."""
import importlib.util
import json
import re
import sys
import time
import traceback
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT/'.if-tools/python-browser'))
from playwright.sync_api import expect, sync_playwright

EVIDENCE = ROOT/'docs/reports/infrastructure-implementation/evidence/IF-4B.26C-B/browser'
INFO = json.loads((ROOT/'.if-tools/onboarding-browser/current.json').read_text())
PRIVATE = Path(INFO['private'])
ACCOUNTS = json.loads((PRIVATE/'browser-credentials.json').read_text())
SECRETS = [ACCOUNTS['secret_key']]+[row['password'] for row in ACCOUNTS['accounts'].values()]
ORIGIN = 'http://127.0.0.1:5181'
spec = importlib.util.spec_from_file_location('recovery', Path(__file__).with_name('rehearse_recovery.py'))
RECOVERY = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RECOVERY)
DATABASE = INFO['database']
assert re.fullmatch(r'if_assignment_[0-9a-f]{16}', DATABASE)
COLLECTOR = str(UUID(INFO['collector_id']))


def tokens():
    users = json.loads((PRIVATE/'app-users.json').read_text()) if (PRIVATE/'app-users.json').exists() else {}
    return {actor: user['token'] for actor, user in users.items()}


def identities():
    return json.loads(RECOVERY.sql(DATABASE, f"""SELECT coalesce(json_agg(json_build_object('state',state,'actor',central_actor_id,
        'replaces',replaces IS NOT NULL) ORDER BY created_at),'[]') FROM fc_inbox.collector_identities WHERE user_id='{COLLECTOR}'"""))


def main():
    if (EVIDENCE/'browser-checkpoint.json').exists():
        raise RuntimeError('A previous onboarding checkpoint exists; refuse a blind second run on this fixture.')
    shots = EVIDENCE/'screenshots'
    shots.mkdir(parents=True, exist_ok=True)
    contexts, requests, blocked, journeys, seen_tokens = [], [], [], [], set()
    checkpoint, failures = {}, []
    username = RECOVERY.sql(DATABASE, f"SELECT username FROM users WHERE id='{COLLECTOR}'").strip()

    def login(browser, name, path, downloads=False):
        context = browser.new_context(viewport={'width': 1280, 'height': 900}, color_scheme='light', accept_downloads=downloads)
        contexts.append(context)

        def allow(route):
            if route.request.url.startswith(ORIGIN+'/'):
                route.continue_()
            else:
                blocked.append(urlsplit(route.request.url).hostname)
                route.abort()
        context.route('**/*', allow)

        def seen(response):
            if '/api/' not in response.url:
                return
            entry = {'path': response.url.split('?', 1)[0].removeprefix(ORIGIN), 'method': response.request.method,
                     'status': response.status, 'test_origin': response.url.startswith(ORIGIN+'/')}
            if 'setup-qr' in response.url and response.status == 200:
                entry.update(cache=response.headers.get('cache-control'), type=response.headers.get('content-type'),
                             nosniff=response.headers.get('x-content-type-options'), csp=response.headers.get('content-security-policy'))
            requests.append(entry)
        context.on('response', seen)
        page = context.new_page()
        page.set_default_timeout(30000)
        page.goto(ORIGIN+path)
        page.wait_for_load_state('networkidle')
        account = ACCOUNTS['accounts'][name]
        page.get_by_label('Email Address', exact=True).fill(account['email'])
        page.get_by_label('Password', exact=True).fill(account['password'])
        with page.expect_response(lambda r: r.url.endswith('/auth/login') and r.request.method == 'POST') as logged:
            page.get_by_role('button', name='Sign In to Opsyn', exact=True).click()
        assert logged.value.status == 200, 'Synthetic UI login refused.'
        token = logged.value.json()['data']['access_token']
        SECRETS.append(token)
        page.wait_for_url(lambda url: not urlsplit(url).path.endswith('/login'))
        page.goto(ORIGIN+path)
        page.wait_for_load_state('networkidle')
        return page, token

    def choose(page, label, predicate):
        control = page.get_by_role('combobox', name=re.compile('^'+re.escape(label)))
        expect(control).to_be_enabled()
        control.click()
        box = page.get_by_role('listbox', name=re.compile('^'+re.escape(label)))
        expect(box).to_be_visible()
        labels = box.get_by_role('option').all_text_contents()
        enabled = [box.get_by_role('option').nth(i).get_attribute('aria-disabled') != 'true' for i in range(len(labels))]
        matches = [i for i, value in enumerate(labels) if enabled[i] and predicate(value.strip())]
        assert matches, f'Expected choice missing in {label}: {labels}'
        box.get_by_role('option').nth(matches[0]).click()
        return labels[matches[0]].strip()

    def leak_check(page, where):
        """No live App User token in page text, DOM attributes or any browser storage."""
        seen_tokens.update(value for value in tokens().values() if value)
        html = page.content()
        storage = page.evaluate('''async () => ({local: JSON.stringify(Object.entries(localStorage)),
            session: JSON.stringify(Object.entries(sessionStorage)),
            caches: 'caches' in self ? (await caches.keys()).length : 0})''')
        for value in seen_tokens:
            assert value not in html, f'token in page at {where}'
            assert value not in storage['local'] and value not in storage['session'], f'token in storage at {where}'
        assert storage['caches'] == 0, f'Cache Storage used at {where}'

    def setup_row(page):
        table = page.get_by_role('table', name='Collector App Users on this connection')
        return table.get_by_role('row').filter(has_text=username).filter(has_text='Active')

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            coordinator, _ = login(browser, 'coordinator', '/field-collection/setup')
            choose(coordinator, 'Design', lambda value: value == INFO['design_name'])
            choose(coordinator, 'Collection connection', lambda value: bool(value) and not value.startswith('Choose'))
            choose(coordinator, 'Collector', lambda value: value == username)
            coordinator.get_by_role('button', name='Create ODK App User', exact=True).click()
            coordinator.get_by_role('button', name='Create App User', exact=True).click()
            expect(coordinator.get_by_role('status').filter(has_text=f'{username}: Active.')).to_be_visible()
            created = identities()
            assert created == [{'state': 'ACTIVE', 'actor': created[0]['actor'], 'replaces': False}], created
            first = created[0]['actor']
            coordinator.screenshot(path=str(shots/'coordinator-created.png'), full_page=True)
            journeys.append({'journey': 'coordinator creates the collector App User in the UI (intent then apply); DB ACTIVE', 'passed': True})

            setup_row(coordinator).get_by_role('button', name='Show setup code', exact=True).click()
            code = coordinator.get_by_role('img', name='ODK Collect setup code')
            expect(code).to_be_visible()
            assert code.get_attribute('src').startswith('blob:'), 'setup code must come from an object URL'
            coordinator.screenshot(path=str(shots/'coordinator-setup-code.png'), full_page=True)
            leak_check(coordinator, 'coordinator code shown')
            coordinator.get_by_role('button', name='Hide setup code', exact=True).click()
            expect(code).to_have_count(0)
            leak_check(coordinator, 'coordinator code hidden')
            journeys.append({'journey': 'coordinator shows the setup code from an object URL; hidden on close; no token in page/storage',
                             'passed': True})

            collector, collector_token = login(browser, 'collector', '/field-collection/my-setup', downloads=True)
            collector.get_by_role('button', name='Show my setup code', exact=True).click()
            expect(collector.get_by_role('img', name='ODK Collect setup code')).to_be_visible()
            collector.screenshot(path=str(shots/'collector-own-code.png'), full_page=True)
            leak_check(collector, 'collector code shown')
            collector.get_by_role('button', name='Hide setup code', exact=True).click()
            collector.get_by_role('button', name='Save code image for this phone', exact=True).click()
            expect(collector.get_by_text(re.compile('live sign-in for ODK Collect until your coordinator revokes it'))).to_be_visible()
            with collector.expect_download() as saved:
                collector.get_by_role('button', name='I understand — save the image', exact=True).click()
            image = Path(saved.value.path()).read_bytes()
            assert image.startswith(b'\x89PNG') and saved.value.suggested_filename == 'odk-collect-setup.png'
            assert not any(value.encode() in image for value in seen_tokens), 'token as text in the PNG'
            saved.value.delete()
            leak_check(collector, 'collector after save')
            identity = RECOVERY.sql(DATABASE, f"SELECT id FROM fc_inbox.collector_identities WHERE user_id='{COLLECTOR}' AND state='ACTIVE'").strip()
            denied = collector.evaluate('''async ([id, token]) => (await fetch(`/api/v1/field-collection/collector-identities/${id}/setup-qr`,
                {headers: {Authorization: `Bearer ${token}`}})).status''', [identity, collector_token])
            assert denied in (403, 404), denied
            journeys.append({'journey': f'collector sees and saves (PNG, after warning) only their own code; coordinator route refused ({denied})',
                             'passed': True})

            coordinator.reload()
            coordinator.wait_for_load_state('networkidle')
            choose(coordinator, 'Design', lambda value: value == INFO['design_name'])
            choose(coordinator, 'Collection connection', lambda value: bool(value) and not value.startswith('Choose'))
            setup_row(coordinator).get_by_role('button', name='Replace', exact=True).click()
            coordinator.get_by_role('button', name='Replace App User', exact=True).click()
            expect(coordinator.get_by_role('status').filter(has_text='previous App User revoked')).to_be_visible()
            replaced = identities()
            assert [row['state'] for row in replaced] == ['REVOKED', 'ACTIVE'] and replaced[1]['replaces'], replaced
            second = replaced[1]['actor']
            assert tokens()[str(first)] is None and tokens()[str(second)], 'old App User revoked on Central, new one live'
            coordinator.screenshot(path=str(shots/'coordinator-replaced.png'), full_page=True)
            collector.reload()
            collector.wait_for_load_state('networkidle')
            collector.get_by_role('button', name='Show my setup code', exact=True).click()
            expect(collector.get_by_role('img', name='ODK Collect setup code')).to_be_visible()
            leak_check(collector, 'collector after replace')
            collector.get_by_role('button', name='Hide setup code', exact=True).click()
            journeys.append({'journey': 'coordinator replaces: old App User revoked on Central, new one active; collector code works again',
                             'passed': True})

            setup_row(coordinator).get_by_role('button', name='Revoke', exact=True).click()
            coordinator.get_by_role('button', name='Revoke access', exact=True).click()
            expect(coordinator.get_by_role('status').filter(has_text=f'{username}: Revoked.')).to_be_visible()
            assert [row['state'] for row in identities()] == ['REVOKED', 'REVOKED']
            assert tokens()[str(second)] is None
            collector.reload()
            collector.wait_for_load_state('networkidle')
            expect(collector.get_by_text('You have no ODK setup yet.', exact=False)).to_be_visible()
            collector.screenshot(path=str(shots/'collector-after-revoke.png'), full_page=True)
            journeys.append({'journey': 'coordinator revokes; Central token gone; collector is offered no code', 'passed': True})

            events = json.loads(RECOVERY.sql(DATABASE, f"""SELECT coalesce(json_agg(json_build_object('action',e.action,'outcome',e.outcome)
                ORDER BY e.created_at),'[]') FROM fc_inbox.collector_credential_events e JOIN fc_inbox.collector_identities i
                ON i.id=e.identity_id WHERE i.user_id='{COLLECTOR}'"""))
            writes = json.loads((PRIVATE/'provider-writes.json').read_text())
            ours = [w for w in writes if w.get('path') in ('app-users', 'sessions')]
            assert ours == [{'method': 'POST', 'path': 'app-users', 'actor': first}, {'method': 'POST', 'path': 'app-users', 'actor': second},
                            {'method': 'DELETE', 'path': 'sessions', 'actor': first}, {'method': 'DELETE', 'path': 'sessions', 'actor': second}], ours
            shown = [e for e in events if e['action'] in ('SHOW_QR', 'SELF_SHOW_QR', 'SELF_SAVE_QR')]
            assert [e['action'] for e in shown] == ['SHOW_QR', 'SELF_SHOW_QR', 'SELF_SAVE_QR', 'SELF_SHOW_QR'], events
            assert all(e['outcome'] == 'CONFIRMED' for e in shown)
            qr = [r for r in requests if 'setup-qr' in r['path'] and r['status'] == 200]
            # The host app's security middleware sets one CSP for every response (run4 finding), so the code is served as
            # an inert PNG; require no-store, nosniff, a CSP and the PNG type.
            assert len(qr) == 4 and all('no-store' in (r['cache'] or '') and r['nosniff'] == 'nosniff' and r['csp']
                                        and r['type'] == 'image/png' for r in qr), qr
            checkpoint.update(identities=identities(), events=events, provider_writes=ours, setup_code_responses=qr)
            journeys.append({'journey': 'audit has every disclosure (4) and lifecycle step; provider saw exactly 2 creates and 2 revokes; '
                             'every setup-code response an inert no-store/nosniff PNG', 'passed': True})
        except Exception as error:
            value = traceback.format_exc()
            for secret in SECRETS + sorted(seen_tokens):
                value = value.replace(secret, '[REDACTED]')
            (EVIDENCE/'browser-failure.txt').write_text(value, encoding='utf-8')
            failures.append(type(error).__name__)
            raise
        finally:
            for context in contexts:
                context.close()
            browser.close()
            (EVIDENCE/'browser-checkpoint.json').write_text(json.dumps(checkpoint, indent=2)+'\n')
            (EVIDENCE/'browser-results.json').write_text(json.dumps({'journeys': journeys, 'failures': failures,
                'actual_shared_factory_jwt_rbac': True, 'schema_head': 'if_collection_0004', 'controlled_central_transport': True,
                'physical_client_claimed': False}, indent=2)+'\n')
            text = json.dumps(requests, indent=2)
            assert not any(value in text for value in seen_tokens)
            (EVIDENCE/'browser-http-statuses.json').write_text(text+'\n')
            (EVIDENCE/'browser-origin-control.json').write_text(json.dumps({'blocked_external_hosts': sorted(set(blocked)),
                'api_responses_only_from_test_origin': all(r['test_origin'] for r in requests)}, indent=2)+'\n')


if __name__ == '__main__':
    started = time.monotonic()
    result = 0
    try:
        main()
    except Exception:  # noqa: BLE001 -- failure detail is already written to browser-failure.txt
        result = 1
    duration = round(time.monotonic()-started, 3)
    (EVIDENCE/'browser-stage.json').write_text(json.dumps({'exit_code': result, 'duration_seconds': duration}, indent=2)+'\n')
    print(json.dumps({'exit_code': result, 'duration_seconds': duration}))
    raise SystemExit(result)
