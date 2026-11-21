#!/usr/bin/env python3
"""Capture the handed-over frontend without private dotenv/dependency/generated files."""
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
REPORTS = ROOT / 'docs/reports/infrastructure-implementation'


def capture():
    evidence = REPORTS / 'evidence/IF-4B.17'
    if (evidence / 'frontend-before.json').exists():
        raise RuntimeError('A workspace baseline already exists; preserve it.')
    label = uuid4().hex[:16]
    target = ROOT / '.if-tools/workspace' / label / 'frontend'
    target.mkdir(parents=True, exist_ok=False)
    source = MAIN / 'frontend'
    blobs = {}
    excluded = {'node_modules', 'dist', '.git', '.vite', 'playwright-report', 'test-results', 'coverage', 'logs'}
    for folder, directories, files in os.walk(source):
        directories[:] = [name for name in directories if name not in excluded]
        for name in files:
            if name.startswith('.env') or name.endswith(('.tsbuildinfo', '.log')):
                continue
            path = Path(folder) / name
            relative = path.relative_to(source).as_posix()
            blobs[relative] = path.read_bytes()
    hashes = {name: hashlib.sha256(value).hexdigest() for name, value in blobs.items()}
    for name, value in blobs.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
    assert hashes == {name: hashlib.sha256((source / name).read_bytes()).hexdigest() for name in blobs}
    metadata = {'frontend_snapshot': str(target), 'main_frontend': str(source), 'files': hashes,
                'shared_edits_permitted': ['src/App.tsx', 'src/layouts/navigation.ts'],
                'owned_feature': 'src/features/field-collection/', 'uncommitted_source': True,
                'private_dotenv_excluded': True, 'dependencies_copied': False}
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / 'frontend-before.json').write_text(json.dumps(metadata, indent=2) + '\n')
    (ROOT / '.if-tools/workspace/current.json').write_text(json.dumps(metadata, indent=2) + '\n')
    print(json.dumps({'frontend_files_captured': len(hashes), 'private_dotenv_excluded': True,
                      'dependencies_copied': False, 'shared_edits': metadata['shared_edits_permitted']}))


if __name__ == '__main__':
    capture()
