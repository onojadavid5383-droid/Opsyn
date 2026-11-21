#!/usr/bin/env python3
"""Additive handed-over workspace integration with per-file ownership checks."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
EVIDENCE = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-4B.17'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def integrate():
    baseline = json.loads((EVIDENCE / 'frontend-before.json').read_text())
    working = json.loads((ROOT / '.if-tools/workspace/current.json').read_text())
    manifest = EVIDENCE / 'copied-files.json'
    prior = json.loads(manifest.read_text()) if manifest.exists() else {}
    application = json.loads((EVIDENCE.parent / 'IF-4B.16/source-snapshot.json').read_text())
    sources = {p.relative_to(ROOT).as_posix(): p for p in (ROOT / 'frontend/src/features/field-collection').rglob('*') if p.is_file()}
    for name in ('workspace.py', 'router.py', 'intake.py'):
        path = ROOT / 'backend/app/modules/field_collection' / name
        sources[path.relative_to(ROOT).as_posix()] = path
    test = ROOT / 'backend/tests/integration/test_field_collection_workspace_db.py'
    sources['backend/contract_tests/field_collection/' + test.name] = test
    for name in sources:
        target = MAIN / name
        if target.exists():
            expected = prior.get(name)
            if expected is None and name.startswith('backend/app/'):
                expected = application['files'].get(name.removeprefix('backend/'))
            if expected is None or digest(target) != expected:
                raise RuntimeError('Owned destination changed outside this sync: ' + name)
    # Shared registration edits are exact, additive and based on the captured source.
    shared = ('src/App.tsx', 'src/layouts/navigation.ts')
    prepared = {}
    for name in shared:
        target = MAIN / 'frontend' / name
        expected = prior.get('frontend/' + name, baseline['files'][name])
        if digest(target) != expected:
            raise RuntimeError('Shared frontend changed since the reviewed baseline: ' + name)
        value = target.read_text(encoding='utf-8')
        if name == 'src/App.tsx' and 'const CollectionWorkspacePage' not in value:
            match = re.search(r'^const SchemaMigrationsPage[^\n]*\n', value, re.MULTILINE)
            if match is None:
                raise RuntimeError('Cannot locate the handed-over lazy-page group.')
            value = value[:match.end()] + "const CollectionWorkspacePage = lazy(() => import('./features/field-collection/CollectionWorkspacePage'));\n" + value[match.end():]
            match = re.search(r'^[ \t]+<Route path="form-builder"[^\n]*', value, re.MULTILINE)
            if match is None:
                raise RuntimeError('Cannot locate protected page routes.')
            value = value[:match.start()] + '              <Route path="field-collection" element={<CollectionWorkspacePage />} />\n              <Route path="field-collection/:workId" element={<CollectionWorkspacePage />} />\n' + value[match.start():]
        if name == 'src/layouts/navigation.ts' and "id: 'field-collection'" not in value:
            match = re.search(r'^.*id: \'shifts\'[^\n]*\n', value, re.MULTILINE)
            if match is None:
                raise RuntimeError('Cannot locate the Operate navigation group.')
            value = value[:match.end()] + "      { id: 'field-collection', label: 'Field collection', path: '/field-collection', icon: ClipboardList, owns: ['/field-collection/'], keywords: ['assigned evidence', 'odk', 'capture', 'field review'] },\n" + value[match.end():]
        if name == 'src/layouts/navigation.ts':
            value = value.replace("icon: ClipboardList, owns: ['/field-collection/'],", "icon: ClipboardList, detailLabel: 'Assigned work',")
            if 'detailLabel?: string;' not in value:
                needle = '  owns?:     string[];'
                if needle not in value:
                    raise RuntimeError('Cannot locate navigation area metadata.')
                value = value.replace(needle, needle + '\n  /** Label for a record reached under this area. */\n  detailLabel?: string;', 1)
            value = value.replace("DETAIL_SEGMENTS[first] ?? 'Details'", "DETAIL_SEGMENTS[first] ?? area.detailLabel ?? 'Details'")
        prepared[target] = value
    changed = [name for name, value in baseline['files'].items() if name not in shared
               and digest(MAIN / 'frontend' / name) != value]
    def permitted_external(name):
        return (name.startswith(('e2e/', 'src/features/network-map/design/'))
            or name in {'shared-types/index.ts', 'src/api/design.api.ts'})
    if any(not permitted_external(name) for name in changed):
        raise RuntimeError('Unreviewed frontend input changed: ' + ','.join(changed))
    external = {name: {'baseline_sha256': baseline['files'][name], 'current_sha256': digest(MAIN / 'frontend' / name)}
                for name in changed}
    if changed:
        previous = EVIDENCE / 'frontend-preservation-before-external.json'
        if not previous.exists():
            previous.write_bytes((EVIDENCE / 'frontend-preservation.json').read_bytes())
        (EVIDENCE / 'frontend-external-reconciliation.json').write_text(json.dumps({
            'preserved_external_changes': external, 'other_workstream_files_overwritten': False,
            'generated_artifacts_excluded_from_next_capture': True}, indent=2) + '\n')
    copied = dict(prior)
    for name, source in sources.items():
        target = MAIN / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        copied[name] = digest(target)
        if name.startswith('frontend/'):
            snapshot = Path(working['frontend_snapshot']) / name.removeprefix('frontend/')
            snapshot.parent.mkdir(parents=True, exist_ok=True)
            snapshot.write_bytes(source.read_bytes())
    for target, value in prepared.items():
        target.write_text(value, encoding='utf-8')
        name = target.relative_to(MAIN).as_posix()
        copied[name] = digest(target)
        snapshot = Path(working['frontend_snapshot']) / name.removeprefix('frontend/')
        snapshot.write_bytes(target.read_bytes())
    manifest.write_text(json.dumps(copied, indent=2) + '\n')
    (EVIDENCE / 'frontend-preservation.json').write_text(json.dumps({'pre_existing_files': len(baseline['files']),
        'unrelated_frontend_inputs_unchanged_except_recorded_external_changes': True,
        'external_changes_preserved': sorted(external), 'shared_registration_files': list(shared),
        'auth_or_dependency_files_changed': False}, indent=2) + '\n')
    print(json.dumps({'synchronized_files': len(copied), 'shared_frontend_registration': list(shared),
                      'unrelated_frontend_preserved': True, 'external_updates_recorded': len(external)}))


if __name__ == '__main__':
    integrate()
