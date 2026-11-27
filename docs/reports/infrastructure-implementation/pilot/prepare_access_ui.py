"""IF-4B.26B: stage main's current frontend read-only + the three owned assignment files.

Main's copies of the owned files must still equal the 25B copy (so the overlay is the only change). node_modules is a junction to main's install; nothing in main is written.
"""
import hashlib
import json
import os
import subprocess
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/frontend')
EVIDENCE = ROOT/'docs/reports/infrastructure-implementation/evidence/IF-4B.26B'
OWNED = ['src/features/field-collection/'+name for name in
         ('collection.assignments.api.ts', 'CollectionAssignmentsPage.tsx', 'CollectionAssignmentsPage.test.tsx')]
EXCLUDED = {'node_modules', 'dist', '.git', '.vite', '.artifacts', 'playwright-report', 'test-results', 'coverage', 'logs'}


def sha(value):
    return hashlib.sha256(value).hexdigest()


def main():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    copied = json.loads((ROOT/'docs/reports/infrastructure-implementation/evidence/IF-4B.25B/copy-into-main/copy.json')
                        .read_text())['main_after_sha256']
    for name in OWNED:
        assert sha((MAIN/name).read_bytes()) == copied[name], 'Main assignment UI drifted since the 25B copy: '+name
    frontend = ROOT/'.if-tools/access-ui'/uuid4().hex[:16]/'frontend'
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
    for name in OWNED:
        (frontend/name).write_bytes((ROOT/'frontend'/name).read_bytes())
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(frontend/'node_modules'), str(MAIN/'node_modules')],
                   check=True, capture_output=True)
    meta = {'frontend_snapshot': str(frontend), 'main_files': len(before), 'owned_overlay': OWNED,
            'owned_sha256': {n: sha((frontend/n).read_bytes()) for n in OWNED},
            'main_owned_before_sha256': {n: before[n] for n in OWNED}, 'main_written': False,
            'node_modules': 'junction to main', 'private_dotenv_excluded': True}
    (EVIDENCE/'frontend-source.json').write_text(json.dumps(meta, indent=2)+'\n')
    (ROOT/'.if-tools/access-ui.json').write_text(json.dumps(meta, indent=2)+'\n')
    print(json.dumps({'frontend_files': len(before), 'snapshot': str(frontend)}))


if __name__ == '__main__':
    main()
