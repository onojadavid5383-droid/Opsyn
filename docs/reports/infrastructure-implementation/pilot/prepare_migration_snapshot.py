"""Capture new allowlisted 0129 test input; preserve all older frozen evidence."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SOURCE = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/backend')
TARGET = ROOT / '.if-tools/lifecycle-0129-source'
REPORT = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-4B.10/source-snapshot.json'


def selected():
    files = [SOURCE / 'main.py', SOURCE / 'alembic.ini', SOURCE / 'tests/integration/network_gis_seed.sql']
    for folder in ('app', 'alembic', 'scripts'):
        files.extend((SOURCE / folder).rglob('*.py'))
    files.extend((SOURCE / 'app/modules/notifications/templates').glob('*.html'))
    return sorted(set(files))


def capture():
    if TARGET.exists() or REPORT.exists():
        raise RuntimeError('New snapshot already exists; never overwrite captured source or evidence.')
    blobs = {p.relative_to(SOURCE).as_posix(): p.read_bytes() for p in selected()}
    revisions, parents = set(), set()
    for name, content in blobs.items():
        if not name.startswith('alembic/versions/'):
            continue
        values = {}
        for node in ast.parse(content).body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in ('revision', 'down_revision'):
                        values[target.id] = ast.literal_eval(node.value)
        revisions.add(values['revision'])
        parent = values['down_revision']
        parents.update(parent if isinstance(parent, (tuple, list)) else [parent])
    if revisions - parents != {'0129'}:
        raise RuntimeError('Current source does not have the inspected 0129 head; reconcile before capture.')
    hashes = {name: hashlib.sha256(content).hexdigest() for name, content in blobs.items()}
    after = {p.relative_to(SOURCE).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in selected()}
    if hashes != after:
        raise RuntimeError('Source changed during capture; no snapshot was written.')
    TARGET.mkdir(parents=True)
    for name, content in blobs.items():
        path = TARGET / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({'source': str(SOURCE), 'captured_at': datetime.now(timezone.utc).isoformat(),
        'uncommitted_source': True, 'expected_head': '0129', 'files': hashes}, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'frozen_files': len(hashes), 'expected_head': '0129', 'older_snapshot_overwritten': False}))


if __name__ == '__main__':
    capture()
