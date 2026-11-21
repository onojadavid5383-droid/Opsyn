"""Actual coordinator issuance -> collector instructions/intake -> separate review."""
import base64
import copy
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import time
import traceback
from urllib.parse import urlsplit
from uuid import UUID, uuid4
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'.if-tools/python-browser'))
from playwright.sync_api import expect, sync_playwright

EVIDENCE=ROOT/'docs/reports/infrastructure-implementation/evidence/IF-4B.23B'
INFO=json.loads((ROOT/'.if-tools/assignment-browser/current.json').read_text())
PRIVATE=Path(INFO['private'])
ACCOUNTS=json.loads((PRIVATE/'browser-credentials.json').read_text())
SECRETS=[ACCOUNTS['secret_key']]+[row['password'] for row in ACCOUNTS['accounts'].values()]
ORIGIN='http://127.0.0.1:5178'
STATE=PRIVATE/'provider-state.json'
spec=importlib.util.spec_from_file_location('recovery',Path(__file__).with_name('rehearse_recovery.py'))
RECOVERY=importlib.util.module_from_spec(spec)
spec.loader.exec_module(RECOVERY)


def owner(identifier):
    identifier=str(UUID(identifier))
    project=str(UUID(INFO['project_id']))
    assert re.fullmatch(r'if_assignment_[0-9a-f]{16}',INFO['database'])
    RECOVERY.sql(INFO['database'],f"UPDATE projects SET owner_id='{identifier}' WHERE id='{project}'")


def source_for(work):
    state=json.loads(STATE.read_text())
    entry=copy.deepcopy(next(row for row in state['entries'] if row['case']=='rejection'))
    instance='uuid:'+str(uuid4())
    root=ET.fromstring(base64.b64decode(entry['xml_b64']))
    root.find('work_item_ref').text=work
    root.find('meta/instanceID').text=instance
    entry.update(case='issued-assignment',work_id=work,instance_id=instance,revision_id=instance,
        xml_b64=base64.b64encode(ET.tostring(root,encoding='utf-8')).decode(),missing_media=[],provider_failure=False)
    entry['metadata']['instanceId']=instance
    entry['metadata']['currentVersion']['instanceId']=instance
    state['entries'].append(entry)
    temporary=PRIVATE/'provider-state.next'
    temporary.write_text(json.dumps(state,indent=2)+'\n')
    os.replace(temporary,STATE)
    return entry


def main():
    prior=EVIDENCE/'browser-checkpoint.json'
    if prior.exists() and json.loads(prior.read_text()).get('work_id'):
        raise RuntimeError('Existing issuance checkpoint requires explicit recovery; refuse a blind second issuance.')
    if sys.platform=='win32':
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    screenshots=EVIDENCE/'screenshots'
    screenshots.mkdir(exist_ok=True)
    artifacts=PRIVATE/'assignment-artifacts'
    artifacts.mkdir(exist_ok=True)
    contexts,requests,blocked,journeys,failures=[],[],[],[],[]
    checkpoint={}

    def login(browser,name,path):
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
                    'method':value.request.method,'status':value.status,'test_origin':value.url.startswith(ORIGIN+'/')})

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
        assert logged.value.status==200,'Synthetic UI login refused.'
        token=logged.value.json()['data']['access_token']
        SECRETS.append(token)
        page.wait_for_url(lambda url:not urlsplit(url).path.endswith('/login'))
        context.tracing.start(screenshots=True,snapshots=True,sources=False)
        record['tracing']=True
        page.goto(ORIGIN+path)
        page.wait_for_load_state('networkidle')
        return page,token

    def api(page,token,suffix,method='GET',body=None,expected=200):
        response=page.request.fetch(ORIGIN+'/api/v1/field-collection'+suffix,method=method,
                                   headers={'Authorization':'Bearer '+token},data=body)
        requests.append({'path':'/api/v1/field-collection'+suffix,'method':method,'status':response.status,'test_origin':True,'direct':True})
        assert response.status==expected,'Unexpected scoped API status at '+suffix+': '+str(response.status)
        return response

    def choose(page,label,predicate,more=None):
        control=page.get_by_role('combobox',name=re.compile('^'+re.escape(label)))
        expect(control).to_be_enabled()
        for _ in range(20):
            control.click()
            box=page.get_by_role('listbox',name=re.compile('^'+re.escape(label)))
            expect(box).to_be_visible()
            options=box.get_by_role('option')
            labels=options.all_text_contents()
            matches=[index for index,value in enumerate(labels) if predicate(value.strip())]
            if matches:
                options.nth(matches[0]).click()
                return labels[matches[0]].strip()
            page.keyboard.press('Escape')
            if more is None:
                raise AssertionError('Expected authorized choice missing: '+label)
            button=page.get_by_role('button',name=more,exact=True)
            expect(button).to_be_visible()
            button.click()
            page.wait_for_load_state('networkidle')
        raise AssertionError('Bounded choice pagination exhausted: '+label)

    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(headless=True)
        try:
            coordinator,coordinator_token=login(browser,'coordinator','/field-collection/assignments/new')
            expect(coordinator.get_by_role('heading',name='Create collection assignment',exact=True)).to_be_visible()
            choose(coordinator,'Design',lambda value:value==INFO['design_name'],'Load more designs')
            profiles=json.loads((PRIVATE/'operator.json').read_text())['profiles']
            profile_id=RECOVERY.sql(INFO['database'],"SELECT profile_id FROM fc_inbox.connections WHERE id='"+str(UUID(INFO['connection_id']))+"'")
            profile_label=next(row['label'] for row in profiles if row['profile_id']==profile_id)
            choose(coordinator,'Collection connection',lambda value:value==profile_label,'Load more connections')
            choose(coordinator,'Released asset',lambda value:value.startswith(INFO['target_code']+' — '),'Load more assets')
            collector_name=RECOVERY.sql(INFO['database'],"SELECT username FROM users WHERE id='"+str(UUID(ACCOUNTS['accounts']['collector']['id']))+"'")
            reviewer_name=RECOVERY.sql(INFO['database'],"SELECT username FROM users WHERE id='"+str(UUID(ACCOUNTS['accounts']['reviewer']['id']))+"'")
            choose(coordinator,'Collector',lambda value:value==collector_name,'Load more staff')
            choose(coordinator,'Separate reviewer',lambda value:value==reviewer_name,'Load more staff')
            choose(coordinator,'Published form',lambda value:value=='Assigned intake — version 1','Load more forms')
            coordinator.get_by_label('Collector ID on ODK Central',exact=False).fill('123')
            assert not any(row['path']=='/api/v1/field-collection/work-items' and row['method']=='POST' for row in requests)
            coordinator.get_by_role('button',name='Review assignment',exact=True).click()
            dialog=coordinator.get_by_role('dialog',name='Issue this collection assignment?',exact=True)
            expect(dialog).to_be_visible()
            expect(dialog.get_by_text(INFO['target_code'],exact=True)).to_be_visible()
            coordinator.screenshot(path=str(screenshots/'coordinator-explicit-confirmation.png'),full_page=True)
            endpoint='/api/v1/field-collection/work-items'
            written=[]
            bodies=[]

            def lose_response(route):
                bodies.append(route.request.post_data_json)
                response=route.fetch()
                assert response.status==201,'Actual issuance failed before simulated response loss.'
                written.append(response.json()['data'])
                route.fulfill(status=503,json={'success':False,'detail':'The issuance response was interrupted; retry this same request.'})

            coordinator.route(ORIGIN+endpoint,lose_response)
            dialog.get_by_role('button',name='Issue collection assignment',exact=True).click()
            expect(dialog.get_by_role('alert').filter(has_text='interrupted')).to_be_visible()
            coordinator.screenshot(path=str(screenshots/'coordinator-uncertain-response.png'),full_page=True)
            coordinator.unroute(ORIGIN+endpoint,lose_response)
            with coordinator.expect_response(lambda r:r.url.endswith(endpoint) and r.request.method=='POST') as repeated:
                dialog.get_by_role('button',name='Retry same assignment',exact=True).click()
            assert repeated.value.status==201
            data=repeated.value.json()['data']
            bodies.append(repeated.value.request.post_data_json)
            assert bodies[0]==bodies[1] and data['id']==written[0]['id'] and data['reused']
            work=data['id']
            (PRIVATE/'issuance-request.json').write_text(json.dumps(bodies[0],indent=2)+'\n')
            checkpoint.update(work_id=work,idempotency_key=bodies[0]['idempotency_key'],same_body_key_reused=True)
            coordinator.wait_for_url(ORIGIN+'/field-collection/assignments/'+work)
            expect(coordinator.get_by_role('heading',name='Collection assignment: '+INFO['target_code'],exact=True)).to_be_visible()
            expect(coordinator.get_by_role('link',name='Open your assigned work',exact=True)).to_have_count(0)
            api(coordinator,coordinator_token,'/work-items/'+work,expected=404)
            coordinator.reload()
            coordinator.wait_for_load_state('networkidle')
            expect(coordinator.get_by_text(work,exact=True)).to_be_visible()
            coordinator.screenshot(path=str(screenshots/'coordinator-retained-assignment.png'),full_page=True)
            coordinator.set_viewport_size({'width':390,'height':844})
            coordinator.get_by_text(work,exact=True).scroll_into_view_if_needed()
            assert not coordinator.evaluate('Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)>innerWidth+1')
            coordinator.screenshot(path=str(screenshots/'coordinator-phone-assignment-reference.png'),full_page=True)
            coordinator.set_viewport_size({'width':1280,'height':900})
            journeys.append({'journey':'role-4 owner selects/confirms; uncertain write retries exact body/key; retained reload; unassigned evidence denial','passed':True})

            owner(ACCOUNTS['accounts']['reviewer']['id'])
            coordinator.get_by_role('button',name='Refresh assignment',exact=True).click()
            expect(coordinator.get_by_role('alert')).to_be_visible()
            expect(coordinator.get_by_text(work,exact=True)).to_have_count(0)
            expect(coordinator.get_by_role('heading',name='Collection assignment: '+INFO['target_code'],exact=True)).to_have_count(0)
            coordinator.screenshot(path=str(screenshots/'coordinator-owner-revoked.png'),full_page=True)
            owner(INFO['coordinator_id'])
            coordinator.get_by_role('button',name='Refresh access',exact=True).click()
            expect(coordinator.get_by_text(work,exact=True)).to_be_visible()
            journeys.append({'journey':'current project-owner loss hides retained metadata; restoration returns the same assignment','passed':True})

            entry=source_for(work)
            checkpoint['instance_id']=entry['instance_id']
            collector,collector_token=login(browser,'collector','/field-collection/'+work)
            expect(collector.get_by_role('heading',name='Field collection: '+INFO['target_code'],exact=True)).to_be_visible()
            with collector.expect_response(lambda r:r.url.endswith('/deliveries') and r.request.method=='POST') as delivered:
                collector.get_by_role('button',name='Get collection instructions',exact=True).click()
            assert delivered.value.status==201
            checkpoint['delivery_id']=delivered.value.json()['data']['id']
            instructions=collector.get_by_role('region',name='Collection instructions',exact=True)
            expect(instructions.get_by_text(work,exact=True)).to_be_visible()
            collector.screenshot(path=str(screenshots/'collector-issued-instructions.png'),full_page=True)
            collector.set_viewport_size({'width':390,'height':844})
            instructions.get_by_text(work,exact=True).scroll_into_view_if_needed()
            assert not collector.evaluate('Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)>innerWidth+1')
            collector.screenshot(path=str(screenshots/'collector-phone-manual-values.png'),full_page=True)
            collector.set_viewport_size({'width':1280,'height':900})
            collector.get_by_label('Source submission ID',exact=False).fill(entry['instance_id'])
            with collector.expect_response(lambda r:r.url.endswith('/capture') and r.request.method=='POST') as captured:
                collector.get_by_role('button',name='Retrieve submission',exact=True).click()
            assert captured.value.status==200
            receipt=captured.value.json()['data']['receipt_id']
            checkpoint['receipt_id']=receipt
            with collector.expect_response(lambda r:r.url.endswith('/forward') and r.request.method=='POST') as forwarded:
                collector.get_by_role('button',name='Forward for review',exact=True).click()
            assert forwarded.value.status==200
            checkpoint['submission_id']=forwarded.value.json()['data']['submission_id']
            api(collector,collector_token,f'/work-items/{work}/receipts/{receipt}/review',method='POST',body={'decision':'ACCEPT'},expected=403)
            api(coordinator,coordinator_token,f'/work-items/{work}/receipts/{receipt}/review',method='POST',body={'decision':'ACCEPT'},expected=404)
            collector.get_by_role('button',name='View evidence',exact=True).click()
            evidence=collector.get_by_role('dialog',name='Field evidence for '+INFO['target_code'],exact=True)
            expect(evidence).to_be_visible()
            expect(evidence.get_by_role('button',name='Confirm review',exact=True)).to_have_count(0)
            collector.screenshot(path=str(screenshots/'collector-no-review-control.png'),full_page=True)
            journeys.append({'journey':'role-1 assigned collector obtains manual instructions, retains/forwards evidence and cannot approve','passed':True})

            reviewer,_=login(browser,'reviewer','/field-collection/'+work)
            reviewer.get_by_role('button',name='View evidence',exact=True).click()
            evidence=reviewer.get_by_role('dialog',name='Field evidence for '+INFO['target_code'],exact=True)
            expect(evidence).to_be_visible()
            choose(reviewer,'Review decision',lambda value:value=='Accept field position')
            reviewer.get_by_label('Review note',exact=False).fill('Independently reviewed issued field position.')
            with reviewer.expect_response(lambda r:r.url.endswith('/review') and r.request.method=='POST') as reviewed:
                evidence.get_by_role('button',name='Confirm review',exact=True).click()
            assert reviewed.value.status==200 and reviewed.value.json()['data']['status']=='ACCEPTED'
            reviewer.reload()
            reviewer.wait_for_load_state('networkidle')
            expect(reviewer.get_by_text('accepted',exact=True)).to_be_visible()
            reviewer.screenshot(path=str(screenshots/'separate-reviewer-accepted-position.png'),full_page=True)
            journeys.append({'journey':'separately assigned reviewer accepts field position and reload confirms persisted review','passed':True})
        except Exception as error:
            value=traceback.format_exc()
            for secret in SECRETS:
                value=value.replace(secret,'[REDACTED]')
            (EVIDENCE/'browser-failure.txt').write_text(value,encoding='utf-8')
            failures.append(type(error).__name__)
            raise
        finally:
            owner(INFO['coordinator_id'])
            for record in contexts:
                if record['tracing']:
                    record['context'].tracing.stop(path=str(artifacts/(record['name']+'-assignment-trace.zip')))
                record['context'].close()
            browser.close()
            (EVIDENCE/'browser-checkpoint.json').write_text(json.dumps(checkpoint,indent=2)+'\n')
            (EVIDENCE/'browser-results.json').write_text(json.dumps({'journeys':journeys,'failures':failures,
                'actual_shared_factory_jwt_rbac':True,'controlled_central_transport':True,
                'manual_source_entry_simulated':True,'raw_traces_private':True,'physical_client_claimed':False},indent=2)+'\n')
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
    duration=round(time.monotonic()-started,3)
    if duration>600:
        result=1
    (EVIDENCE/'browser-stage.json').write_text(json.dumps({'exit_code':result,
        'duration_seconds':duration,'timing_window_valid':duration<=600,'raw_traces_private':True},indent=2)+'\n')
    print(json.dumps({'exit_code':result,'browser_report':'IF-4B.23B/browser-results.json'}))
    raise SystemExit(result)
