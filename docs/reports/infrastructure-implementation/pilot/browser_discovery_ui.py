#!/usr/bin/env python3
"""Actual assigned scan UI/API journeys; only provider transport is controlled."""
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

EVIDENCE = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-4B.19'
INFO = json.loads((ROOT / '.if-tools/discovery-ui/current.json').read_text())
PRIVATE = Path(INFO['private'])
ACCOUNTS = json.loads((PRIVATE / 'browser-credentials.json').read_text())
SECRETS = [ACCOUNTS['secret_key']] + [value['password'] for value in ACCOUNTS['accounts'].values()]
ORIGIN = 'http://127.0.0.1:5178'
STATE = PRIVATE / 'provider-state.json'
if sys.argv[1:] not in ([], ['--visual-check']):
    raise RuntimeError('Unknown browser mode.')
VISUAL = sys.argv[1:] == ['--visual-check']
LABEL = 'browser-visual' if VISUAL else 'browser'


def provider_failure(value):
    state = json.loads(STATE.read_text())
    for entry in state['entries']:
        if entry['case'] == 'rejection':
            entry['provider_failure'] = value
    temporary = PRIVATE / 'provider-state.next'
    temporary.write_text(json.dumps(state, indent=2)+'\n')
    os.replace(temporary, STATE)


def main():
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    screenshots = EVIDENCE / 'screenshots'
    screenshots.mkdir(exist_ok=True)
    artifacts = PRIVATE / 'discovery-artifacts'
    artifacts.mkdir(exist_ok=True)
    entry = next(value for value in json.loads(STATE.read_text())['entries'] if value['case']=='rejection')
    work, connection = entry['work_id'], entry['connection_id']
    path = '/field-collection/'+work+'/discovery'
    contexts, requests, blocked, journeys, tokens = [], [], [], [], []
    created = []

    def login(browser, name):
        context = browser.new_context(viewport={'width':1280,'height':900},color_scheme='light')
        record = {'name':name,'context':context,'tracing':False}
        contexts.append(record)
        def allow(route):
            if route.request.url.startswith(ORIGIN+'/'):
                route.continue_()
            else:
                blocked.append(urlsplit(route.request.url).hostname)
                route.abort()
        def response(response):
            if '/api/' not in response.url:
                return
            requests.append({'path':response.url.split('?',1)[0].removeprefix(ORIGIN),
                'method':response.request.method,'status':response.status})
            if response.url.endswith('/claim') and response.status==200:
                lease=response.json()['data'].get('lease')
                if lease:
                    tokens.append(lease['token']); SECRETS.append(lease['token'])
        context.route('**/*',allow)
        context.on('response',response)
        page=context.new_page(); page.set_default_timeout(30000)
        page.goto(ORIGIN+path); page.wait_for_load_state('networkidle')
        (artifacts/(name+'-login-dom.html')).write_text(page.content(),encoding='utf-8')
        account=ACCOUNTS['accounts'][name]
        page.get_by_label('Email Address',exact=True).fill(account['email'])
        page.get_by_label('Password',exact=True).fill(account['password'])
        with page.expect_response(lambda response:response.url.endswith('/auth/login') and response.request.method=='POST') as result:
            page.get_by_role('button',name='Sign In to Opsyn',exact=True).click()
        assert result.value.status==200, 'Synthetic real UI login was refused.'
        token=result.value.json()['data']['access_token']; SECRETS.append(token)
        page.wait_for_url(lambda url:not urlsplit(url).path.endswith('/login'))
        context.tracing.start(screenshots=True,snapshots=True,sources=False); record['tracing']=True
        page.goto(ORIGIN+path); page.wait_for_load_state('networkidle')
        return page,token

    def api(page,token,suffix,*,method='GET',body=None,expected=200):
        response=page.request.fetch(ORIGIN+'/api/v1/field-collection'+suffix,method=method,
            headers={'Authorization':'Bearer '+token},data=body)
        requests.append({'path':'/api/v1/field-collection'+suffix,'method':method,'status':response.status,'direct':True})
        assert response.status==expected, 'Unexpected API status '+str(response.status)+' at '+suffix
        return response

    def fresh(page):
        page.reload(); page.wait_for_load_state('networkidle')
        expect(page.get_by_role('heading',name='Submission scans: '+entry['target_code'],exact=True)).to_be_visible()

    def start(page):
        page.goto(ORIGIN+path); page.wait_for_load_state('networkidle')
        with page.expect_response(lambda response:response.url.endswith('/discovery-jobs') and response.request.method=='POST') as result:
            page.get_by_role('button',name='Start a submission scan',exact=True).click()
        assert result.value.status==201
        identifier=result.value.json()['data']['id']; created.append(identifier)
        page.wait_for_url(ORIGIN+path+'/'+identifier)
        expect(page.get_by_role('heading',name='Ready for next step',exact=True)).to_be_visible()
        return identifier

    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(headless=True)
        admin,admin_token=None,None
        try:
            collector,collector_token=login(browser,'collector')
            if VISUAL:
                prior = json.loads((EVIDENCE/'browser-results.json').read_text())
                collector.goto(ORIGIN+path+'/'+prior['jobs'][0]); collector.wait_for_load_state('networkidle')
                expect(collector.get_by_text('Submission scans',exact=True)).to_be_visible()
                expect(collector.get_by_role('heading',name='Scan complete',exact=True)).to_be_visible()
                collector.screenshot(path=str(screenshots/'collector-completed-scan-final.png'),full_page=True)
                collector.set_viewport_size({'width':390,'height':844})
                collector.get_by_role('heading',name='Submission scans: '+entry['target_code'],exact=True).scroll_into_view_if_needed()
                assert not collector.evaluate('Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)>innerWidth+1')
                collector.screenshot(path=str(screenshots/'collector-phone-scan-final.png'),full_page=True)
                (EVIDENCE/'browser-visual-results.json').write_text(json.dumps({'passed':True,
                    'read_only_domain_operations':True,'detail_label':'Submission scans','narrow_overflow':False},indent=2)+'\n')
                return
            first=start(collector)
            collector.get_by_role('button',name='Run one retrieval step',exact=True).click()
            expect(collector.get_by_text('1 of at most 50',exact=True)).to_be_visible()
            before=len([row for row in requests if row['method']=='POST' and row['path'].endswith('/claim')])
            fresh(collector)
            expect(collector.get_by_role('heading',name='Ready for next step',exact=True)).to_be_visible()
            assert len([row for row in requests if row['method']=='POST' and row['path'].endswith('/claim')])==before
            collector.get_by_role('button',name='Run one retrieval step',exact=True).click()
            expect(collector.get_by_role('heading',name='Scan complete',exact=True)).to_be_visible()
            fresh(collector)
            expect(collector.get_by_role('heading',name='Scan complete',exact=True)).to_be_visible()
            expect(collector.get_by_role('button',name='Run one retrieval step',exact=True)).to_have_count(0)
            expect(collector.get_by_text(re.compile('it has not been approved by completing this scan'))).to_be_visible()
            collector.screenshot(path=str(screenshots/'collector-completed-scan.png'),full_page=True)
            collector.set_viewport_size({'width':390,'height':844})
            collector.get_by_role('heading',name='Submission scans: '+entry['target_code'],exact=True).scroll_into_view_if_needed()
            assert not collector.evaluate('Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)>innerWidth+1')
            collector.screenshot(path=str(screenshots/'collector-phone-scan.png'),full_page=True)
            collector.set_viewport_size({'width':1280,'height':900})
            listed=api(collector,collector_token,'/work-items/'+work+'/discovery-jobs').text()
            assert 'lease_token' not in listed and all(token not in listed for token in tokens)
            assert collector.evaluate('(tokens)=>tokens.every(t=>!JSON.stringify(localStorage).includes(t)&&!JSON.stringify(sessionStorage).includes(t)&&!location.href.includes(t)&&!document.body.textContent.includes(t))',tokens)
            journeys.append({'journey':'one explicit step per click; discovered evidence; finite completion and stable URL survive reload; no persisted lease','passed':True})

            second=start(collector)
            admin,admin_token=login(browser,'observer')
            api(admin,admin_token,'/work-items/'+work+'/discovery-jobs',expected=404)
            reviewer,reviewer_token=login(browser,'reviewer')
            for suffix,method,body in (('/discovery-jobs','GET',None),('/discovery-jobs/'+second,'GET',None),
                ('/discovery-jobs/'+second+'/claim','POST',{}),('/discovery-jobs/'+second+'/cancel','POST',{})):
                api(reviewer,reviewer_token,'/work-items/'+work+suffix,method=method,body=body,expected=403)
            expect(reviewer.get_by_role('button',name='Start a submission scan',exact=True)).to_have_count(0)
            reviewer.screenshot(path=str(screenshots/'reviewer-cannot-operate-scans.png'),full_page=True)
            api(admin,admin_token,'/connections/'+connection,method='PATCH',body={'active':False})
            collector.get_by_role('button',name='Refresh scans',exact=True).click()
            expect(collector.get_by_text('Collection transfer is unavailable. You can still check and cancel your retained scans.',exact=True)).to_be_visible()
            expect(collector.get_by_role('button',name='Run one retrieval step',exact=True)).to_be_disabled()
            collector.get_by_role('button',name='Cancel scan',exact=True).click()
            expect(collector.get_by_role('dialog',name='Cancel this submission scan?',exact=True)).to_be_visible()
            collector.screenshot(path=str(screenshots/'collector-paused-cancel-confirmation.png'),full_page=True)
            collector.get_by_role('button',name='Confirm cancellation',exact=True).click()
            expect(collector.get_by_role('heading',name='Scan cancelled',exact=True)).to_be_visible()
            fresh(collector)
            expect(collector.get_by_role('heading',name='Scan cancelled',exact=True)).to_be_visible()
            api(admin,admin_token,'/connections/'+connection,method='PATCH',body={'active':True})
            journeys.append({'journey':'current separate reviewer and unassigned admin denied; paused transfer retains status and explicit persisted cancellation','passed':True})

            third=start(collector)
            provider_failure(True)
            collector.get_by_role('button',name='Run one retrieval step',exact=True).click()
            expect(collector.get_by_role('heading',name='Waiting to retry',exact=True)).to_be_visible()
            expect(collector.get_by_text('Retry after',exact=True)).to_be_visible()
            collector.get_by_role('button',name='Run one retrieval step',exact=True).click()
            expect(collector.get_by_role('alert')).to_contain_text('not due yet')
            expect(collector.get_by_role('heading',name='Waiting to retry',exact=True)).to_be_visible()
            collector.screenshot(path=str(screenshots/'collector-retry-not-due.png'),full_page=True)
            collector.get_by_role('button',name='Cancel scan',exact=True).click()
            collector.get_by_role('button',name='Confirm cancellation',exact=True).click()
            expect(collector.get_by_role('heading',name='Scan cancelled',exact=True)).to_be_visible()
            journeys.append({'journey':'provider failure records sanitized retry; early retry denied; no automatic loop or false completion; cancellation remains available','passed':True})
            (EVIDENCE/'browser-results.json').write_text(json.dumps({'journeys':journeys,'failures':0,'skipped':0,
                'work_id':work,'jobs':[first,second,third],'database':INFO['database'],'browser':browser.version,
                'real_login_backend_database':True,'controlled_provider_transport':True,'lease_tokens_persisted':False,
                'narrow_overflow':False,'physical_client_claimed':False},indent=2)+'\n')
        finally:
            provider_failure(False)
            if admin is not None and admin_token is not None:
                api(admin,admin_token,'/connections/'+connection,method='PATCH',body={'active':True})
            for record in contexts:
                try:
                    if record['tracing']:
                        record['context'].tracing.stop(path=str(artifacts/(record['name']+('-visual-trace.zip' if VISUAL else '-trace.zip'))))
                finally:
                    record['context'].close()
            browser.close()
            (EVIDENCE/(LABEL+'-http-statuses.json')).write_text(json.dumps(requests,indent=2)+'\n')
            (EVIDENCE/(LABEL+'-origin-control.json')).write_text(json.dumps({'allowed_origin':ORIGIN,
                'blocked_external_hosts':sorted({value for value in blocked if value}),
                'api_responses_only_from_test_origin':all(not row['path'].startswith('http') for row in requests)},indent=2)+'\n')
            if sys.platform=='win32':
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


if __name__=='__main__':
    buffer=io.StringIO(); started=time.monotonic(); code=0
    try:
        with redirect_stdout(buffer),redirect_stderr(buffer):
            main()
    except Exception:  # noqa: BLE001 -- export sanitized diagnostics; raw auth traces remain private
        buffer.write(traceback.format_exc()); code=1
    output=buffer.getvalue()
    for secret in SECRETS:
        output=output.replace(secret,'[REDACTED]')
    (EVIDENCE/(LABEL+'-tests.txt')).write_text(output,encoding='utf-8')
    result={'exit_code':code,'duration_seconds':round(time.monotonic()-started,3),'raw_traces_private':True}
    (EVIDENCE/(LABEL+'-stage.json')).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result)); raise SystemExit(code)
