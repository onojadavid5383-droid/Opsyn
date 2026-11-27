"""IF-4B.26C-B: stage main's current frontend read-only + the onboarding UI files + the route/nav insertion.

The worktree's App.tsx and navigation.ts are stale, so they are never overlaid. Instead ROUTE_EDITS inserts exactly
two lazy imports, two routes and two navigation pages into main's *current* copies (each anchor must occur exactly
once), and the resulting unified diff is written to evidence for the restructuring session to review before any copy.
Every other field-collection file must equal main. node_modules is a junction to main's install; main is not written.
"""
import difflib
import hashlib
import json
import os
import subprocess
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/frontend')
EVIDENCE = ROOT/'docs/reports/infrastructure-implementation/evidence/IF-4B.26C-B'
FC = 'src/features/field-collection/'
OWNED = [FC+name for name in ('collection.onboarding.api.ts', 'setupCode.ts', 'SetupCodeView.tsx', 'CollectorSetupPage.tsx',
                              'MyOdkSetupPage.tsx', 'CollectorSetupPage.test.tsx', 'onboarding.navigation.test.ts')]
ROUTE_EDITS = {
    'src/App.tsx': [
        ("const CollectionAssignmentsPage = lazy(() => import('./features/field-collection/CollectionAssignmentsPage'));\n",
         "const CollectorSetupPage = lazy(() => import('./features/field-collection/CollectorSetupPage'));\n"
         "const MyOdkSetupPage = lazy(() => import('./features/field-collection/MyOdkSetupPage'));\n"),
        ('              <Route path="field-collection/assignments/:assignmentId" element={<CollectionAssignmentsPage />} />\n',
         '              <Route path="field-collection/setup" element={<CollectorSetupPage />} />\n'
         '              <Route path="field-collection/my-setup" element={<MyOdkSetupPage />} />\n'),
    ],
    'src/layouts/navigation.ts': [
        ("        { id: 'collection-assignments', label: 'Assignments', path: '/field-collection/assignments', detailLabel: "
         "'Collection assignment', keywords: ['assign collector', 'separate reviewer', 'issue field work'] },\n",
         "        { id: 'collection-setup', label: 'Collector setup', path: '/field-collection/setup', keywords: "
         "['odk app user', 'setup code', 'onboard collector', 'revoke collector'] },\n"
         "        { id: 'collection-my-setup', label: 'My ODK setup', path: '/field-collection/my-setup', keywords: "
         "['odk collect setup', 'qr code', 'my phone'] },\n"),
    ],
}
EXCLUDED = {'node_modules', 'dist', '.git', '.vite', '.artifacts', 'playwright-report', 'test-results', 'coverage', 'logs'}


def sha(value):
    return hashlib.sha256(value).hexdigest()


def insert_after(text, edits, name):
    for anchor, addition in edits:
        assert text.count(anchor) == 1, f'{name}: anchor must occur exactly once: {anchor[:70]!r}'
        assert addition not in text, f'{name}: already contains the insertion'
        text = text.replace(anchor, anchor + addition)
    return text


def main():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    assert not (EVIDENCE/'frontend-source.json').exists(), 'Preserve previous captures.'
    frontend = ROOT/'.if-tools/onboarding-ui'/uuid4().hex[:16]/'frontend'
    before = {}
    for folder, dirs, entries in os.walk(MAIN):
        dirs[:] = [d for d in dirs if d not in EXCLUDED]
        for name in entries:
            if name.startswith('.env') or name.endswith(('.tsbuildinfo', '.log')):
                continue
            original = Path(folder)/name
            relative = original.relative_to(MAIN).as_posix()
            value = original.read_bytes()
            (frontend/relative).parent.mkdir(parents=True, exist_ok=True)
            (frontend/relative).write_bytes(value)
            before[relative] = sha(value)
    assert before == {n: sha((MAIN/n).read_bytes()) for n in before}, 'Main frontend changed during capture.'
    drift = sorted(n for n in before if n.startswith(FC) and n not in OWNED
                   and sha((ROOT/'frontend'/n).read_bytes()) != before[n])
    assert not drift, ('Unreviewed field-collection UI drift between worktree and main', drift)
    assert not any(n in before for n in OWNED), 'An onboarding file already exists in main.'
    for name in OWNED:
        (frontend/name).write_bytes((ROOT/'frontend'/name).read_bytes())
    diffs = []
    for name, edits in ROUTE_EDITS.items():
        raw = (MAIN/name).read_bytes()
        crlf = b'\r\n' in raw
        text = raw.decode('utf-8').replace('\r\n', '\n')
        changed = insert_after(text, edits, name)
        (frontend/name).write_bytes((changed.replace('\n', '\r\n') if crlf else changed).encode('utf-8'))
        diffs.extend(difflib.unified_diff(text.splitlines(keepends=True), changed.splitlines(keepends=True),
                                          f'a/frontend/{name}', f'b/frontend/{name}'))
    (EVIDENCE/'routes-navigation.diff').write_text(''.join(diffs), encoding='utf-8')
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(frontend/'node_modules'), str(MAIN/'node_modules')],
                   check=True, capture_output=True)
    shared = list(ROUTE_EDITS)
    meta = {'frontend_snapshot': str(frontend), 'main_files': len(before), 'owned_overlay': OWNED, 'shared_edited': shared,
            'owned_sha256': {n: sha((frontend/n).read_bytes()) for n in OWNED + shared},
            'main_shared_before_sha256': {n: before[n] for n in shared}, 'main_written': False,
            'node_modules': 'junction to main', 'private_dotenv_excluded': True}
    (EVIDENCE/'frontend-source.json').write_text(json.dumps(meta, indent=2)+'\n')
    (ROOT/'.if-tools/onboarding-ui.json').write_text(json.dumps(meta, indent=2)+'\n')
    print(json.dumps({'frontend_files': len(before), 'snapshot': str(frontend), 'diff_lines': len(diffs)}))


if __name__ == '__main__':
    main()
