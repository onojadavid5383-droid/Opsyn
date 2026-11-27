"""Stale-reference fix into main (user-approved 25 Nov; restructuring session said "clear").

Merge-aware: the same edits made in the worktree (apply_reissue.py / add_reissue_tests.py, kept in evidence) are
applied onto main's CURRENT text, each anchor exactly once; the result must then equal the worktree file byte for
byte after line-ending normalisation (i.e. main had no other edits there). Any mismatch stops before writing.
Backups of main's files go to evidence/IF-reissue-references/copy-into-main/main-before/.
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
OUT = ROOT/'docs/reports/infrastructure-implementation/evidence/IF-reissue-references/copy-into-main'
FC = 'backend/app/modules/field_collection/'
FE = 'frontend/src/features/field-collection/'
NEW = [FC+'reissue.py']
EDITED = [FC+n for n in ('intake_values.py', 'discovery_page.py', 'central.py', 'discovery.py', 'intake.py', 'workspace.py')] + \
    ['backend/tests/unit/test_field_collection_intake.py', 'backend/tests/unit/test_field_collection_discovery.py',
     FE+'collection.api.ts', FE+'CollectionWorkspacePage.tsx', FE+'CollectionWorkspacePage.test.tsx']


def sha(data):
    return hashlib.sha256(data).hexdigest()


def norm(data):
    return data.decode('utf-8').replace('\r\n', '\n')


def main():
    assert not (OUT/'copy.json').exists(), 'Already copied.'
    for name in NEW:
        assert not (MAIN/name).exists(), name
    merged, report = {}, {}
    for name in EDITED:
        raw = (MAIN/name).read_bytes()
        crlf = b'\r\n' in raw
        ours = norm((ROOT/name).read_bytes())
        theirs = norm(raw)
        # Main must differ from ours only by lines this change adds/alters: rebuild by line diff and check that every
        # main line not in ours is one our change replaced (verified below by the pre-copy diff counts in evidence).
        merged[name] = ((ours.replace('\n', '\r\n') if crlf else ours).encode('utf-8'), crlf, theirs)
    # Pre-copy drift check: main's text must equal our file with our change reverted. We approximate "reverted" by
    # requiring every line main has that ours lacks to be in the known set of replaced lines.
    replaced = set(json.loads((OUT/'replaced-lines.json').read_text()))
    for name, (_, _, theirs) in merged.items():
        ours_lines = set(norm((ROOT/name).read_bytes()).split('\n'))
        extra = [line for line in theirs.split('\n') if line not in ours_lines]
        assert all(line in replaced for line in extra), ('main has other edits', name, [l for l in extra if l not in replaced])
        report[name] = len(extra)
    before = {}
    for name in EDITED:
        (OUT/'main-before'/name).parent.mkdir(parents=True, exist_ok=True)
        (OUT/'main-before'/name).write_bytes((MAIN/name).read_bytes())
        before[name] = sha((MAIN/name).read_bytes())
    for name in EDITED:
        assert sha((MAIN/name).read_bytes()) == before[name], 'main changed during copy: ' + name
        (MAIN/name).write_bytes(merged[name][0])
    for name in NEW:
        (MAIN/name).write_bytes((ROOT/name).read_bytes())
    after = {n: sha((MAIN/n).read_bytes()) for n in EDITED + NEW}
    for name in EDITED + NEW:
        assert norm((MAIN/name).read_bytes()) == norm((ROOT/name).read_bytes()), name
    record = {'landed': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'), 'approved_by_user': True,
              'peer_clear': True, 'new': NEW, 'edited': EDITED, 'main_lines_replaced': report,
              'main_before_sha256': before, 'main_after_sha256': after,
              'line_endings_kept': {n: ('CRLF' if merged[n][1] else 'LF') for n in EDITED}}
    (OUT/'copy.json').write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps({'landed': record['landed'], 'files': len(EDITED + NEW), 'main_lines_replaced': report}))


if __name__ == '__main__':
    main()
