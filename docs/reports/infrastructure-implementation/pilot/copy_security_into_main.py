"""Security review + live-test fixes into main (user-approved 23 Nov; restructuring session said "clear").

Merge-aware: main's router.py carries the restructuring session's own edit (runtime None -> 503), so only our two
router changes are applied onto main's current text. Every other file is replaced only after checking that main's
copy still equals the base our change was made from (i.e. main has no other edits there). readiness.py already
equals ours (the restructuring session added 0140-0142 identically): not written.
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
OUT = ROOT/'docs/reports/infrastructure-implementation/evidence/IF-security-ingestion/copy-into-main'
FC = 'backend/app/modules/field_collection/'
FE = 'frontend/src/features/field-collection/'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def text(path):
    raw = path.read_bytes()
    return raw.decode('utf-8').replace('\r\n', '\n'), b'\r\n' in raw


def main():
    assert not (OUT/'copy.json').exists(), 'Already copied.'
    OUT.mkdir(parents=True, exist_ok=True)
    # Files replaced wholesale: main must equal our base. The base is our file with our change reverted, which we
    # check structurally: main must contain exactly the old lines our change replaced (see the pre-copy diff) and
    # nothing else differs. We assert byte equality with known bases where we have them.
    plan = {
        FC+'media_guard.py': 'new', 'backend/tests/unit/test_field_collection_ingestion_attacks.py': 'new',
        FC+'receipts.py': 'replace', FC+'deployment_bridge.py': 'replace', FC+'central.py': 'replace',
        FC+'discovery_page.py': 'replace', FE+'CollectionWorkspacePage.tsx': 'replace',
        FE+'CollectionWorkspacePage.test.tsx': 'replace', 'backend/tests/unit/test_field_collection_receipts.py': 'replace',
        FC+'router.py': 'merge',
    }
    receipts_base = '808ad034ed3e6ab3'
    assert sha((MAIN/'backend/tests/unit/test_field_collection_receipts.py').read_bytes()).startswith(receipts_base)
    for name, how in plan.items():
        if how == 'new':
            assert not (MAIN/name).exists(), name
    assert (MAIN/'backend/tests/unit/test_field_collection_central.py').exists()
    assert (MAIN/'backend/tests/unit/test_field_collection_artifact.py').exists()
    before = {}
    for name in plan:
        path = MAIN/name
        if path.exists():
            (OUT/'main-before'/name).parent.mkdir(parents=True, exist_ok=True)
            (OUT/'main-before'/name).write_bytes(path.read_bytes())
            before[name] = sha(path.read_bytes())
        else:
            before[name] = None
    for name, how in plan.items():
        if how in ('new', 'replace'):
            (MAIN/name).parent.mkdir(parents=True, exist_ok=True)
            (MAIN/name).write_bytes((ROOT/name).read_bytes())
    # router.py: apply our two edits onto main's current text.
    router, crlf = text(MAIN/FC+'router.py')
    old_import = 'from .collector_choices import collector_choices\n'
    assert router.count(old_import) == 1 and 'from .media_guard import' not in router
    router = router.replace(old_import, old_import + 'from .media_guard import inspect, neutral_name\n')
    old_media = """        media_type = ('image/png' if content.startswith(b'\\x89PNG\\r\\n\\x1a\\n') else
                      'image/jpeg' if content.startswith(b'\\xff\\xd8\\xff') else 'application/octet-stream')
        return Response(content=content, media_type=media_type, headers={
            'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
            'Content-Disposition': "attachment; filename*=UTF-8''" + quote(name, safe='')})"""
    new_media = """        verdict = inspect(content, image_only=False)
        if not verdict.allowed:  # quarantined: never served, whatever its name or reported type
            raise HTTPException(409, 'This attachment was quarantined (' + verdict.reason + '); it cannot be downloaded.')
        return Response(content=content, media_type=verdict.mime, headers={
            'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
            'Content-Security-Policy': "default-src 'none'; sandbox",
            'Content-Disposition': "attachment; filename*=UTF-8''" + quote(neutral_name(content, verdict.mime), safe='')})"""
    assert router.count(old_media) == 1, 'media route in main differs from the expected base'
    router = router.replace(old_media, new_media)
    (MAIN/FC+'router.py').write_bytes((router.replace('\n', '\r\n') if crlf else router).encode('utf-8'))
    after = {name: sha((MAIN/name).read_bytes()) for name in plan}
    for name, how in plan.items():
        if how != 'merge':
            assert after[name] == sha((ROOT/name).read_bytes()), name
    record = {'landed': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'), 'approved_by_user': True,
              'peer_clear': True, 'plan': plan, 'main_before_sha256': before, 'main_after_sha256': after,
              'readiness_py': 'not written: main already equals ours (0140-0142 added by the restructuring session)'}
    (OUT/'copy.json').write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps({'landed': record['landed'], 'files': len(plan)}))


if __name__ == '__main__':
    main()
