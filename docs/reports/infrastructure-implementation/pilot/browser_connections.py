#!/usr/bin/env python3
"""Real connection UI/API/DB journeys; credentials and traces stay private."""
import io
import json
import re
import sys
import time
import traceback
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / '.if-tools/python-browser'))
import prepare_connections_browser as fixture
from playwright.sync_api import expect, sync_playwright

EVIDENCE = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-4B.18'
PRIVATE = fixture.PRIVATE
ACCOUNTS = json.loads((PRIVATE / 'browser-credentials.json').read_text())
SECRETS = [ACCOUNTS['secret_key']] + [value['password'] for value in ACCOUNTS['accounts'].values()]
ORIGIN = 'http://127.0.0.1:5178'
PATH = '/field-collection/connections'
PROFILE = 'central-administration-pilot'
if sys.argv[1:] not in ([], ['--visual-check']):
    raise RuntimeError('Unknown browser journey mode.')
VISUAL = sys.argv[1:] == ['--visual-check']
LABEL = 'browser-visual' if VISUAL else 'browser'


def main():
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    screenshots = EVIDENCE / 'screenshots'
    screenshots.mkdir(exist_ok=True)
    artifacts = PRIVATE / 'connections-artifacts'
    artifacts.mkdir(exist_ok=True)
    contexts, requests, blocked, journeys = [], [], [], []

    def login(browser, name):
        context = browser.new_context(viewport={'width':1280, 'height':900}, color_scheme='light')
        record = {'name':name, 'context':context, 'tracing':False}
        contexts.append(record)
        def allow(route):
            if route.request.url.startswith(ORIGIN + '/'):
                route.continue_()
            else:
                blocked.append(urlsplit(route.request.url).hostname)
                route.abort()
        context.route('**/*', allow)
        context.on('response', lambda response: requests.append({'path':response.url.split('?',1)[0].removeprefix(ORIGIN),
            'method':response.request.method,'status':response.status}) if '/api/' in response.url else None)
        page = context.new_page()
        page.set_default_timeout(30000)
        page.goto(ORIGIN + PATH)
        page.wait_for_load_state('networkidle')
        (artifacts / (name+'-login-dom.html')).write_text(page.content(),encoding='utf-8')
        account = ACCOUNTS['accounts'][name]
        page.get_by_label('Email Address',exact=True).fill(account['email'])
        page.get_by_label('Password',exact=True).fill(account['password'])
        with page.expect_response(lambda response: response.url.endswith('/auth/login') and response.request.method=='POST') as response:
            page.get_by_role('button',name='Sign In to Opsyn',exact=True).click()
        assert response.value.status==200, 'Real synthetic UI login was denied.'
        token=response.value.json()['data']['access_token']
        SECRETS.append(token)
        page.wait_for_url(lambda url: not urlsplit(url).path.endswith('/login'))
        context.tracing.start(screenshots=True,snapshots=True,sources=False)
        record['tracing']=True
        page.goto(ORIGIN+PATH)
        page.wait_for_load_state('networkidle')
        return page,token

    def api(page,token,suffix,*,method='GET',body=None,expected=200):
        response=page.request.fetch(ORIGIN+'/api/v1/field-collection'+suffix,method=method,
            headers={'Authorization':'Bearer '+token},data=body)
        requests.append({'path':'/api/v1/field-collection'+suffix,'method':method,'status':response.status,'direct':True})
        assert response.status==expected, 'Unexpected HTTP status: '+str(response.status)+' at '+suffix
        assert all(secret not in response.text() for secret in SECRETS)
        if expected<300:
            assert response.headers.get('cache-control')=='no-store'
        return response

    def select(page):
        page.get_by_role('combobox',name=re.compile(r'^Approved server profile')).click()
        page.get_by_role('option',name='Central administration pilot — project 7',exact=True).click()

    def fresh(page):
        page.reload(); page.wait_for_load_state('networkidle')
        expect(page.get_by_role('heading',name='Collection connections',exact=True)).to_be_visible()

    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(headless=True)
        try:
            admin,admin_token=login(browser,'observer')
            expect(admin.get_by_role('combobox',name=re.compile(r'^Approved server profile'))).to_be_visible()
            expect(admin.get_by_role('textbox')).to_have_count(0)
            if VISUAL:
                admin.get_by_role('heading',name='Collection connections',exact=True).scroll_into_view_if_needed()
                admin.screenshot(path=str(screenshots/'admin-connections-desktop-final.png'),full_page=True)
                admin.set_viewport_size({'width':390,'height':844})
                admin.get_by_role('heading',name='Collection connections',exact=True).scroll_into_view_if_needed()
                assert not admin.evaluate('Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)>innerWidth+1')
                admin.screenshot(path=str(screenshots/'admin-connections-phone-final.png'),full_page=True)
                admin.set_viewport_size({'width':1280,'height':900})
                admin.get_by_role('button',name='Pause transfer for '+PROFILE,exact=True).click()
                expect(admin.get_by_role('dialog',name='Pause collection transfer?',exact=True)).to_be_visible()
                admin.screenshot(path=str(screenshots/'admin-pause-confirmation-final.png'),full_page=True)
                admin.get_by_role('dialog').get_by_role('button',name='Cancel',exact=True).click()
                fixture.verify(scoped=True)
                (EVIDENCE/'browser-visual-results.json').write_text(json.dumps({'passed':True,
                    'read_only_domain_operations':True,'narrow_overflow':False,'confirmed_transfer_not_mutated':True},indent=2)+'\n')
                return
            select(admin)
            admin.get_by_role('button',name='Create or reuse connection',exact=True).click()
            expect(admin.get_by_text('Collection connection created.',exact=True)).to_be_visible()
            created=api(admin,admin_token,'/connections',method='POST',body={'profile_id':PROFILE},expected=201).json()['data']
            assert created['reused'] is True and created['active'] is True
            connection=created['id']
            admin.get_by_role('button',name='Pause transfer for '+PROFILE,exact=True).click()
            dialog=admin.get_by_role('dialog',name='Pause collection transfer?',exact=True)
            expect(dialog).to_be_visible()
            assert api(admin,admin_token,'/connections').json()['data']
            assert next(row for row in api(admin,admin_token,'/connections').json()['data'] if row['id']==connection)['active'] is True
            admin.screenshot(path=str(screenshots/'admin-pause-confirmation.png'),full_page=True)
            dialog.get_by_role('button',name='Confirm pause',exact=True).click()
            expect(admin.get_by_text('Collection transfer paused. Retained evidence remains available.',exact=True)).to_be_visible()
            fresh(admin)
            expect(admin.get_by_role('button',name='Enable transfer for '+PROFILE,exact=True)).to_be_enabled()
            select(admin)
            admin.get_by_role('button',name='Create or reuse connection',exact=True).click()
            expect(admin.get_by_text('Existing connection reused. Transfer state is unchanged.',exact=True)).to_be_visible()
            reused=api(admin,admin_token,'/connections',method='POST',body={'profile_id':PROFILE},expected=201).json()['data']
            assert reused['id']==connection and reused['active'] is False and reused['reused'] is True
            admin.get_by_role('button',name='Enable transfer for '+PROFILE,exact=True).click()
            admin.get_by_role('dialog',name='Enable collection transfer?',exact=True).get_by_role('button',name='Confirm enable',exact=True).click()
            expect(admin.get_by_text('Collection transfer enabled.',exact=True)).to_be_visible()
            fresh(admin)
            expect(admin.get_by_role('button',name='Pause transfer for '+PROFILE,exact=True)).to_be_enabled()
            journeys.append({'journey':'approved create/reuse/pause/reuse-without-reactivation/enable persists after reload','passed':True})

            # A removed approved profile can still be paused but cannot resume transfer.
            legacy='retired-administration-pilot'
            admin.get_by_role('button',name='Pause transfer for '+legacy,exact=True).click()
            admin.get_by_role('dialog').get_by_role('button',name='Confirm pause',exact=True).click()
            expect(admin.get_by_role('button',name='Enable transfer for '+legacy,exact=True)).to_be_disabled()
            legacy_id=json.loads(fixture.STATE.read_text())['legacy_connection']
            api(admin,admin_token,'/connections/'+legacy_id,method='PATCH',body={'active':True},expected=404)
            api(admin,admin_token,'/connections',method='POST',body={'profile_id':'unapproved-profile'},expected=404)
            api(admin,admin_token,'/connections',method='POST',body={'profile_id':PROFILE,'base_url':'https://unapproved.test'},expected=422)
            work=json.loads((PRIVATE/'provider-state.json').read_text())['entries'][0]['work_id']
            api(admin,admin_token,'/work-items/'+work,expected=404)
            journeys.append({'journey':'removed mapping and arbitrary origin denied; unassigned admin cannot read assigned work','passed':True})
            admin.screenshot(path=str(screenshots/'admin-connections-desktop.png'),full_page=True)
            admin.set_viewport_size({'width':390,'height':844})
            assert not admin.evaluate('Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)>innerWidth+1')
            admin.screenshot(path=str(screenshots/'admin-connections-phone.png'),full_page=True)

            staff,staff_token=login(browser,'collector')
            expect(staff.get_by_text('Connection administration requires permission from your administrator.',exact=True)).to_be_visible()
            expect(staff.get_by_role('combobox')).to_have_count(0)
            for suffix,method,body in (('/profiles','GET',None),('/connections','GET',None),('/connections','POST',{'profile_id':PROFILE}),('/connections/'+connection,'PATCH',{'active':False})):
                api(staff,staff_token,suffix,method=method,body=body,expected=403)
            staff.screenshot(path=str(screenshots/'staff-denied.png'),full_page=True)
            journeys.append({'journey':'unauthorized actual UI and direct profile/list/create/transfer requests are denied','passed':True})

            fixture.permission('grant')
            staff.get_by_role('button',name='Refresh connections',exact=True).click()
            expect(staff.get_by_role('combobox',name=re.compile(r'^Approved server profile'))).to_be_visible()
            expect(staff.get_by_role('button',name='Pause transfer for '+PROFILE,exact=True)).to_be_visible()
            api(staff,staff_token,'/profiles')
            fixture.permission('restore')
            staff.get_by_role('button',name='Refresh connections',exact=True).click()
            expect(staff.get_by_text('Connection administration requires permission from your administrator.',exact=True)).to_be_visible()
            expect(staff.get_by_role('combobox')).to_have_count(0)
            expect(staff.get_by_text('Central administration pilot',exact=True)).to_have_count(0)
            expect(staff.get_by_text('https://central.test',exact=True)).to_have_count(0)
            expect(staff.get_by_role('button',name='Pause transfer for '+PROFILE,exact=True)).to_have_count(0)
            staff.screenshot(path=str(screenshots/'staff-revoked-no-cached-data.png'),full_page=True)
            journeys.append({'journey':'explicit existing RBAC override grants staff access; revocation hides prior cached metadata','passed':True})
            fixture.verify()
            (EVIDENCE/'browser-results.json').write_text(json.dumps({'journeys':journeys,'failures':0,'skipped':0,
                'real_login_backend_and_database':True,'controlled_provider_transport':True,'browser':browser.version,
                'headless':True,'narrow_overflow':False,'physical_client_claimed':False},indent=2)+'\n')
        finally:
            fixture.permission('restore')
            for record in contexts:
                try:
                    if record['tracing']:
                        record['context'].tracing.stop(path=str(artifacts/(record['name']+('-visual-trace.zip' if VISUAL else '-trace.zip'))))
                finally:
                    record['context'].close()
            browser.close()
            (EVIDENCE/(LABEL+'-http-statuses.json')).write_text(json.dumps(requests,indent=2)+'\n')
            (EVIDENCE/(LABEL+'-origin-control.json')).write_text(json.dumps({'allowed_browser_origin':ORIGIN,
                'blocked_external_hosts':sorted({value for value in blocked if value}),
                'api_responses_only_from_test_origin':all(not row['path'].startswith('http') for row in requests)},indent=2)+'\n')
            if sys.platform=='win32':
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


if __name__=='__main__':
    buffer=io.StringIO()
    started=time.monotonic()
    code=0
    try:
        with redirect_stdout(buffer),redirect_stderr(buffer):
            main()
    except Exception:  # noqa: BLE001 -- export only sanitized diagnostics
        buffer.write(traceback.format_exc())
        code=1
    output=buffer.getvalue()
    for secret in SECRETS:
        output=output.replace(secret,'[REDACTED]')
    (EVIDENCE/(LABEL+'-tests.txt')).write_text(output,encoding='utf-8')
    record={'exit_code':code,'duration_seconds':round(time.monotonic()-started,3),'raw_traces_private':True}
    (EVIDENCE/(LABEL+'-stage.json')).write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps(record))
    raise SystemExit(code)
