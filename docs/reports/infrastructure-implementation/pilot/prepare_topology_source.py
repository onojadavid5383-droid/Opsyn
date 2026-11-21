#!/usr/bin/env python3
"""Preserve IF-4B.14 source and capture the one authorized role-installer fix."""
import hashlib
import json
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
REPORTS = ROOT / 'docs/reports/infrastructure-implementation'


def capture():
    prior = json.loads((REPORTS / 'evidence/IF-4B.14/source-snapshot.json').read_text())
    assert all(hashlib.sha256((Path(prior['host_snapshot_path']) / name).read_bytes()).hexdigest() == digest
               for name, digest in prior['files'].items())
    blobs = {name: (MAIN / 'backend' / name).read_bytes() for name in prior['files']}
    hashes = {name: hashlib.sha256(value).hexdigest() for name, value in blobs.items()}
    changed = [name for name in hashes if hashes[name] != prior['files'][name]]
    assert changed == ['app/modules/field_collection/install_roles.py'], changed
    label = uuid4().hex[:16]
    target = ROOT / '.if-tools/topology-sources' / label
    target.mkdir(parents=True, exist_ok=False)
    for name, value in blobs.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
    assert hashes == {name: hashlib.sha256((MAIN / 'backend' / name).read_bytes()).hexdigest() for name in blobs}
    metadata = {'files': hashes, 'host_snapshot_path': str(target), 'base_phase': 'IF-4B.14',
                'changed_files_from_base': changed, 'base_snapshot_preserved': True,
                'expected_head': 'if_collection_0002', 'uncommitted_source': True}
    (REPORTS / 'evidence/IF-4B.16/source-snapshot.json').write_text(json.dumps(metadata, indent=2) + '\n')
    (ROOT / '.if-tools/topology-source.env').write_text('IF_APPLICATION_SOURCE=' + target.as_posix()
        + '\nIF_APPLICATION_TOOLS=' + (ROOT / '.if-tools').as_posix()
        + '\nIF_APPLICATION_REPORTS=' + REPORTS.as_posix() + '\n')
    print(json.dumps({'files': len(hashes), 'changed': changed, 'earlier_snapshot_preserved': True}))


if __name__ == '__main__':
    capture()
