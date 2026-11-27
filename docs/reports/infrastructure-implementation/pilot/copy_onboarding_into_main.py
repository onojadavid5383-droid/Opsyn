"""IF-4B.26C copy into main (user-approved 20 Nov; only after the restructuring session's "clear").

Re-checks everything at write time, backs up every main file it changes, then writes exactly:
- the 9 verified backend files (IF-4B.26C-A owned delta);
- the 7 verified frontend files (IF-4B.26C-B owned overlay);
- the reviewed App.tsx / navigation.ts insertion (applied to main's current copies, anchors exactly once);
- segno==1.6.6 in requirements.in and the hash-pinned requirements.txt (wheel + sdist hashes from PyPI).
"""
import hashlib
import importlib.util
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
EVID = ROOT/'docs/reports/infrastructure-implementation/evidence'
OUT = EVID/'IF-4B.26C-copy-into-main'
FC = 'app/modules/field_collection/'
SEGNO_IN = '\r\n# \u2500\u2500 Field collection onboarding (IF-4B.26C): ODK Collect setup code as PNG \u2500\u2500\r\nsegno>=1.6,<2.0\r\n'
SEGNO_TXT = ('segno==1.6.6 \\\n'
             '    --hash=sha256:28c7d081ed0cf935e0411293a465efd4d500704072cdb039778a2ab8736190c7 \\\n'
             '    --hash=sha256:e60933afc4b52137d323a4434c8340e0ce1e58cec71439e46680d4db188f11b3\n'
             '    # via -r requirements.in\n')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def heads():
    revs = {}
    for folder in (MAIN/'backend/alembic/versions', MAIN/'backend'/FC/'migrations/versions'):
        for f in folder.glob('*.py'):
            s = f.read_text(encoding='utf-8')
            r = re.search(r"^revision\s*(?::[^=]*)?=\s*['\"]([^'\"]+)", s, re.M)
            dr = re.search(r"^down_revision\s*(?::[^=]*)?=\s*(.+)$", s, re.M)
            if r:
                revs[r.group(1)] = re.findall(r"['\"]([^'\"]+)['\"]", dr.group(1)) if dr else []
    return sorted(set(revs) - {p for ps in revs.values() for p in ps})


def main():
    assert not (OUT/'copy.json').exists(), 'Already copied; refuse a second copy.'
    be = json.loads((EVID/'IF-4B.26C-A/backend-source.json').read_text())
    fe = json.loads((EVID/'IF-4B.26C-B/frontend-source.json').read_text())
    backend = be['owned_delta']
    frontend = fe['owned_overlay']
    assert all(sha(ROOT/'backend'/n) == d for n, d in be['owned_delta_sha256'].items()), 'Worktree backend != verified.'
    assert all(sha(ROOT/'frontend'/n) == fe['owned_sha256'][n] for n in frontend), 'Worktree frontend != verified.'
    assert all(sha(MAIN/'frontend'/n) == d for n, d in fe['main_shared_before_sha256'].items()), 'Main App.tsx/navigation.ts moved.'
    assert not any((MAIN/'frontend'/n).exists() for n in frontend), 'A new UI file already exists in main.'
    assert heads() == ['0139'], ('Main head moved; re-chain if_collection_0004 first', heads())
    mfc = {p.relative_to(MAIN/'backend').as_posix(): sha(p) for p in (MAIN/'backend'/FC).rglob('*.py') if '__pycache__' not in p.parts}
    wfc = {p.relative_to(ROOT/'backend').as_posix(): sha(p) for p in (ROOT/'backend'/FC).rglob('*.py') if '__pycache__' not in p.parts}
    assert {k: v for k, v in mfc.items() if k not in backend} == {k: v for k, v in wfc.items() if k not in backend}, 'FC drift.'
    req_in, req_txt = MAIN/'backend/requirements.in', MAIN/'backend/requirements.txt'
    assert 'segno' not in req_in.read_text(encoding='utf-8') and 'segno' not in req_txt.read_text()
    spec = importlib.util.spec_from_file_location('ui', Path(__file__).with_name('prepare_onboarding_ui.py'))
    ui = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ui)

    targets = ([('backend', n) for n in backend] + [('frontend', n) for n in frontend]
               + [('frontend', n) for n in ui.ROUTE_EDITS] + [('backend', 'requirements.in'), ('backend', 'requirements.txt')])
    before = {}
    for side, name in targets:
        path = MAIN/side/name
        if path.exists():
            (OUT/'main-before'/side/name).parent.mkdir(parents=True, exist_ok=True)
            (OUT/'main-before'/side/name).write_bytes(path.read_bytes())
            before[f'{side}/{name}'] = sha(path)
        else:
            before[f'{side}/{name}'] = None

    for name in backend:
        (MAIN/'backend'/name).parent.mkdir(parents=True, exist_ok=True)
        (MAIN/'backend'/name).write_bytes((ROOT/'backend'/name).read_bytes())
    for name in frontend:
        (MAIN/'frontend'/name).write_bytes((ROOT/'frontend'/name).read_bytes())
    for name, edits in ui.ROUTE_EDITS.items():
        raw = (MAIN/'frontend'/name).read_bytes()
        crlf = b'\r\n' in raw
        text = ui.insert_after(raw.decode('utf-8').replace('\r\n', '\n'), edits, name)
        (MAIN/'frontend'/name).write_bytes((text.replace('\n', '\r\n') if crlf else text).encode('utf-8'))
    text_in = req_in.read_bytes().decode('utf-8')
    req_in.write_bytes((text_in.rstrip('\r\n') + '\r\n' + SEGNO_IN).encode('utf-8'))
    text_txt = req_txt.read_text()
    anchor = 'sentry-sdk==2.73.0 \\\n'
    assert text_txt.count(anchor) == 1
    req_txt.write_text(text_txt.replace(anchor, SEGNO_TXT + anchor))
    landed = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
    after = {f'{side}/{name}': sha(MAIN/side/name) for side, name in targets}
    for name in backend:
        assert after[f'backend/{name}'] == be['owned_delta_sha256'][name]
    for name in frontend:
        assert after[f'frontend/{name}'] == fe['owned_sha256'][name]
    for name in ui.ROUTE_EDITS:  # main's current copy + the insertion == the staged, verified copy
        assert after[f'frontend/{name}'] == fe['owned_sha256'][name], 'Route insertion differs from the verified staging.'
    record = {'landed': landed, 'approved_by_user': True, 'peer_clear': True, 'files_written': len(targets),
              'main_before_sha256': before, 'main_after_sha256': after, 'heads_before': ['0139']}
    (OUT/'copy.json').write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps({'landed': landed, 'files_written': len(targets)}))


if __name__ == '__main__':
    main()
