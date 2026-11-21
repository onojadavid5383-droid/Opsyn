#!/usr/bin/env python3
"""Narrow UI registration and trusted setup in a fresh disposable publication DB."""
import copy
import hashlib
import importlib.util
import json
import os
import re
import socket
from pathlib import Path
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
REPORTS = ROOT/'docs/reports/infrastructure-implementation'
EVIDENCE = REPORTS/'evidence/IF-4B.20B'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    old = json.loads((EVIDENCE/'frontend-draft.json').read_text())
    manifest = EVIDENCE/'copied-files.json'
    prior = json.loads(manifest.read_text()) if manifest.exists() else {}
    names = ['src/features/field-collection/'+name for name in (
        'collection.api.ts','CollectionPublicationsPage.tsx','CollectionPublicationsPage.test.tsx',
        'publication.navigation.test.ts')]
    shared = ('src/App.tsx','src/layouts/navigation.ts')
    for name in (*names,*shared):
        target = MAIN/'frontend'/name
        expected = prior.get('frontend/'+name,old['main_files_unchanged'].get(name))
        if target.exists() and (expected is None or sha(target)!=expected):
            raise RuntimeError('Owned/shared destination changed outside this increment: '+name)
    prepared = {}
    for name in shared:
        value = (MAIN/'frontend'/name).read_text(encoding='utf-8')
        if name=='src/App.tsx' and 'const CollectionPublicationsPage' not in value:
            needle = "const CollectionDiscoveryPage = lazy(() => import('./features/field-collection/CollectionDiscoveryPage'));"
            assert needle in value
            value = value.replace(needle,needle+"\nconst CollectionPublicationsPage = lazy(() => import('./features/field-collection/CollectionPublicationsPage'));",1)
            needle = '              <Route path="field-collection/connections" element={<CollectionConnectionsPage />} />'
            assert needle in value
            value = value.replace(needle,needle+'\n              <Route path="field-collection/publications/:publicationId?" element={<CollectionPublicationsPage />} />',1)
        if name=='src/App.tsx':
            value = value.replace('              <Route path="field-collection/publications/:publicationId?" element={<CollectionPublicationsPage />} />',
                '              <Route path="field-collection/publications" element={<CollectionPublicationsPage />} />\n              <Route path="field-collection/publications/:publicationId" element={<CollectionPublicationsPage />} />')
        if name=='src/layouts/navigation.ts':
            if "id: 'collection-publications'" not in value:
                needle = "        { id: 'collection-connections', label: 'Connections', path: '/field-collection/connections', keywords: ['approved servers', 'collection transfer'] },"
                assert needle in value
                value = value.replace(needle,needle+"\n        { id: 'collection-publications', label: 'Form publications', path: '/field-collection/publications', keywords: ['approved form exports', 'publish form'] },",1)
            value = value.replace("path: '/field-collection/publications', keywords:","path: '/field-collection/publications', detailLabel: 'Form publication', keywords:")
            # A specific subpage can name its records without changing sibling defaults.
            marker = '  badge?:    BadgeKey;\n}'
            if marker in value:
                value = value.replace(marker,'  badge?:    BadgeKey;\n  /** Label for a record reached under this destination. */\n  detailLabel?: string;\n}',1)
                value = value.replace('  /** Label for a record reached under this area. */\n  detailLabel?: string;\n','',1)
            value = value.replace("DETAIL_SEGMENTS[first] ?? area.detailLabel ?? 'Details'", "DETAIL_SEGMENTS[first] ?? page?.detailLabel ?? area.detailLabel ?? 'Details'")
            if "publications: 'Form publication'" not in value:
                needle = "  discovery: 'Submission scans',"
                assert needle in value
                value = value.replace(needle,needle+"\n  publications: 'Form publication',",1)
        prepared[name] = value
    copied = {}
    for name in names:
        target = MAIN/'frontend'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((ROOT/'frontend'/name).read_bytes())
        copied['frontend/'+name] = sha(target)
    for name,value in prepared.items():
        target = MAIN/'frontend'/name
        target.write_text(value,encoding='utf-8')
        copied['frontend/'+name] = sha(target)
    manifest.write_text(json.dumps(copied,indent=2)+'\n')
    label = uuid4().hex[:16]
    frontend = ROOT/'.if-tools/workspace'/label/'frontend'
    excluded = {'node_modules','dist','.git','.vite','.artifacts','playwright-report','test-results','coverage','logs'}
    files = {}
    for folder,dirs,entries in os.walk(MAIN/'frontend'):
        dirs[:] = [name for name in dirs if name not in excluded]
        for name in entries:
            if name.startswith('.env') or name.endswith(('.tsbuildinfo','.log')):
                continue
            original = Path(folder)/name
            relative = original.relative_to(MAIN/'frontend').as_posix()
            target = frontend/relative
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(original.read_bytes())
            files[relative] = sha(target)
    assert all(sha(MAIN/'frontend'/name)==digest for name,digest in files.items())
    metadata = {'frontend_snapshot':str(frontend),'files':files,'main_frontend':str(MAIN/'frontend'),
        'private_dotenv_and_generated_artifacts_excluded':True,'previous_draft_retained':old['frontend_snapshot']}
    (EVIDENCE/('frontend-combined-'+label+'.json')).write_text(json.dumps(metadata,indent=2)+'\n')
    (EVIDENCE/'frontend-combined.json').write_text(json.dumps(metadata,indent=2)+'\n')
    (ROOT/'.if-tools/workspace/current.json').write_text(json.dumps(metadata,indent=2)+'\n')
    external = {name:{'before':digest,'current':files.get(name)} for name,digest in old['main_files_unchanged'].items()
        if files.get(name)!=digest and 'frontend/'+name not in copied}
    (EVIDENCE/'frontend-preservation.json').write_text(json.dumps({'external_changes_preserved':external,
        'other_workstream_overwritten':False,'auth_and_dependency_changes':False},indent=2)+'\n')
    current = ROOT/'.if-tools/publication-browser/current.json'
    if current.exists():
        print(json.dumps({'frontend_files':len(files),'copied_files':len(copied),'snapshot':str(frontend),'browser_fixture_reused':True}))
        return
    for port in (18091,5178):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',port))
    source = json.loads((REPORTS/'evidence/IF-4B.20A/backend-source.json').read_text())
    browser_source = json.loads((ROOT/'.if-tools/discovery-ui/current.json').read_text())
    parent = browser_source['database']
    assert re.fullmatch(r'if_discovery_[0-9a-f]{16}',parent)
    spec = importlib.util.spec_from_file_location('recovery_sql',Path(__file__).with_name('rehearse_recovery.py'))
    recovery = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    database = 'if_publication_'+label
    recovery.sql('postgres','CREATE DATABASE '+recovery.ident(database)+' TEMPLATE '+recovery.ident(parent))
    def sql(statement):
        return recovery.sql(database,statement)
    private = ROOT/'.if-tools/publication-browser'/label/'browser'
    private.mkdir(parents=True,exist_ok=False)
    old_private = Path(browser_source['private'])
    for name in ('browser-credentials.json','provider.token','operator.json'):
        (private/name).write_bytes((old_private/name).read_bytes())
    (private/'raw.dsn').write_text((old_private/'raw.dsn').read_text().replace('/'+parent,'/'+database))
    accounts = json.loads((private/'browser-credentials.json').read_text())
    actor = str(UUID(accounts['accounts']['reviewer']['id']))
    peer = str(uuid4())
    email = 'publication.peer.'+label+'@example.com'
    sql(f"""INSERT INTO users(id,tenant_id,username,email,password_hash,role_id,is_active,is_deleted,created_at,updated_at)
        SELECT '{peer}',tenant_id,'publication.peer.{label}','{email}',password_hash,role_id,true,false,clock_timestamp(),clock_timestamp()
        FROM users WHERE id='{actor}'""")
    accounts['accounts']['peer'] = {'id':peer,'email':email,'password':accounts['accounts']['reviewer']['password']}
    (private/'browser-credentials.json').write_text(json.dumps(accounts,indent=2)+'\n')
    sql(f"""INSERT INTO role_feature_overrides(tenant_id,role_id,feature_key,is_granted)
        SELECT tenant_id,role_id,'forms.admin',true FROM users WHERE id='{actor}'
        ON CONFLICT(tenant_id,role_id,feature_key) DO UPDATE SET is_granted=true""")
    entry = next(value for value in json.loads((old_private/'provider-state.json').read_text())['entries'] if value['case']=='rejection')
    work = str(UUID(entry['work_id']))
    published = json.loads(sql(f"""SELECT json_build_object('tenant',w.tenant_id,'connection',w.connection_id,'fields',v.field_snapshot)
        FROM fc_inbox.work_items w JOIN form_schema_versions v ON v.tenant_id=w.tenant_id AND v.id=w.schema_version_id
        WHERE w.id='{work}'"""))
    tenant = str(UUID(published['tenant']))
    schema,version = str(uuid4()),str(uuid4())
    fields = copy.deepcopy(published['fields'])
    for item in fields:
        if 'schema_id' in item:
            item['schema_id'] = schema
    literal = json.dumps(fields).replace("'","''")
    sql(f"""INSERT INTO form_schemas(id,tenant_id,name,machine_name,module,status,current_version)
        VALUES ('{schema}','{tenant}','PCC deployment verification','if_publication_{label}','field_ops','published',1);
        INSERT INTO form_schema_versions(id,schema_id,tenant_id,version_number,published_at,field_snapshot,is_current)
        VALUES ('{version}','{schema}','{tenant}',1,clock_timestamp(),'{literal}'::jsonb,true)""")
    config = json.loads((private/'operator.json').read_text())
    config['policies'] = [{'policy_id':'pcc-publication-pilot','tenant_id':tenant,
        'connection_id':published['connection'],'schema_version_id':version,
        'allowed_field_keys':sorted(item['field_key'] for item in fields),
        'policy_reference':'Synthetic, reviewed publication-browser pilot scope; no production approval.'}]
    config['validator'] = {'java_path':'/if_work/.if-tools/linux-validator/jdk4py/java-runtime/bin/java',
        'jar_path':'/if_work/.if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar',
        'jar_sha256':'92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3'}
    (private/'operator.json').write_text(json.dumps(config,indent=2)+'\n')
    (private/'publication-provider.json').write_text(json.dumps({'remote':None,'creates':0,'posts':0,'lose_create_once':True},indent=2)+'\n')
    before = json.loads(sql("""SELECT json_build_object(
        'assets',(SELECT encode(sha256(convert_to(coalesce(string_agg(to_jsonb(t)::text,'' ORDER BY id),''),'UTF8')),'hex') FROM net_assets t),
        'submissions',(SELECT encode(sha256(convert_to(coalesce(string_agg(to_jsonb(t)::text,'' ORDER BY id),''),'UTF8')),'hex') FROM field_submissions t),
        'evidence',(SELECT encode(sha256(convert_to(coalesce(string_agg(to_jsonb(t)::text,'' ORDER BY id),''),'UTF8')),'hex') FROM field_evidence t))"""))
    meta = {'database':database,'source_database':parent,'host_snapshot_path':source['host_snapshot_path'],
        'files':source['files'],'private':str(private),'schema_head':'0130','schema_id':schema,'schema_version_id':version,
        'tenant_id':tenant,'connection_id':published['connection'],'domain_before':before,'controlled_provider':True}
    current.parent.mkdir(parents=True,exist_ok=True)
    current.write_text(json.dumps(meta,indent=2)+'\n')
    (EVIDENCE/'backend-browser-source.json').write_text(json.dumps(meta,indent=2)+'\n')
    (ROOT/'.if-tools/publication-browser.env').write_text('IF_WORKSPACE_SOURCE='+Path(source['host_snapshot_path']).as_posix()
        +'\nIF_WORKSPACE_ROOT='+ROOT.as_posix()+'\nIF_WORKSPACE_TOOLS='+(ROOT/'.if-tools').as_posix()
        +'\nIF_WORKSPACE_REPORTS='+REPORTS.as_posix()+'\nIF_WORKSPACE_BROWSER_PRIVATE='+private.as_posix()+'\n')
    print(json.dumps({'frontend_files':len(files),'copied_files':len(copied),'snapshot':str(frontend),
        'browser_database':database,'backend_source_files':len(source['files']),'private_credentials_exported':False}))


if __name__=='__main__':
    prepare()
