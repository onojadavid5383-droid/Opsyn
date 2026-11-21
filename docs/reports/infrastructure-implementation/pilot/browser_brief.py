"""Real assigned collector/reviewer UI; controlled source grant and lost response."""
import json
import os
from pathlib import Path
import sys
import time
import traceback
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'.if-tools/python-browser'))
from playwright.sync_api import expect, sync_playwright

EVIDENCE=ROOT/'docs/reports/infrastructure-implementation/evidence/IF-4B.22'
INFO=json.loads((ROOT/'.if-tools/brief-browser/current.json').read_text())
PRIVATE=Path(INFO['private'])
ACCOUNTS=json.loads((PRIVATE/'browser-credentials.json').read_text())
SECRETS=[ACCOUNTS['secret_key']]+[account['password'] for account in ACCOUNTS['accounts'].values()]
ORIGIN='http://127.0.0.1:5178'
STATE=PRIVATE/'provider-state.json'


def grant(enabled):
    state=json.loads(STATE.read_text())
    for entry in state['entries']:
        if entry['work_id']==INFO['work_id']:
            entry['form_granted']=enabled
    temporary=PRIVATE/'provider-state.next'
    temporary.write_text(json.dumps(state,indent=2)+'\n')
    os.replace(temporary,STATE)


def main():
    if sys.platform=='win32':
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    screenshots=EVIDENCE/'screenshots'
    screenshots.mkdir(exist_ok=True)
    artifacts=PRIVATE/'brief-artifacts'
    artifacts.mkdir(exist_ok=True)
    entry=next(row for row in json.loads(STATE.read_text())['entries'] if row['work_id']==INFO['work_id'])
    path='/field-collection/'+INFO['work_id']
    endpoint='/api/v1/field-collection/work-items/'+INFO['work_id']+'/deliveries'
    contexts,requests,blocked,journeys,failures=[],[],[],[],[]
    delivered=[]

    def login(browser,name):
        context=browser.new_context(viewport={'width':1280,'height':900},color_scheme='light')
        record={'context':context,'name':name,'tracing':False}
        contexts.append(record)

        def allow(route):
            if route.request.url.startswith(ORIGIN+'/'):
                route.continue_()
            else:
                blocked.append(urlsplit(route.request.url).hostname)
                route.abort()

        def response(value):
            if '/api/' in value.url:
                requests.append({'path':value.url.split('?',1)[0].removeprefix(ORIGIN),
                    'method':value.request.method,'status':value.status,
                    'test_origin':value.url.startswith(ORIGIN+'/')})

        context.route('**/*',allow)
        context.on('response',response)
        page=context.new_page()
        page.set_default_timeout(30000)
        page.goto(ORIGIN+path)
        page.wait_for_load_state('networkidle')
        account=ACCOUNTS['accounts'][name]
        page.get_by_label('Email Address',exact=True).fill(account['email'])
        page.get_by_label('Password',exact=True).fill(account['password'])
        with page.expect_response(lambda r:r.url.endswith('/auth/login') and r.request.method=='POST') as logged:
            page.get_by_role('button',name='Sign In to Opsyn',exact=True).click()
        assert logged.value.status==200, 'Synthetic UI login refused.'
        token=logged.value.json()['data']['access_token']
        SECRETS.append(token)
        page.wait_for_url(lambda url:not urlsplit(url).path.endswith('/login'))
        context.tracing.start(screenshots=True,snapshots=True,sources=False)
        record['tracing']=True
        page.goto(ORIGIN+path)
        page.wait_for_load_state('networkidle')
        return page,token

    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(headless=True)
        try:
            collector,_=login(browser,'collector')
            expect(collector.get_by_role('heading',name='Field collection: '+entry['target_code'],exact=True)).to_be_visible()
            assert not any(row['path']==endpoint and row['method']=='POST' for row in requests)
            keys=[]

            def lose_response(route):
                keys.append(route.request.post_data_json['idempotency_key'])
                response=route.fetch()
                assert response.status==201,'Actual assignment delivery failed before simulated response loss.'
                delivered.append(response.json()['data'])
                route.fulfill(status=503,json={'success':False,'detail':'The delivery response was interrupted. Retry this request.'})

            collector.route(ORIGIN+endpoint,lose_response)
            collector.get_by_role('button',name='Get collection instructions',exact=True).click()
            expect(collector.get_by_role('alert').filter(has_text='interrupted')).to_be_visible()
            expect(collector.get_by_text('Collection instructions checked.',exact=True)).to_have_count(0)
            collector.screenshot(path=str(screenshots/'collector-uncertain-response.png'),full_page=True)
            collector.unroute(ORIGIN+endpoint,lose_response)
            with collector.expect_response(lambda r:r.url.endswith(endpoint) and r.request.method=='POST') as repeated:
                collector.get_by_role('button',name='Retry collection instructions',exact=True).click()
            assert repeated.value.status==201
            data=repeated.value.json()['data']
            keys.append(repeated.value.request.post_data_json['idempotency_key'])
            assert keys[0]==keys[1] and data['id']==delivered[0]['id'] and data['reused']
            expect(collector.get_by_text('Collection instructions checked.',exact=True)).to_be_visible()
            panel=collector.get_by_role('region',name='Collection instructions',exact=True)
            expect(panel.get_by_text(entry['work_id'],exact=True)).to_be_visible()
            expect(panel.get_by_text(entry['target_code'],exact=True)).to_be_visible()
            expect(panel.get_by_text(entry['form_id'],exact=True)).to_be_visible()
            collector.screenshot(path=str(screenshots/'collector-instructions-desktop.png'),full_page=True)
            collector.set_viewport_size({'width':390,'height':844})
            panel.get_by_role('heading',name='Collection instructions',exact=True).scroll_into_view_if_needed()
            assert not collector.evaluate('Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)>innerWidth+1')
            collector.screenshot(path=str(screenshots/'collector-instructions-phone.png'),full_page=True)
            collector.set_viewport_size({'width':1280,'height':900})
            journeys.append({'journey':'explicit audited manual brief, interrupted response and same-key retry','passed':True})
            (EVIDENCE/'browser-delivery-checkpoint.json').write_text(json.dumps({'delivery_id':data['id'],
                'work_id':INFO['work_id'],'idempotency_key':keys[0],'same_key_reused':True,'same_audit_id':True},indent=2)+'\n')

            grant(False)
            with collector.expect_response(lambda r:r.url.endswith(endpoint) and r.request.method=='POST') as denied:
                collector.get_by_role('button',name='Refresh collection instructions',exact=True).click()
            assert denied.value.status==403
            expect(panel.get_by_role('alert')).to_be_visible()
            expect(panel.get_by_text(entry['work_id'],exact=True)).to_have_count(0)
            expect(panel.get_by_text(entry['target_code'],exact=True)).to_have_count(0)
            collector.screenshot(path=str(screenshots/'collector-current-grant-refused.png'),full_page=True)
            grant(True)
            count_before=len([row for row in requests if row['path']==endpoint and row['method']=='POST'])
            collector.reload()
            collector.wait_for_load_state('networkidle')
            expect(collector.get_by_role('button',name='Get collection instructions',exact=True)).to_be_visible()
            assert len([row for row in requests if row['path']==endpoint and row['method']=='POST'])==count_before
            journeys.append({'journey':'current source grant denial clears prior instructions; reload does not auto-deliver','passed':True})

            reviewer,token=login(browser,'reviewer')
            expect(reviewer.get_by_role('heading',name='Field collection: '+entry['target_code'],exact=True)).to_be_visible()
            expect(reviewer.get_by_role('button',name='Get collection instructions',exact=True)).to_have_count(0)
            response=reviewer.request.post(ORIGIN+endpoint,headers={'Authorization':'Bearer '+token},
                                          data={'idempotency_key':'f5592ddf-d8af-43d7-a95c-bbb3cdb13a1d'})
            assert response.status==403,'Separate reviewer unexpectedly retrieved collector instructions.'
            reviewer.screenshot(path=str(screenshots/'reviewer-no-collection-instructions.png'),full_page=True)
            journeys.append({'journey':'separate reviewer has no collector control and direct API denies delivery','passed':True})
        except Exception as error:
            value=traceback.format_exc()
            for secret in SECRETS:
                value=value.replace(secret,'[REDACTED]')
            (EVIDENCE/'browser-failure.txt').write_text(value,encoding='utf-8')
            failures.append(type(error).__name__)
            raise
        finally:
            grant(True)
            for record in contexts:
                if record['tracing']:
                    record['context'].tracing.stop(path=str(artifacts/(record['name']+'-brief-trace.zip')))
                record['context'].close()
            browser.close()
            (EVIDENCE/'browser-results.json').write_text(json.dumps({'journeys':journeys,'failures':failures,
                'controlled_central_transport':True,'raw_traces_private':True,'physical_client_claimed':False},indent=2)+'\n')
            (EVIDENCE/'browser-http-statuses.json').write_text(json.dumps(requests,indent=2)+'\n')
            (EVIDENCE/'browser-origin-control.json').write_text(json.dumps({'blocked_external_hosts':sorted(set(blocked)),
                'api_responses_only_from_test_origin':all(row['test_origin'] for row in requests)},indent=2)+'\n')
            if sys.platform=='win32':
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


if __name__=='__main__':
    started=time.monotonic()
    result=0
    try:
        main()
    except Exception:
        result=1
    (EVIDENCE/'browser-stage.json').write_text(json.dumps({'exit_code':result,
        'duration_seconds':round(time.monotonic()-started,3),'raw_traces_private':True},indent=2)+'\n')
    print(json.dumps({'exit_code':result,'browser_report':'IF-4B.22/browser-results.json'}))
    raise SystemExit(result)
