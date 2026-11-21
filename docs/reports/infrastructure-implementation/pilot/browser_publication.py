#!/usr/bin/env python3
"""Real UI/login/managed-host/ODK publication and uncertain-response recovery."""
import importlib.util
import io
import json
import re
import sys
import time
import traceback
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'.if-tools/python-browser'))
from playwright.sync_api import expect, sync_playwright

EVIDENCE = ROOT/'docs/reports/infrastructure-implementation/evidence/IF-4B.20B'
INFO = json.loads((ROOT/'.if-tools/publication-browser/current.json').read_text())
PRIVATE = Path(INFO['private'])
ACCOUNTS = json.loads((PRIVATE/'browser-credentials.json').read_text())
SECRETS = [ACCOUNTS['secret_key']]+[value['password'] for value in ACCOUNTS['accounts'].values()]
ORIGIN = 'http://127.0.0.1:5178'
PATH = '/field-collection/publications'
if sys.argv[1:] not in ([], ['--resume-authority'], ['--visual-check']):
    raise RuntimeError('Unknown publication browser mode.')
VISUAL = sys.argv[1:] == ['--visual-check']
RESUME = bool(sys.argv[1:])
LABEL = 'browser-visual' if VISUAL else 'browser'
spec = importlib.util.spec_from_file_location('recovery_sql',Path(__file__).with_name('rehearse_recovery.py'))
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


def permission(active):
    database = INFO['database']
    assert re.fullmatch(r'if_publication_[0-9a-f]{16}',database)
    actor = str(UUID(ACCOUNTS['accounts']['reviewer']['id']))
    value = 'true' if active else 'false'
    recovery.sql(database,f"""UPDATE role_feature_overrides SET is_granted={value}
        WHERE feature_key='forms.admin' AND (tenant_id,role_id) IN
        (SELECT tenant_id,role_id FROM users WHERE id='{actor}')""")


def main():
    if sys.platform=='win32':
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    screenshots = EVIDENCE/'screenshots'
    screenshots.mkdir(exist_ok=True)
    artifacts = PRIVATE/'publication-artifacts'
    artifacts.mkdir(exist_ok=True)
    contexts,requests,blocked,journeys = [],[],[],[]

    def login(browser,name):
        context = browser.new_context(viewport={'width':1280,'height':900},color_scheme='light')
        record = {'name':name,'context':context,'tracing':False}
        contexts.append(record)
        def allow(route):
            if route.request.url.startswith(ORIGIN+'/'):
                route.continue_()
            else:
                blocked.append(urlsplit(route.request.url).hostname)
                route.abort()
        context.route('**/*',allow)
        context.on('response',lambda response:requests.append({'path':response.url.split('?',1)[0].removeprefix(ORIGIN),
            'method':response.request.method,'status':response.status}) if '/api/' in response.url else None)
        page=context.new_page(); page.set_default_timeout(45000)
        page.goto(ORIGIN+PATH); page.wait_for_load_state('networkidle')
        (artifacts/(name+'-login-dom.html')).write_text(page.content(),encoding='utf-8')
        account=ACCOUNTS['accounts'][name]
        page.get_by_label('Email Address',exact=True).fill(account['email'])
        page.get_by_label('Password',exact=True).fill(account['password'])
        with page.expect_response(lambda response:response.url.endswith('/auth/login') and response.request.method=='POST') as result:
            page.get_by_role('button',name='Sign In to Opsyn',exact=True).click()
        assert result.value.status==200,'Real synthetic UI login was refused.'
        token=result.value.json()['data']['access_token']; SECRETS.append(token)
        page.wait_for_url(lambda url:not urlsplit(url).path.endswith('/login'))
        context.tracing.start(screenshots=True,snapshots=True,sources=False); record['tracing']=True
        page.goto(ORIGIN+PATH); page.wait_for_load_state('networkidle')
        return page,token

    def api(page,token,suffix,*,method='GET',body=None,expected=200):
        response=page.request.fetch(ORIGIN+'/api/v1/field-collection'+suffix,method=method,
            headers={'Authorization':'Bearer '+token},data=body)
        requests.append({'path':'/api/v1/field-collection'+suffix,'method':method,'status':response.status,'direct':True})
        assert response.status==expected,'Unexpected API status '+str(response.status)+' at '+suffix
        if expected<300:
            assert response.headers.get('cache-control')=='no-store'
        return response

    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(headless=True)
        try:
            publisher,token=login(browser,'reviewer')
            if RESUME:
                checkpoint=json.loads((EVIDENCE/'browser-recovery-checkpoint.json').read_text())
                assert checkpoint['initial_primary_flow_confirmed_before_peer_fixture_failure']
                identifier=checkpoint['publication_id']
                publisher.goto(ORIGIN+PATH+'/'+identifier); publisher.wait_for_load_state('networkidle')
                expect(publisher.get_by_role('heading',name='Publication confirmed',exact=True)).to_be_visible()
                publisher.reload(); publisher.wait_for_load_state('networkidle')
                expect(publisher.get_by_role('heading',name='Publication confirmed',exact=True)).to_be_visible()
                remote=json.loads((PRIVATE/'publication-provider.json').read_text())
                assert remote['creates']==1 and remote['posts']==1
                publisher.screenshot(path=str(screenshots/'publisher-confirmed-final.png'),full_page=True)
                publisher.set_viewport_size({'width':390,'height':844})
                publisher.get_by_role('heading',name='Collection form publications',exact=True).scroll_into_view_if_needed()
                assert not publisher.evaluate('Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)>innerWidth+1')
                publisher.screenshot(path=str(screenshots/'publisher-phone-confirmed-final.png'),full_page=True)
                publisher.set_viewport_size({'width':1280,'height':900})
                if VISUAL:
                    expect(publisher.get_by_text('Form publication',exact=True)).to_be_visible()
                    (EVIDENCE/'browser-visual-results.json').write_text(json.dumps({'passed':True,
                        'read_only_domain_operations':True,'detail_label':'Form publication','narrow_overflow':False},indent=2)+'\n')
                    return
                journeys.append({'journey':'retained initial real pinned prepare/uncertain write/retry proof; resumed confirmed UI after harness failure, without duplicate create','passed':True})
            else:
                expect(publisher.get_by_role('heading',name='Collection form publications',exact=True)).to_be_visible()
                expect(publisher.get_by_role('textbox')).to_have_count(0)
                publisher.get_by_role('combobox',name=re.compile(r'^Approved form export')).click()
                publisher.get_by_role('option',name='PCC deployment verification — version 1 (pcc-publication-pilot)',exact=True).click()
                expect(publisher.get_by_text(re.compile('^Exported fields:'))).to_be_visible()
                publisher.screenshot(path=str(screenshots/'publisher-approved-export.png'),full_page=True)
                with publisher.expect_response(lambda response:response.url.endswith('/field-collection/publications') and response.request.method=='POST') as prepared:
                    publisher.get_by_role('button',name='Prepare validated form',exact=True).click()
                assert prepared.value.status==201,'Pinned-validator preparation was refused.'
                identifier=prepared.value.json()['data']['id']
                assert prepared.value.json()['data']['status']=='PREPARED'
                publisher.wait_for_url(ORIGIN+PATH+'/'+identifier)
                expect(publisher.get_by_role('heading',name='Prepared; awaiting publication',exact=True)).to_be_visible()
                assert json.loads((PRIVATE/'publication-provider.json').read_text())['creates']==0
                api(publisher,token,'/publications',method='POST',body={'policy_id':'pcc-publication-pilot',
                    'idempotency_key':identifier,'allowed_field_keys':['arbitrary_export']},expected=422)
                publisher.get_by_role('button',name='Publish prepared form',exact=True).click()
                dialog=publisher.get_by_role('dialog',name='Publish this prepared form?',exact=True)
                expect(dialog).to_be_visible()
                assert json.loads((PRIVATE/'publication-provider.json').read_text())['creates']==0
                publisher.screenshot(path=str(screenshots/'publisher-explicit-confirmation.png'),full_page=True)
                dialog.get_by_role('button',name='Confirm publication',exact=True).click()
                expect(dialog.get_by_role('alert')).to_contain_text('unconfirmed')
                assert api(publisher,token,'/publications/'+identifier).json()['data']['status']=='PREPARED'
                assert json.loads((PRIVATE/'publication-provider.json').read_text())['creates']==1
                publisher.screenshot(path=str(screenshots/'publisher-uncertain-outcome.png'),full_page=True)
                dialog.get_by_role('button',name='Keep prepared',exact=True).click()
                publisher.reload(); publisher.wait_for_load_state('networkidle')
                expect(publisher.get_by_role('heading',name='Prepared; awaiting publication',exact=True)).to_be_visible()
                publisher.get_by_role('button',name='Publish prepared form',exact=True).click()
                publisher.get_by_role('dialog').get_by_role('button',name='Confirm publication',exact=True).click()
                expect(publisher.get_by_role('heading',name='Publication confirmed',exact=True)).to_be_visible()
                publisher.reload(); publisher.wait_for_load_state('networkidle')
                expect(publisher.get_by_role('heading',name='Publication confirmed',exact=True)).to_be_visible()
                expect(publisher.get_by_role('button',name='Publish prepared form',exact=True)).to_have_count(0)
                remote=json.loads((PRIVATE/'publication-provider.json').read_text())
                assert remote['creates']==1 and remote['posts']==1
                publisher.screenshot(path=str(screenshots/'publisher-confirmed.png'),full_page=True)
                publisher.set_viewport_size({'width':390,'height':844})
                publisher.get_by_role('heading',name='Collection form publications',exact=True).scroll_into_view_if_needed()
                assert not publisher.evaluate('Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)>innerWidth+1')
                publisher.screenshot(path=str(screenshots/'publisher-phone-confirmed.png'),full_page=True)
                publisher.set_viewport_size({'width':1280,'height':900})
                journeys.append({'journey':'real pinned prepare, separate confirm, uncertain remote create, same-intent retry, confirmed reload without duplicate create','passed':True})

            peer,peer_token=login(browser,'peer')
            own=api(peer,peer_token,'/publications').json()['data']
            assert identifier not in [row['id'] for row in own]
            api(peer,peer_token,'/publications/'+identifier,expected=404)
            api(peer,peer_token,'/publications/'+identifier+'/publish',method='POST',body={},expected=404)
            collector,collector_token=login(browser,'collector')
            for suffix in ('/publication-policies','/publications','/publications/'+identifier):
                api(collector,collector_token,suffix,expected=403)
            api(collector,collector_token,'/publications/'+identifier+'/publish',method='POST',body={},expected=403)
            expect(collector.get_by_role('combobox',name=re.compile(r'^Approved form export'))).to_have_count(0)
            collector.screenshot(path=str(screenshots/'collector-publication-denied.png'),full_page=True)
            journeys.append({'journey':'other authorized preparer sees no private intent; unauthorized collector read/publish denied','passed':True})

            permission(False)
            publisher.get_by_role('button',name='Refresh publications',exact=True).click()
            expect(publisher.get_by_role('alert')).to_be_visible()
            expect(publisher.get_by_role('heading',name='Publication confirmed',exact=True)).to_have_count(0)
            expect(publisher.get_by_text(remote['remote']['xmlFormId'],exact=True)).to_have_count(0)
            publisher.screenshot(path=str(screenshots/'publisher-revoked-no-cached-data.png'),full_page=True)
            permission(True)
            journeys.append({'journey':'actual role grant revocation removes previously displayed publication metadata; permission restored','passed':True})
            (EVIDENCE/'browser-results.json').write_text(json.dumps({'journeys':journeys,'failures':0,'skipped':0,
                'publication_id':identifier,'resumed_after_peer_fixture_failure':RESUME,'database':INFO['database'],'remote_creates':remote['creates'],
                'remote_posts':remote['posts'],'browser':browser.version,'real_login_and_managed_host':True,
                'actual_pinned_validator':True,'controlled_provider_transport':True,'narrow_overflow':False,
                'physical_client_or_live_central_claimed':False},indent=2)+'\n')
        finally:
            if not VISUAL:
                permission(True)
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
    except Exception:  # noqa: BLE001 -- export sanitized diagnostics only
        buffer.write(traceback.format_exc()); code=1
    output=buffer.getvalue()
    for secret in SECRETS:
        output=output.replace(secret,'[REDACTED]')
    (EVIDENCE/(LABEL+'-tests.txt')).write_text(output,encoding='utf-8')
    result={'exit_code':code,'duration_seconds':round(time.monotonic()-started,3),'raw_traces_private':True}
    (EVIDENCE/(LABEL+'-stage.json')).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result)); raise SystemExit(code)
