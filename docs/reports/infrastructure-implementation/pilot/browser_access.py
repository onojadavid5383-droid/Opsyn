"""IF-4B.26B actual browser journey: issue -> collector refused (no form grant) -> coordinator grants access in the UI ->
collector obtains instructions -> coordinator revokes -> delivery refused; DB and provider writes prove one each."""
import importlib.util
import json
import re
import sys
import time
import traceback
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT/'.if-tools/python-browser'))
from playwright.sync_api import expect, sync_playwright

EVIDENCE = ROOT/'docs/reports/infrastructure-implementation/evidence/IF-4B.26B'
INFO = json.loads((ROOT/'.if-tools/access-browser/current.json').read_text())
PRIVATE = Path(INFO['private'])
ACCOUNTS = json.loads((PRIVATE/'browser-credentials.json').read_text())
SECRETS = [ACCOUNTS['secret_key']]+[row['password'] for row in ACCOUNTS['accounts'].values()]
ORIGIN = 'http://127.0.0.1:5180'
spec = importlib.util.spec_from_file_location('recovery', Path(__file__).with_name('rehearse_recovery.py'))
RECOVERY = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RECOVERY)
DATABASE = INFO['database']
assert re.fullmatch(r'if_assignment_[0-9a-f]{16}', DATABASE)


def owner(identifier):
    RECOVERY.sql(DATABASE, f"UPDATE projects SET owner_id='{UUID(identifier)}' WHERE id='{UUID(INFO['project_id'])}'")


def main():
    if (EVIDENCE/'browser-checkpoint.json').exists():
        raise RuntimeError('A previous issuance checkpoint exists; refuse a blind second issuance on this fixture.')
    shots = EVIDENCE/'screenshots'
    shots.mkdir(exist_ok=True)
    contexts, requests, blocked, journeys = [], [], [], []
    checkpoint, failures = {}, []

    def login(browser, name, path):
        context = browser.new_context(viewport={'width': 1280, 'height': 900}, color_scheme='light')
        contexts.append(context)

        def allow(route):
            if route.request.url.startswith(ORIGIN+'/'):
                route.continue_()
            else:
                blocked.append(urlsplit(route.request.url).hostname)
                route.abort()
        context.route('**/*', allow)
        context.on('response', lambda r: requests.append({'path': r.url.split('?', 1)[0].removeprefix(ORIGIN),
            'method': r.request.method, 'status': r.status, 'test_origin': r.url.startswith(ORIGIN+'/')})
            if '/api/' in r.url else None)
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

    def choose(page, label, predicate, more=None):
        control = page.get_by_role('combobox', name=re.compile('^'+re.escape(label)))
        expect(control).to_be_enabled()
        for _ in range(20):
            control.click()
            box = page.get_by_role('listbox', name=re.compile('^'+re.escape(label)))
            expect(box).to_be_visible()
            labels = box.get_by_role('option').all_text_contents()
            matches = [i for i, value in enumerate(labels) if predicate(value.strip())]
            if matches:
                box.get_by_role('option').nth(matches[0]).click()
                return labels[matches[0]].strip()
            page.keyboard.press('Escape')
            if more is None:
                raise AssertionError('Expected authorized choice missing: '+label)
            page.get_by_role('button', name=more, exact=True).click()
            page.wait_for_load_state('networkidle')
        raise AssertionError('Bounded choice pagination exhausted: '+label)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page, _ = login(browser, 'coordinator', '/field-collection/assignments/new')
            expect(page.get_by_role('heading', name='Create collection assignment', exact=True)).to_be_visible()
            choose(page, 'Design', lambda v: v == INFO['design_name'], 'Load more designs')
            profile_id = RECOVERY.sql(DATABASE, f"SELECT profile_id FROM fc_inbox.connections WHERE id='{UUID(INFO['connection_id'])}'")
            label = next(p['label'] for p in json.loads((PRIVATE/'operator.json').read_text())['profiles'] if p['profile_id'] == profile_id)
            choose(page, 'Collection connection', lambda v: v == label, 'Load more connections')
            choose(page, 'Released asset', lambda v: v.startswith(INFO['target_code']+' — '), 'Load more assets')
            name = lambda key: RECOVERY.sql(DATABASE, f"SELECT username FROM users WHERE id='{UUID(ACCOUNTS['accounts'][key]['id'])}'")
            choose(page, 'Collector', lambda v: v == name('collector'), 'Load more staff')
            choose(page, 'Separate reviewer', lambda v: v == name('reviewer'), 'Load more staff')
            choose(page, 'Published form', lambda v: v == 'Assigned intake — version 1', 'Load more forms')
            assert page.get_by_role('spinbutton').count() == 0, 'Manual collector ID entry must be gone.'
            picker = page.get_by_role('combobox', name=re.compile('^Central collector'))
            expect(picker).to_be_enabled()
            picker.click()
            listbox = page.get_by_role('listbox', name=re.compile('^Central collector'))
            expect(listbox.get_by_role('option', name='Retired crew (#300) — inactive', exact=True)).to_have_attribute('aria-disabled', 'true')
            page.screenshot(path=str(shots/'coordinator-collector-directory.png'), full_page=True)
            listbox.get_by_role('option', name='Field crew 123 (#123)', exact=True).click()
            expect(page.get_by_text('not linked to staff accounts', exact=False)).to_be_visible()
            page.get_by_role('button', name='Review assignment', exact=True).click()
            dialog = page.get_by_role('dialog', name='Issue this collection assignment?', exact=True)
            expect(dialog.get_by_text('Field crew 123 (#123)', exact=True)).to_be_visible()
            page.screenshot(path=str(shots/'coordinator-confirm-named-collector.png'), full_page=True)
            with page.expect_response(lambda r: r.url.endswith('/api/v1/field-collection/work-items') and r.request.method == 'POST') as issued:
                dialog.get_by_role('button', name='Issue collection assignment', exact=True).click()
            body = issued.value.request.post_data_json
            assert issued.value.status == 201 and body['central_actor_id'] == 123, (issued.value.status, body.get('central_actor_id'))
            work = issued.value.json()['data']['id']
            checkpoint.update(work_id=work, idempotency_key=body['idempotency_key'], central_actor_id=body['central_actor_id'])
            (EVIDENCE/'browser-checkpoint.json').write_text(json.dumps(checkpoint, indent=2)+'\n')
            page.wait_for_url(ORIGIN+'/field-collection/assignments/'+work)
            page.reload()
            page.wait_for_load_state('networkidle')
            expect(page.get_by_text(work, exact=True)).to_be_visible()
            persisted = RECOVERY.sql(DATABASE, f"""SELECT json_build_object('actor',w.central_actor_id,'issuances',
                (SELECT count(*) FROM fc_inbox.work_issuances i WHERE i.work_item_id=w.id)) FROM fc_inbox.work_items w WHERE w.id='{UUID(work)}'""")
            persisted = json.loads(persisted)
            assert persisted == {'actor': 123, 'issuances': 1}, persisted
            checkpoint['persisted'] = persisted
            page.set_viewport_size({'width': 390, 'height': 844})
            assert not page.evaluate('Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)>innerWidth+1')
            page.screenshot(path=str(shots/'coordinator-phone-retained.png'), full_page=True)
            page.set_viewport_size({'width': 1280, 'height': 900})
            journeys.append({'journey': 'owner picks named active App User; inactive disabled; no manual ID; confirmation and '
                             'issued body carry #123; retained reload; DB work item actor 123 with one issuance', 'passed': True})

            collector, collector_token = login(browser, 'collector', '/field-collection/'+work)
            expect(collector.get_by_role('heading', name='Field collection: '+INFO['target_code'], exact=True)).to_be_visible()
            with collector.expect_response(lambda r: r.url.endswith('/deliveries') and r.request.method == 'POST') as denied:
                collector.get_by_role('button', name='Get collection instructions', exact=True).click()
            assert denied.value.status == 403, denied.value.status
            collector.screenshot(path=str(shots/'collector-refused-without-form-grant.png'), full_page=True)
            journeys.append({'journey': 'issued collector is refused instructions while the App User lacks the form grant', 'passed': True})

            panel = page.get_by_role('region', name='Collector form access', exact=True)
            expect(panel).to_be_visible()
            panel.get_by_role('button', name='Grant form access', exact=True).click()
            dialog = page.get_by_role('dialog', name='Grant form access?', exact=True)
            expect(dialog.get_by_text('No other form or account changes', exact=False)).to_be_visible()
            page.screenshot(path=str(shots/'coordinator-confirm-grant.png'), full_page=True)
            with page.expect_response(lambda r: r.url.endswith('/apply') and r.request.method == 'POST') as applied:
                dialog.get_by_role('button', name='Confirm: grant form access', exact=True).click()
            assert applied.value.status == 200 and applied.value.json()['data']['outcome'] == 'CONFIRMED', applied.value.status
            expect(page.get_by_text('Grant form access: Confirmed on ODK Central.', exact=True)).to_be_visible()
            page.screenshot(path=str(shots/'coordinator-grant-confirmed.png'), full_page=True)
            collector.reload()
            collector.wait_for_load_state('networkidle')
            with collector.expect_response(lambda r: r.url.endswith('/deliveries') and r.request.method == 'POST') as delivered:
                collector.get_by_role('button', name='Get collection instructions', exact=True).click()
            assert delivered.value.status == 201, delivered.value.status
            expect(collector.get_by_role('region', name='Collection instructions', exact=True).get_by_text(work, exact=True)).to_be_visible()
            collector.screenshot(path=str(shots/'collector-instructions-after-grant.png'), full_page=True)
            journeys.append({'journey': 'coordinator confirms Grant form access (CONFIRMED); the same collector then obtains instructions',
                             'passed': True})

            panel.get_by_role('button', name='Revoke form access', exact=True).click()
            dialog = page.get_by_role('dialog', name='Revoke form access?', exact=True)
            with page.expect_response(lambda r: r.url.endswith('/form-access') and r.request.method == 'POST') as shared:
                dialog.get_by_role('button', name='Confirm: revoke form access', exact=True).click()
            assert shared.value.status == 409, shared.value.status
            expect(dialog.get_by_role('alert').filter(has_text='still needs this collector')).to_be_visible()
            assert json.loads((PRIVATE/'provider-writes.json').read_text()) == [{'method': 'POST', 'actor': 123}]
            page.screenshot(path=str(shots/'coordinator-shared-revoke-refused.png'), full_page=True)
            others = RECOVERY.sql(DATABASE, f"""SELECT count(*) FROM fc_inbox.work_items w JOIN fc_inbox.work_items x
                ON x.tenant_id=w.tenant_id AND x.connection_id=w.connection_id AND x.form_id=w.form_id
                AND x.central_actor_id=w.central_actor_id AND x.active AND x.id<>w.id WHERE w.id='{UUID(work)}'""")
            checkpoint['other_active_sharing_assignments'] = int(others)
            journeys.append({'journey': f'revoke refused (409) while {others} other active fixture assignments share App User 123 on '
                             'this form; no provider write', 'passed': True})
            # Disposable clone only: retire the fixture's other sharing assignments, then retry the SAME frozen request.
            RECOVERY.sql(DATABASE, f"""UPDATE fc_inbox.work_items x SET active=false FROM fc_inbox.work_items w
                WHERE w.id='{UUID(work)}' AND x.tenant_id=w.tenant_id AND x.connection_id=w.connection_id AND x.form_id=w.form_id
                AND x.central_actor_id=w.central_actor_id AND x.id<>w.id""")
            with page.expect_response(lambda r: r.url.endswith('/apply') and r.request.method == 'POST') as revoked:
                dialog.get_by_role('button', name='Retry same request', exact=True).click()
            assert revoked.value.status == 200 and revoked.value.json()['data']['outcome'] == 'CONFIRMED', revoked.value.status
            expect(page.get_by_text('Revoke form access: Confirmed on ODK Central.', exact=True)).to_be_visible()
            again = collector.request.post(ORIGIN+f'/api/v1/field-collection/work-items/{work}/deliveries',
                                           headers={'Authorization': 'Bearer '+collector_token}, data={'idempotency_key': str(uuid4())})
            requests.append({'path': '/api/v1/field-collection/work-items/{work}/deliveries', 'method': 'POST',
                             'status': again.status, 'test_origin': True, 'direct': True})
            assert again.status == 403, again.status
            page.reload()
            page.wait_for_load_state('networkidle')
            history = page.get_by_role('region', name='Collector form access', exact=True)
            expect(history.get_by_text('Confirmed on ODK Central', exact=True)).to_have_count(2)
            page.screenshot(path=str(shots/'coordinator-access-history.png'), full_page=True)
            rows = json.loads(RECOVERY.sql(DATABASE, f"""SELECT coalesce(json_agg(json_build_object('action',action,'outcome',outcome)
                ORDER BY created_at),'[]') FROM fc_inbox.collector_grants WHERE work_item_id='{UUID(work)}'"""))
            writes = json.loads((PRIVATE/'provider-writes.json').read_text())
            assert rows == [{'action': 'GRANT', 'outcome': 'CONFIRMED'}, {'action': 'REVOKE', 'outcome': 'CONFIRMED'}], rows
            assert writes == [{'method': 'POST', 'actor': 123}, {'method': 'DELETE', 'actor': 123}], writes
            checkpoint.update(access_rows=rows, provider_writes=writes)
            journeys.append({'journey': 'coordinator revokes (CONFIRMED); delivery refused again; retained history shows both; DB has '
                             'exactly GRANT+REVOKE CONFIRMED and provider saw exactly one POST and one DELETE', 'passed': True})
        except Exception as error:
            value = traceback.format_exc()
            for secret in SECRETS:
                value = value.replace(secret, '[REDACTED]')
            (EVIDENCE/'browser-failure.txt').write_text(value, encoding='utf-8')
            failures.append(type(error).__name__)
            raise
        finally:
            owner(INFO['coordinator_id'])
            for context in contexts:
                context.close()
            browser.close()
            (EVIDENCE/'browser-checkpoint.json').write_text(json.dumps(checkpoint, indent=2)+'\n')
            (EVIDENCE/'browser-results.json').write_text(json.dumps({'journeys': journeys, 'failures': failures,
                'actual_shared_factory_jwt_rbac': True, 'schema_head': 'if_collection_0003', 'controlled_central_transport': True,
                'physical_client_claimed': False}, indent=2)+'\n')
            (EVIDENCE/'browser-http-statuses.json').write_text(json.dumps(requests, indent=2)+'\n')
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
