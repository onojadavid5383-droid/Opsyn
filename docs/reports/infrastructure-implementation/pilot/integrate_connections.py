#!/usr/bin/env python3
"""Narrow connection UI integration; preserve previous verified source captures."""
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
EVIDENCE = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-4B.18'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def integrate():
    baseline = json.loads((EVIDENCE / 'frontend-before.json').read_text())
    manifest = EVIDENCE / 'copied-files.json'
    prior = json.loads(manifest.read_text()) if manifest.exists() else {}
    paths = ('src/features/field-collection/collection.api.ts',
        'src/features/field-collection/CollectionConnectionsPage.tsx',
        'src/features/field-collection/CollectionConnectionsPage.test.tsx',
        'src/features/field-collection/CollectionWorkspace.module.css')
    shared = ('src/App.tsx', 'src/layouts/navigation.ts')
    for name in (*paths, *shared):
        target = MAIN / 'frontend' / name
        expected = prior.get('frontend/' + name, baseline['files'].get(name))
        if target.exists() and (expected is None or sha(target) != expected):
            raise RuntimeError('Handed-over destination changed outside this phase: ' + name)
    prepared = {}
    for name in shared:
        value = (MAIN / 'frontend' / name).read_text(encoding='utf-8')
        if name == 'src/App.tsx' and 'const CollectionConnectionsPage' not in value:
            needle = "const CollectionWorkspacePage = lazy(() => import('./features/field-collection/CollectionWorkspacePage'));"
            assert needle in value
            value = value.replace(needle, needle + "\nconst CollectionConnectionsPage = lazy(() => import('./features/field-collection/CollectionConnectionsPage'));", 1)
            needle = '              <Route path="field-collection/:workId" element={<CollectionWorkspacePage />} />'
            assert needle in value
            value = value.replace(needle, '              <Route path="field-collection/connections" element={<CollectionConnectionsPage />} />\n' + needle, 1)
        if name == 'src/layouts/navigation.ts' and "id: 'collection-connections'" not in value:
            needle = "icon: ClipboardList, detailLabel: 'Assigned work', keywords: ['assigned evidence', 'odk', 'capture', 'field review'] }"
            assert needle in value
            value = value.replace(needle, "icon: ClipboardList, detailLabel: 'Assigned work', keywords: ['assigned evidence', 'odk', 'capture', 'field review'], pages: [\n        { id: 'collection-assigned', label: 'Assigned work', path: '/field-collection' },\n        { id: 'collection-connections', label: 'Connections', path: '/field-collection/connections', keywords: ['approved servers', 'collection transfer'] },\n      ] }", 1)
        prepared[name] = value
    copied = {}
    for name in paths:
        target = MAIN / 'frontend' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / 'frontend' / name).read_bytes())
        copied['frontend/' + name] = sha(target)
    for name, value in prepared.items():
        target = MAIN / 'frontend' / name
        target.write_text(value, encoding='utf-8')
        copied['frontend/' + name] = sha(target)
    manifest.write_text(json.dumps(copied, indent=2) + '\n')
    previous = json.loads((ROOT / '.if-tools/workspace/current.json').read_text())
    target = ROOT / '.if-tools/workspace' / uuid4().hex[:16] / 'frontend'
    target.mkdir(parents=True, exist_ok=False)
    files = {}
    excluded = {'node_modules', 'dist', '.git', '.vite', '.artifacts', 'playwright-report', 'test-results', 'coverage', 'logs'}
    for folder, directories, names in os.walk(MAIN / 'frontend'):
        directories[:] = [name for name in directories if name not in excluded]
        for name in names:
            if name.startswith('.env') or name.endswith(('.tsbuildinfo', '.log')):
                continue
            source = Path(folder) / name
            relative = source.relative_to(MAIN / 'frontend').as_posix()
            output = target / relative
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(source.read_bytes())
            files[relative] = sha(output)
    assert all(sha(MAIN / 'frontend' / name) == digest for name, digest in files.items())
    external = {name: {'before': digest, 'current': files.get(name)} for name, digest in baseline['files'].items()
        if files.get(name) != digest and 'frontend/' + name not in copied}
    metadata = {'frontend_snapshot': str(target), 'main_frontend': str(MAIN / 'frontend'),
        'files': files, 'previous_tested_snapshot_retained': previous['frontend_snapshot'],
        'private_dotenv_and_generated_artifacts_excluded': True, 'uncommitted_source': True}
    (EVIDENCE / 'frontend-combined.json').write_text(json.dumps(metadata, indent=2) + '\n')
    (ROOT / '.if-tools/workspace/current.json').write_text(json.dumps(metadata, indent=2) + '\n')
    (EVIDENCE / 'preservation.json').write_text(json.dumps({'external_changes_preserved': external,
        'unrelated_files_overwritten': False, 'backend_or_dependencies_changed': False}, indent=2) + '\n')
    print(json.dumps({'copied_files': len(copied), 'snapshot_files': len(files), 'snapshot': str(target), 'external_updates': len(external)}))


if __name__ == '__main__':
    integrate()
