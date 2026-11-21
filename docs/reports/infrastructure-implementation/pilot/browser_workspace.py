#!/usr/bin/env python3
"""Saved headless journeys; real login/backend/DB, controlled collection provider."""
import hashlib
import io
import json
import os
import re
import sys
import time
import traceback
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / '.if-tools/python-browser'))
from playwright.sync_api import expect, sync_playwright

EVIDENCE = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-4B.17'
INFO = json.loads((ROOT / '.if-tools/workspace-backend/current.json').read_text())
PRIVATE = ROOT / '.if-tools/workspace-backend' / INFO['database'].removeprefix('if_workspace_') / 'browser'
ACCOUNTS = json.loads((PRIVATE / 'browser-credentials.json').read_text())
ORIGIN = 'http://127.0.0.1:5178'
SECRETS = [ACCOUNTS['secret_key']] + [value['password'] for value in ACCOUNTS['accounts'].values()]
if sys.argv[1:] not in ([], ['--visual-check']):
    raise RuntimeError('Unexpected browser journey mode.')
VISUAL = sys.argv[1:] == ['--visual-check']
LABEL = 'browser-visual' if VISUAL else 'browser'


def state():
    return json.loads((PRIVATE / 'provider-state.json').read_text())


def complete_media(work_id):
    value = state()
    for entry in value['entries']:
        if entry['work_id'] == work_id:
            entry['missing_media'] = []
    temporary = PRIVATE / 'provider-state.next'
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    os.replace(temporary, PRIVATE / 'provider-state.json')


def main():
    # Long Windows browser runs must not be suspended by the host's idle timer.
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    screenshots = EVIDENCE / 'screenshots'
    screenshots.mkdir(exist_ok=True)
    artifacts = PRIVATE / 'browser-artifacts'
    artifacts.mkdir(exist_ok=True)
    entries = {entry['case']: entry for entry in state()['entries']}
    observations, requests, contexts, blocked = [], [], [], []

    def save(page, name):
        page.screenshot(path=str(screenshots / name), full_page=True)

    def observed(context):
        context.on('response', lambda response: requests.append({'path': response.url.split('?', 1)[0].removeprefix(ORIGIN),
            'method': response.request.method, 'status': response.status}) if '/api/' in response.url else None)

    def login(browser, name):
        context = browser.new_context(viewport={'width':1280, 'height':900}, color_scheme='light')
        record = {'name':name, 'context':context, 'tracing':False}
        contexts.append(record)
        def only_test_origin(route):
            url = route.request.url
            if url.startswith((ORIGIN + '/', 'blob:', 'data:')):
                route.continue_()
            else:
                blocked.append(urlsplit(url).hostname)
                route.abort()
        context.route('**/*', only_test_origin)
        observed(context)
        context.add_init_script('''(() => {
          const make = URL.createObjectURL.bind(URL), drop = URL.revokeObjectURL.bind(URL);
          window.__fieldBlobState = {created:0,revoked:0};
          URL.createObjectURL = b => { window.__fieldBlobState.created++; return make(b); };
          URL.revokeObjectURL = u => { window.__fieldBlobState.revoked++; return drop(u); };
        })();''')
        page = context.new_page()
        page.set_default_timeout(30000)
        page.goto(ORIGIN + '/field-collection')
        page.wait_for_load_state('networkidle')
        # Reconnaissance is captured before secret entry. Traces start after login.
        (artifacts / (name + '-login-dom.html')).write_text(page.content(), encoding='utf-8')
        account = ACCOUNTS['accounts'][name]
        page.get_by_label('Email Address', exact=True).fill(account['email'])
        page.get_by_label('Password', exact=True).fill(account['password'])
        with page.expect_response(lambda response: response.url.endswith('/auth/login') and response.request.method == 'POST') as response:
            page.get_by_role('button', name='Sign In to Opsyn', exact=True).click()
        assert response.value.status == 200, 'Real UI login was refused for synthetic ' + name
        token = response.value.json()['data']['access_token']
        SECRETS.append(token)
        page.wait_for_url(lambda url: not urlsplit(url).path.endswith('/login'))
        context.tracing.start(screenshots=True, snapshots=True, sources=False)
        record['tracing'] = True
        return page, token

    def open_work(page, entry):
        page.goto(ORIGIN + '/field-collection/' + entry['work_id'])
        page.wait_for_load_state('networkidle')
        expect(page.get_by_role('heading', name='Field collection: ' + entry['target_code'], exact=True)).to_be_visible()

    def capture(page, entry):
        page.get_by_role('textbox', name='Source submission ID', exact=True).fill(entry['instance_id'])
        page.get_by_role('button', name='Retrieve submission', exact=True).click()

    def api(page, token, path, *, body=None, expected=200):
        headers = {'Authorization':'Bearer ' + token}
        response = page.request.get(ORIGIN + '/api/v1' + path, headers=headers) if body is None else page.request.post(
            ORIGIN + '/api/v1' + path, headers=headers, data=body)
        assert response.status == expected, 'Unexpected authorized HTTP result: ' + str(response.status)
        return response

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            if VISUAL:
                manager, _token = login(browser, 'reviewer')
                entry = entries['acceptance']
                open_work(manager, entry)
                expect(manager.get_by_text('Assigned work', exact=True)).to_be_visible()
                expect(manager.get_by_text('Evidence retained', exact=True)).to_be_visible()
                manager.get_by_role('button', name='View evidence', exact=True).click()
                dialog = manager.get_by_role('dialog', name='Field evidence for ' + entry['target_code'], exact=True)
                expect(dialog.get_by_text('Evidence retained', exact=True)).to_be_visible()
                expect(dialog.get_by_role('button', name='Confirm review', exact=True)).to_have_count(0)
                name = entries['acceptance']['attachments'][0]['name']
                dialog.get_by_role('button', name='View attachment ' + name, exact=True).click()
                expect(dialog.get_by_role('img', name='Retained field attachment ' + name, exact=True)).to_have_js_property('naturalWidth',48)
                save(manager,'manager-retained-evidence-final.png')
                manager.keyboard.press('Escape')
                manager.set_viewport_size({'width':390,'height':844})
                assert not manager.evaluate('Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)>innerWidth+1')
                save(manager,'manager-narrow-accepted-final.png')
                open_work(manager,entries['rejection'])
                expect(manager.get_by_text('rejected',exact=True)).to_be_visible()
                save(manager,'manager-narrow-rejected-final.png')
                (EVIDENCE/'browser-visual-results.json').write_text(json.dumps({'passed':True,
                    'read_only_domain_operations':True,'detail_breadcrumb':'Assigned work',
                    'retained_label_after_forwarding':True,'photos_decode':True,'narrow_horizontal_overflow':False},indent=2)+'\n')
                return
            collector, collector_token = login(browser, 'collector')
            entry = entries['acceptance']
            open_work(collector, entry)
            capture(collector, entry)
            expect(collector.get_by_text('Waiting for attachments', exact=True)).to_be_visible()
            expect(collector.get_by_role('button', name='Forward for review', exact=True)).to_have_count(0)
            save(collector, 'technician-pending-attachments.png')
            observations.append({'journey':'missing attachment remains pending', 'passed':True})

            complete_media(entry['work_id'])
            capture(collector, entry)
            expect(collector.get_by_text('Ready to forward', exact=True)).to_be_visible()
            capture(collector, entry)
            expect(collector.get_by_role('button', name='Forward for review', exact=True)).to_have_count(1)
            receipts = api(collector, collector_token, '/field-collection/work-items/' + entry['work_id'] + '/receipts').json()['data']
            assert len(receipts) == 1 and receipts[0]['submission_id'] is None
            receipt_id = receipts[0]['id']
            collector.get_by_role('button', name='Forward for review', exact=True).click()
            expect(collector.get_by_text('Awaiting separate review', exact=True)).to_be_visible()
            collector.get_by_role('button', name='View evidence', exact=True).click()
            dialog = collector.get_by_role('dialog', name='Field evidence for ' + entry['target_code'], exact=True)
            expect(dialog).to_be_visible()
            expect(dialog.get_by_role('button', name='Confirm review', exact=True)).to_have_count(0)
            denied = '/field-collection/work-items/' + entry['work_id'] + '/receipts/' + receipt_id + '/review'
            api(collector, collector_token, denied, body={'decision':'ACCEPT'}, expected=403)
            media = state()['entries'][0]['attachments'][0]
            dialog.get_by_role('button', name='View attachment ' + media['name'], exact=True).click()
            image = dialog.get_by_role('img', name='Retained field attachment ' + media['name'], exact=True)
            expect(image).to_be_visible()
            expect(image).to_have_js_property('naturalWidth', 48)
            detail = api(collector, collector_token, '/field-collection/work-items/' + entry['work_id'] + '/receipts/' + receipt_id).json()['data']
            retained = next(value for value in detail['media'] if value['name'] == media['name'])
            with collector.expect_download() as downloaded:
                dialog.get_by_role('link', name='Download ' + media['name'], exact=True).click()
            download = artifacts / 'retained-field-photo.png'
            downloaded.value.save_as(str(download))
            assert hashlib.sha256(download.read_bytes()).hexdigest() == retained['content_sha256']
            save(collector, 'technician-retained-evidence.png')
            collector.keyboard.press('Escape')
            expect(dialog).not_to_be_visible()
            blob_state = collector.evaluate('window.__fieldBlobState')
            assert blob_state['created'] >= 1 and blob_state['revoked'] >= 1
            collector.reload(); collector.wait_for_load_state('networkidle')
            expect(collector.get_by_text('Awaiting separate review', exact=True)).to_be_visible()
            observations.append({'journey':'retry is idempotent; forward persists; collector cannot approve; retained bytes match',
                'passed':True, 'receipt_count':len(receipts), 'blob_urls_revoked':blob_state['revoked']})

            observer, observer_token = login(browser, 'observer')
            observer.goto(ORIGIN + '/field-collection'); observer.wait_for_load_state('networkidle')
            expect(observer.get_by_text('No collection assignments', exact=True)).to_be_visible()
            observer.goto(ORIGIN + '/field-collection/' + entry['work_id']); observer.wait_for_load_state('networkidle')
            expect(observer.get_by_role('heading', name='Field collection: ' + entry['target_code'], exact=True)).to_have_count(0)
            expect(observer.get_by_role('button', name='View evidence', exact=True)).to_have_count(0)
            api(observer, observer_token, '/field-collection/work-items/' + entry['work_id'], expected=404)
            response = observer.request.patch(ORIGIN + '/api/v1/field-collection/connections/' + entry['connection_id'],
                headers={'Authorization':'Bearer ' + observer_token}, data={'active':False})
            assert response.status == 200
            observations.append({'journey':'unassigned administrator sees no work; authorized connection pause', 'passed':True})

            manager, _manager_token = login(browser, 'reviewer')
            open_work(manager, entry)
            expect(manager.get_by_text('Collection is paused. Assigned staff can still view retained evidence.', exact=True)).to_be_visible()
            expect(manager.get_by_role('button', name='Retrieve submission', exact=True)).to_have_count(0)
            manager.get_by_role('button', name='View evidence', exact=True).click()
            review_dialog = manager.get_by_role('dialog', name='Field evidence for ' + entry['target_code'], exact=True)
            expect(review_dialog.get_by_role('button', name='Confirm review', exact=True)).to_be_disabled()
            review_dialog.get_by_role('combobox', name=re.compile(r'^Review decision')).click()
            manager.get_by_role('option', name='Accept field position', exact=True).click()
            review_dialog.get_by_role('textbox', name='Review note', exact=True).fill('Reviewed retained position and photographs in the disposable browser pilot.')
            save(manager, 'manager-review-confirmation.png')
            review_dialog.get_by_role('button', name='Confirm review', exact=True).click()
            expect(manager.get_by_text('Field position accepted.', exact=True)).to_be_visible()
            manager.reload(); manager.wait_for_load_state('networkidle')
            expect(manager.get_by_text('accepted', exact=True)).to_be_visible()
            manager.set_viewport_size({'width':390, 'height':844})
            assert not manager.evaluate('Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)>innerWidth+1')
            save(manager, 'manager-narrow-accepted.png')
            manager.set_viewport_size({'width':1280, 'height':900})
            observations.append({'journey':'assigned manager reviews while transfer is paused; acceptance survives reload; narrow layout', 'passed':True})

            rejection = entries['rejection']
            open_work(collector, rejection)
            capture(collector, rejection)
            expect(collector.get_by_text('Ready to forward', exact=True)).to_be_visible()
            collector.get_by_role('button', name='Forward for review', exact=True).click()
            expect(collector.get_by_text('Awaiting separate review', exact=True)).to_be_visible()
            open_work(manager, rejection)
            manager.get_by_role('button', name='View evidence', exact=True).click()
            review_dialog = manager.get_by_role('dialog', name='Field evidence for ' + rejection['target_code'], exact=True)
            expect(review_dialog).to_be_visible()
            review_dialog.get_by_role('combobox', name=re.compile(r'^Review decision')).click()
            manager.get_by_role('option', name='Reject field position', exact=True).click()
            review_dialog.get_by_role('textbox', name='Review note', exact=True).fill('Survey this position again; rejected in the disposable pilot.')
            review_dialog.get_by_role('button', name='Confirm review', exact=True).click()
            expect(manager.get_by_text('Field position rejected.', exact=True)).to_be_visible()
            manager.reload(); manager.wait_for_load_state('networkidle')
            expect(manager.get_by_text('rejected', exact=True)).to_be_visible()
            save(manager, 'manager-rejected-evidence.png')
            observations.append({'journey':'separate rejection persists after reload', 'passed':True})

            (EVIDENCE / 'browser-results.json').write_text(json.dumps({'journeys':observations,
                'failures':0, 'skipped':0, 'browser':browser.version, 'headless':True,
                'real_login_and_backend':True, 'controlled_source_provider':True,
                'raw_traces_private':True, 'physical_device_or_live_central_claimed':False}, indent=2) + '\n')
        finally:
            for record in contexts:
                name, context = record['name'], record['context']
                try:
                    if record['tracing']:
                        context.tracing.stop(path=str(artifacts / (name + ('-visual-trace.zip' if VISUAL else '-trace.zip'))))
                except Exception as error:  # noqa: BLE001 -- record cleanup type without masking the primary failure or logging credentials
                    observations.append({'cleanup':name, 'error_type':type(error).__name__})
                finally:
                    context.close()
            browser.close()
            (EVIDENCE / (LABEL+'-http-statuses.json')).write_text(json.dumps(requests, indent=2) + '\n')
            (EVIDENCE / (LABEL+'-origin-control.json')).write_text(json.dumps({'allowed_browser_origin':ORIGIN,
                'blocked_external_hosts':sorted({value for value in blocked if value}),
                'api_responses_only_from_test_origin':all(not value['path'].startswith('http') for value in requests)}, indent=2) + '\n')
            if sys.platform == 'win32':
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


if __name__ == '__main__':
    buffer = io.StringIO()
    started = time.monotonic()
    code = 0
    try:
        with redirect_stdout(buffer), redirect_stderr(buffer):
            main()
    except Exception:  # noqa: BLE001 -- sanitize every unexpected browser traceback before exporting diagnostics
        buffer.write(traceback.format_exc())
        code = 1
    value = buffer.getvalue()
    for secret in SECRETS:
        value = value.replace(secret, '[REDACTED]')
    (EVIDENCE / (LABEL+'-tests.txt')).write_text(value, encoding='utf-8')
    record = {'exit_code':code, 'duration_seconds':round(time.monotonic()-started,3), 'raw_traces_private':True}
    (EVIDENCE / (LABEL+'-stage.json')).write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record))
    raise SystemExit(code)
