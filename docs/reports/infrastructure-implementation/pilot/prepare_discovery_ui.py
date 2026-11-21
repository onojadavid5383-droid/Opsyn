#!/usr/bin/env python3
"""Integrate owned discovery controls and create independent API/browser clones."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
REPORTS = ROOT / 'docs/reports/infrastructure-implementation'
EVIDENCE = REPORTS / 'evidence/IF-4B.19'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    baseline = json.loads((EVIDENCE / 'frontend-before.json').read_text())
    previous = json.loads((REPORTS / 'evidence/IF-4B.17/backend-source.json').read_text())
    manifest = EVIDENCE / 'copied-files.json'
    prior = json.loads(manifest.read_text()) if manifest.exists() else {}
    front = ['src/features/field-collection/' + name for name in (
        'collection.api.ts','CollectionWorkspacePage.tsx','CollectionDiscoveryPage.tsx',
        'CollectionDiscoveryPage.test.tsx','collection.discovery.api.test.ts')]
    back = ['app/modules/field_collection/' + name for name in ('jobs.py','router.py')]
    sources = {'frontend/' + name: ROOT / 'frontend' / name for name in front}
    sources.update({'backend/' + name: ROOT / 'backend' / name for name in back})
    test = ROOT / 'backend/tests/integration/test_field_collection_discovery_ui_db.py'
    sources['backend/contract_tests/field_collection/' + test.name] = test
    for name in (*sources, 'frontend/src/App.tsx', 'frontend/src/layouts/navigation.ts'):
        target = MAIN / name
        expected = prior.get(name)
        if expected is None:
            if name.startswith('frontend/'):
                expected = baseline['files'].get(name.removeprefix('frontend/'))
            else:
                expected = previous['files'].get(name.removeprefix('backend/'))
        if target.exists() and (expected is None or sha(target) != expected):
            raise RuntimeError('Owned/shared destination changed outside this phase: ' + name)
    app = (MAIN / 'frontend/src/App.tsx').read_text(encoding='utf-8')
    if 'const CollectionDiscoveryPage' not in app:
        needle = "const CollectionConnectionsPage = lazy(() => import('./features/field-collection/CollectionConnectionsPage'));"
        assert needle in app
        app = app.replace(needle, needle + "\nconst CollectionDiscoveryPage = lazy(() => import('./features/field-collection/CollectionDiscoveryPage'));", 1)
        needle = '              <Route path="field-collection/:workId" element={<CollectionWorkspacePage />} />'
        assert needle in app
        app = app.replace(needle, '              <Route path="field-collection/:workId/discovery/:jobId?" element={<CollectionDiscoveryPage />} />\n' + needle, 1)
    copied = {}
    for name, source in sources.items():
        target = MAIN / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        copied[name] = sha(target)
    target = MAIN / 'frontend/src/App.tsx'
    target.write_text(app, encoding='utf-8')
    copied['frontend/src/App.tsx'] = sha(target)
    target = MAIN / 'frontend/src/layouts/navigation.ts'
    nav = target.read_text(encoding='utf-8')
    if "discovery: 'Submission scans'" not in nav:
        needle = "  pipeline: 'Pipeline', preview: 'Preview', submissions: 'Submissions', new: 'New',"
        assert needle in nav
        nav = nav.replace(needle, needle + "\n  discovery: 'Submission scans',", 1)
    target.write_text(nav, encoding='utf-8')
    copied['frontend/src/layouts/navigation.ts'] = sha(target)
    manifest.write_text(json.dumps(copied, indent=2)+'\n')
    current_file = ROOT / '.if-tools/discovery-ui/current.json'
    if current_file.exists():
        meta = json.loads(current_file.read_text())
    else:
        label = uuid4().hex[:16]
        folder = ROOT / '.if-tools/discovery-ui' / label
        source = folder / 'source'
        hashes = {}
        for name in previous['files']:
            original = ROOT / 'backend' / name if name in back else Path(previous['host_snapshot_path']) / name
            target = source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(original.read_bytes())
            hashes[name] = sha(target)
        spec = importlib.util.spec_from_file_location('recovery_sql', Path(__file__).with_name('rehearse_recovery.py'))
        recovery = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(recovery)
        parent = previous['database']
        assert parent.startswith('if_workspace_') and len(parent) == len('if_workspace_') + 16
        browser, regression = 'if_discovery_' + label, 'if_bridge_' + label
        for database in (browser, regression):
            recovery.sql('postgres', 'CREATE DATABASE ' + recovery.ident(database) + ' TEMPLATE ' + recovery.ident(parent))
        private = folder / 'browser'
        private.mkdir()
        old_private = ROOT / '.if-tools/workspace-backend' / parent.removeprefix('if_workspace_') / 'browser'
        for name in ('browser-credentials.json','provider.token','operator.json','provider-state.json'):
            (private / name).write_bytes((old_private / name).read_bytes())
        (private / 'raw.dsn').write_text((old_private / 'raw.dsn').read_text().replace('/'+parent,'/'+browser))
        state = json.loads((private / 'provider-state.json').read_text())
        for entry in state['entries']:
            work = entry['work_id']
            from uuid import UUID
            work = str(UUID(work))
            artifact = json.loads(recovery.sql(browser, f"""SELECT json_build_object('xml',encode(a.artifact_xml,'base64'))
                FROM fc_inbox.publication_artifacts a JOIN fc_inbox.work_items w ON
                w.tenant_id=a.tenant_id AND w.connection_id=a.connection_id AND w.project_id=a.project_id
                AND w.form_id=a.form_id AND w.form_version=a.form_version WHERE w.id='{work}'"""))
            entry['artifact_xml_b64'] = artifact['xml']
        (private / 'provider-state.json').write_text(json.dumps(state, indent=2)+'\n')
        meta = {'database':browser,'regression_database':regression,'source_database':parent,
            'host_snapshot_path':str(source),'private':str(private),'files':hashes,'schema_head':'0130',
            'source_base':'IF-4B.17 preserved 435-file backend plus two owned discovery API changes',
            'uncommitted_source':True,'development_or_production_changed':False}
        current_file.parent.mkdir(parents=True,exist_ok=True)
        current_file.write_text(json.dumps(meta,indent=2)+'\n')
        (EVIDENCE / 'backend-source.json').write_text(json.dumps(meta,indent=2)+'\n')
        (ROOT / '.if-tools/discovery-ui.env').write_text('IF_WORKSPACE_SOURCE='+source.as_posix()
            +'\nIF_WORKSPACE_ROOT='+ROOT.as_posix()+'\nIF_WORKSPACE_TOOLS='+(ROOT/'.if-tools').as_posix()
            +'\nIF_WORKSPACE_REPORTS='+REPORTS.as_posix()+'\nIF_WORKSPACE_BROWSER_PRIVATE='+private.as_posix()+'\n')
    # Never update an existing backend snapshot: capture again explicitly if code changed.
    for name in back:
        assert sha(ROOT/'backend'/name)==meta['files'][name], 'Preserve the tested backend snapshot; create a new capture for a changed API.'
    front_target = ROOT / '.if-tools/workspace' / uuid4().hex[:16] / 'frontend'
    files = {}
    excluded = {'node_modules','dist','.git','.vite','.artifacts','playwright-report','test-results','coverage','logs'}
    for folder, dirs, names in os.walk(MAIN/'frontend'):
        dirs[:] = [name for name in dirs if name not in excluded]
        for name in names:
            if name.startswith('.env') or name.endswith(('.tsbuildinfo','.log')):
                continue
            original = Path(folder)/name
            relative = original.relative_to(MAIN/'frontend').as_posix()
            target = front_target/relative
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(original.read_bytes())
            files[relative] = sha(target)
    assert all(sha(MAIN/'frontend'/name)==digest for name,digest in files.items())
    external = {name:digest for name,digest in baseline['files'].items() if files.get(name)!=digest and 'frontend/'+name not in copied}
    front_meta = {'frontend_snapshot':str(front_target),'files':files,'main_frontend':str(MAIN/'frontend'),
        'private_dotenv_and_generated_artifacts_excluded':True,'uncommitted_source':True}
    (EVIDENCE/('frontend-combined-'+front_target.parent.name+'.json')).write_text(json.dumps(front_meta,indent=2)+'\n')
    (EVIDENCE/'frontend-combined.json').write_text(json.dumps(front_meta,indent=2)+'\n')
    (ROOT/'.if-tools/workspace/current.json').write_text(json.dumps(front_meta,indent=2)+'\n')
    (EVIDENCE/'preservation.json').write_text(json.dumps({'external_frontend_changes_preserved':external,
        'unrelated_sources_overwritten':False,'prior_source_captures_unchanged':True},indent=2)+'\n')
    print(json.dumps({'copied_files':len(copied),'frontend_files':len(files),'backend_files':len(meta['files']),
        'browser_database':meta['database'],'regression_database':meta['regression_database'],'snapshot':str(front_target)}))


if __name__ == '__main__':
    prepare()
