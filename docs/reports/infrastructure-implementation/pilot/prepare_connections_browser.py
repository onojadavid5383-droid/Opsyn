#!/usr/bin/env python3
"""Trusted setup/verification only in the recorded disposable workspace DB."""
import base64
import hashlib
import importlib.util
import json
import re
from pathlib import Path
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[4]
REPORTS = ROOT / 'docs/reports/infrastructure-implementation'
EVIDENCE = REPORTS / 'evidence/IF-4B.18'
INFO = json.loads((ROOT / '.if-tools/workspace-backend/current.json').read_text())
DATABASE = INFO['database']
if not re.fullmatch(r'if_workspace_[0-9a-f]{16}', DATABASE):
    raise RuntimeError('Only the recorded disposable database is permitted.')
PRIVATE = ROOT / '.if-tools/workspace-backend' / DATABASE.removeprefix('if_workspace_') / 'browser'
STATE = PRIVATE / 'connections-state.json'
spec = importlib.util.spec_from_file_location('recovery_sql', Path(__file__).with_name('rehearse_recovery.py'))
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


def sql(statement):
    return recovery.sql(DATABASE, statement)


def retained():
    return json.loads(sql("""SELECT json_build_object(
        'work', (SELECT encode(sha256(convert_to(coalesce(string_agg(to_jsonb(w)::text,'' ORDER BY id),''),'UTF8')),'hex') FROM fc_inbox.work_items w),
        'receipts',(SELECT encode(sha256(convert_to(coalesce(string_agg(to_jsonb(r)::text,'' ORDER BY id),''),'UTF8')),'hex') FROM fc_inbox.receipts r),
        'submissions',(SELECT encode(sha256(convert_to(coalesce(string_agg(to_jsonb(s)::text,'' ORDER BY id),''),'UTF8')),'hex') FROM field_submissions s))"""))


def prepare():
    if STATE.exists():
        raise RuntimeError('Connection fixture already exists; preserve its baseline.')
    accounts = json.loads((PRIVATE / 'browser-credentials.json').read_text())['accounts']
    collector, observer = (str(UUID(accounts[name]['id'])) for name in ('collector', 'observer'))
    row = json.loads(sql(f"""SELECT json_build_object('tenant',u.tenant_id,'role',u.role_id,
        'override',(SELECT is_granted FROM role_feature_overrides o WHERE o.tenant_id=u.tenant_id AND o.role_id=u.role_id AND feature_key='settings.admin'))
        FROM users u WHERE id='{collector}'"""))
    assert row['override'] is not True, 'Collector must initially lack settings.admin.'
    row['tenant'] = str(UUID(row['tenant']))
    row['role'] = str(UUID(row['role']))
    row.update(collector=collector, observer=observer, retained_before=retained(), legacy_connection=str(uuid4()))
    STATE.write_text(json.dumps(row, indent=2) + '\n')
    # This orphan mapping is a setup fixture, deliberately absent from approved runtime profiles.
    sql(f"""INSERT INTO fc_inbox.connections(id,tenant_id,profile_id,base_url,project_id,created_by,active)
        VALUES ('{row['legacy_connection']}','{row['tenant']}','retired-administration-pilot','https://central.test',9,'{observer}',true)""" )
    config = json.loads((PRIVATE / 'operator.json').read_text())
    profile = dict(config['profiles'][0])
    profile.update(profile_id='central-administration-pilot', label='Central administration pilot')
    assert all(item['profile_id'] != profile['profile_id'] for item in config['profiles'])
    config['profiles'].append(profile)
    (PRIVATE / 'operator.json').write_text(json.dumps(config, indent=2) + '\n')
    (EVIDENCE / 'browser-fixture.json').write_text(json.dumps({'database': DATABASE,
        'approved_profile_added_by_trusted_setup': profile['profile_id'],
        'orphan_mapping_fixture': row['legacy_connection'], 'original_role_override': row['override'],
        'credentials_exported': False, 'development_or_production_changed': False}, indent=2) + '\n')
    print('Prepared trusted profile and retired mapping in the disposable pilot only.')


def permission(action):
    row = json.loads(STATE.read_text())
    tenant, role = str(UUID(row['tenant'])), str(UUID(row['role']))
    predicate = f"tenant_id='{tenant}' AND role_id='{role}' AND feature_key='settings.admin'"
    if action == 'grant':
        sql(f"""INSERT INTO role_feature_overrides(tenant_id,role_id,feature_key,is_granted) VALUES ('{tenant}','{role}','settings.admin',true)
            ON CONFLICT(tenant_id,role_id,feature_key) DO UPDATE SET is_granted=true""" )
    elif action == 'restore':
        if row['override'] is None:
            sql('DELETE FROM role_feature_overrides WHERE ' + predicate)
        else:
            sql('UPDATE role_feature_overrides SET is_granted=' + ('true' if row['override'] else 'false') + ' WHERE ' + predicate)
    else:
        raise ValueError('Unknown fixture permission operation.')


def verify(scoped=False):
    row = json.loads(STATE.read_text())
    if not scoped:
        assert retained() == row['retained_before'], 'Retained work/evidence/domain submissions changed.'
    else:
        # A separately recorded harness mistake added unrelated regression fixtures.
        # Recheck original browser records and immutable XML/media, without claiming
        # all tables reverted or replacing the passing pre-regression fingerprint.
        prior = json.loads((REPORTS / 'evidence/IF-4B.17/browser-database-outcomes.json').read_text())['cases']
        entries = json.loads((PRIVATE / 'provider-state.json').read_text())['entries']
        checks = []
        for case in prior:
            work = str(UUID(case['work_id']))
            current = json.loads(sql("""SELECT json_build_object(
                'work_receipts',(SELECT count(*) FROM fc_inbox.work_receipts WHERE work_item_id='%s'),
                'dispatches',(SELECT count(*) FROM fc_inbox.dispatches WHERE work_item_id='%s'),
                'review_status',(SELECT s.status FROM fc_inbox.dispatches d JOIN field_submissions s ON s.id=d.submission_id WHERE d.work_item_id='%s'),
                'current_position',(SELECT json_build_array(ST_X(a.geom),ST_Y(a.geom)) FROM net_assets a JOIN fc_inbox.work_items w ON w.target_id=a.id AND w.tenant_id=a.tenant_id WHERE w.id='%s'),
                'xml',(SELECT r.original_xml_sha256 FROM fc_inbox.receipts r JOIN fc_inbox.work_receipts wr ON wr.receipt_id=r.id WHERE wr.work_item_id='%s'),
                'media',(SELECT json_agg(DISTINCT jsonb_build_array(m.name,m.content_sha256)) FROM fc_inbox.media m JOIN fc_inbox.observations o ON o.id=m.observation_id JOIN fc_inbox.work_receipts wr ON wr.receipt_id=o.receipt_id WHERE wr.work_item_id='%s' AND m.content IS NOT NULL))""" % ((work,)*6)))
            assert all(current[key] == case[key] for key in ('work_receipts','dispatches','review_status','current_position'))
            entry = next(value for value in entries if value['work_id'] == work)
            assert current['xml'] == hashlib.sha256(base64.b64decode(entry['xml_b64'])).hexdigest()
            expected = sorted([[value['name'],hashlib.sha256(base64.b64decode(value['content_b64'])).hexdigest()] for value in entry['attachments']])
            assert sorted(current['media']) == expected
            checks.append({'work_id':work,'case':case['case'],'original_status_position_xml_media_verified':True})
        (EVIDENCE / 'browser-original-records-rechecked.json').write_text(json.dumps({'cases':checks,
            'unrelated_regression_fixtures_retained':True,'whole_table_unchanged_claimed':False},indent=2)+'\n')
    tenant, role, legacy = (str(UUID(row[key])) for key in ('tenant', 'role', 'legacy_connection'))
    result = json.loads(sql(f"""SELECT json_build_object(
        'connection_count',(SELECT count(*) FROM fc_inbox.connections WHERE tenant_id='{tenant}' AND profile_id='central-administration-pilot'),
        'active',(SELECT active FROM fc_inbox.connections WHERE tenant_id='{tenant}' AND profile_id='central-administration-pilot'),
        'events',(SELECT json_agg(action ORDER BY e.occurred_at,e.id) FROM fc_inbox.connection_events e JOIN fc_inbox.connections c ON c.id=e.connection_id AND c.tenant_id=e.tenant_id WHERE c.tenant_id='{tenant}' AND c.profile_id='central-administration-pilot'),
        'override',(SELECT is_granted FROM role_feature_overrides WHERE tenant_id='{tenant}' AND role_id='{role}' AND feature_key='settings.admin'),
        'legacy_active',(SELECT active FROM fc_inbox.connections WHERE id='{legacy}'))"""))
    assert result['connection_count'] == 1 and result['active'] is True
    assert result['events'] == ['CREATED', 'TRANSFER_DISABLED', 'TRANSFER_ENABLED'], result['events']
    assert result['override'] == row['override'] and result['legacy_active'] is False
    result.update(retained_browser_records_unchanged=True, synthetic_permission_restored=True, database=DATABASE)
    filename = 'browser-post-regression-outcomes.json' if scoped else 'browser-database-outcomes.json'
    (EVIDENCE / filename).write_text(json.dumps(result, indent=2) + '\n')
    print('Verified one connection, three expected audit events, restored permission and unchanged retained evidence.')


if __name__ == '__main__':
    prepare()
