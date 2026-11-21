#!/usr/bin/env python3
"""Capture a new immutable combined test source; never replace earlier snapshots."""
import ast
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
SOURCE = MAIN / 'backend'
REPORTS = ROOT / 'docs/reports/infrastructure-implementation'


def capture():
    files = [SOURCE / 'main.py', SOURCE / 'alembic.ini', SOURCE / 'tests/integration/network_gis_seed.sql']
    for folder in ('app', 'alembic', 'scripts'):
        files.extend((SOURCE / folder).rglob('*.py'))
    files.extend((SOURCE / 'app/modules/field_collection/migrations').rglob('*.sql'))
    files.extend((SOURCE / 'app/modules/field_collection/migrations').rglob('*.json'))
    files.extend((SOURCE / 'app/modules/notifications/templates').glob('*.html'))
    blobs = {path.relative_to(SOURCE).as_posix(): path.read_bytes() for path in sorted(set(files))}
    revisions, parents = set(), set()
    for name, content in blobs.items():
        if '/versions/' not in name or not name.endswith('.py'):
            continue
        values = {}
        for node in ast.parse(content).body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in ('revision', 'down_revision'):
                        values[target.id] = ast.literal_eval(node.value)
        if 'revision' not in values:
            continue
        revisions.add(values['revision'])
        parent = values['down_revision']
        parents.update(parent if isinstance(parent, (tuple, list)) else [parent])
    if revisions - parents != {'if_collection_0002'}:
        raise RuntimeError('Combined graph changed; reconcile the current head before capture.')
    hashes = {name: hashlib.sha256(content).hexdigest() for name, content in blobs.items()}
    if hashes != {path.relative_to(SOURCE).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in sorted(set(files))}:
        raise RuntimeError('Shared source changed during capture.')
    label = uuid4().hex[:16]
    destination = ROOT / '.if-tools/application-sources' / label
    destination.mkdir(parents=True, exist_ok=False)
    for name, content in blobs.items():
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    value = {'source': str(SOURCE), 'captured_at': datetime.now(UTC).isoformat(),
             'uncommitted_source': True, 'user_shared_handover_confirmed': True,
             'expected_head': 'if_collection_0002', 'capture_id': label,
             'host_snapshot_path': str(destination), 'files': hashes}
    evidence = REPORTS / 'evidence/IF-4B.14'
    evidence.mkdir(parents=True, exist_ok=True)
    content = json.dumps(value, indent=2) + '\n'
    (evidence / ('source-snapshot-' + label + '.json')).write_text(content, encoding='utf-8')
    (evidence / 'source-snapshot.json').write_text(content, encoding='utf-8')
    (ROOT / '.if-tools/application-source.env').write_text(
        'IF_APPLICATION_SOURCE=' + destination.as_posix() + '\nIF_APPLICATION_MAIN=' + MAIN.as_posix()
        + '\nIF_APPLICATION_TOOLS=' + (ROOT / '.if-tools').as_posix()
        + '\nIF_APPLICATION_REPORTS=' + REPORTS.as_posix() + '\n', encoding='utf-8')
    print(json.dumps({'snapshot_files': len(hashes), 'head': value['expected_head'],
                      'capture_id': label, 'older_snapshots_overwritten': False}))


if __name__ == '__main__':
    capture()
