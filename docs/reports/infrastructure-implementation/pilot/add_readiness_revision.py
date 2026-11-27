"""Add one reviewed migration revision to main's field-collection readiness SUPPORTED_REVISIONS (U35 pattern).

Usage: python add_readiness_revision.py <revision> <previous-last-entry>. Refuses unless the line ends with the expected
previous entry, the revision is absent, and main has exactly that single head. Backs up and records hashes."""
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/backend')
TARGET = MAIN/'app/modules/field_collection/readiness.py'


def heads():
    revs = {}
    for folder in (MAIN/'alembic/versions', MAIN/'app/modules/field_collection/migrations/versions'):
        for f in folder.glob('*.py'):
            s = f.read_text(encoding='utf-8')
            r = re.search(r"^revision\s*(?::[^=]*)?=\s*['\"]([^'\"]+)", s, re.M)
            dr = re.search(r"^down_revision\s*(?::[^=]*)?=\s*(.+)$", s, re.M)
            if r:
                revs[r.group(1)] = re.findall(r"['\"]([^'\"]+)['\"]", dr.group(1)) if dr else []
    return sorted(set(revs) - {p for ps in revs.values() for p in ps})


def main(revision, previous):
    out = ROOT/f'docs/reports/infrastructure-implementation/evidence/U35-readiness-{revision}'
    assert not (out/'copy.json').exists(), 'Already written.'
    assert heads() == [revision], ('main head', heads())
    raw = TARGET.read_bytes()
    text = raw.decode('utf-8')
    old = f"'{previous}'))\n"
    line = next(l for l in text.splitlines() if l.startswith('SUPPORTED_REVISIONS'))
    assert line.endswith(f"'{previous}'))") and f"'{revision}'" not in line and '\r\n' not in text and text.count(old) == 1
    (out/'main-before').mkdir(parents=True, exist_ok=True)
    (out/'main-before/readiness.py').write_bytes(raw)
    TARGET.write_bytes(text.replace(old, f"'{previous}', '{revision}'))\n").encode('utf-8'))
    record = {'file': 'backend/app/modules/field_collection/readiness.py', 'revision': revision,
              'landed': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),
              'main_before_sha256': hashlib.sha256(raw).hexdigest(), 'main_after_sha256': hashlib.sha256(TARGET.read_bytes()).hexdigest(),
              'approved_by_user': True, 'peer_clear': True}
    (out/'copy.json').write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps(record))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
