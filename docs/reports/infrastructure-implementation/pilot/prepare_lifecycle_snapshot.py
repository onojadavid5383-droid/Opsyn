"""Freeze selected backend source for disposable tests; never copy credentials."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
SOURCE = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/backend')
TARGET = ROOT / '.if-tools/lifecycle-source'


def selected():
    files = [SOURCE / 'main.py', SOURCE / 'alembic.ini', SOURCE / 'tests/integration/network_gis_seed.sql']
    for folder in ('app', 'alembic', 'scripts'):
        files.extend((SOURCE / folder).rglob('*.py'))
    files.extend((SOURCE / 'app/modules/notifications/templates').glob('*.html'))
    return sorted(set(files))


def main():
    if TARGET.exists():
        raise RuntimeError('Snapshot already exists. Reuse its recorded manifest; never overwrite a tested snapshot.')
    blobs = {p.relative_to(SOURCE).as_posix(): p.read_bytes() for p in selected()}
    hashes = {name: hashlib.sha256(value).hexdigest() for name, value in blobs.items()}
    after = {p.relative_to(SOURCE).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in selected()}
    if hashes != after:
        raise RuntimeError('Source moved during capture; retry before writing a snapshot.')
    TARGET.mkdir(parents=True)
    for name, value in blobs.items():
        path = TARGET / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
    manifest = {'source': str(SOURCE), 'captured_at': datetime.now(timezone.utc).isoformat(),
                'uncommitted_source': True, 'files': hashes}
    report = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-4B/source-snapshot.json'
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(f'Frozen {len(blobs)} allowlisted source files for disposable integration tests.')


if __name__ == '__main__':
    main()
