#!/usr/bin/env python3
"""Capture current combined UI input separately, preserving the prior tested build."""
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/frontend')
EVIDENCE = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-4B.17'


def capture():
    previous = json.loads((ROOT / '.if-tools/workspace/current.json').read_text())
    label = uuid4().hex[:16]
    target = ROOT / '.if-tools/workspace' / label / 'frontend'
    target.mkdir(parents=True, exist_ok=False)
    blobs = {}
    excluded = {'node_modules', 'dist', '.git', '.vite', '.artifacts', 'playwright-report', 'test-results', 'coverage', 'logs'}
    for folder, directories, files in os.walk(MAIN):
        directories[:] = [name for name in directories if name not in excluded]
        for name in files:
            if name.startswith('.env') or name.endswith(('.tsbuildinfo', '.log')):
                continue
            path = Path(folder) / name
            blobs[path.relative_to(MAIN).as_posix()] = path.read_bytes()
    hashes = {name: hashlib.sha256(value).hexdigest() for name, value in blobs.items()}
    for name, value in blobs.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
    assert hashes == {name: hashlib.sha256((MAIN / name).read_bytes()).hexdigest() for name in blobs}
    metadata = {'frontend_snapshot': str(target), 'main_frontend': str(MAIN), 'files': hashes,
        'previous_build_copy_retained': previous['frontend_snapshot'], 'uncommitted_source': True,
        'private_dotenv_and_generated_browser_artifacts_excluded': True, 'dependencies_copied': False}
    (EVIDENCE / ('frontend-combined-' + label + '.json')).write_text(json.dumps(metadata, indent=2) + '\n')
    (EVIDENCE / 'frontend-combined.json').write_text(json.dumps(metadata, indent=2) + '\n')
    (ROOT / '.if-tools/workspace/current.json').write_text(json.dumps(metadata, indent=2) + '\n')
    print(json.dumps({'combined_frontend_files': len(hashes), 'previous_build_retained': True,
        'generated_artifacts_excluded': True, 'snapshot': str(target)}))


if __name__ == '__main__':
    capture()
