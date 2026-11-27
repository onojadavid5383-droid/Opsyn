"""U39 (user-approved 20 Nov, after the restructuring session's "clear"): add segno==1.6.6 to main's
backend/requirements-dev.txt, the lock the test image installs, exactly as `make lock` would place it."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TARGET = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/backend/requirements-dev.txt')
OUT = ROOT/'docs/reports/infrastructure-implementation/evidence/U39-segno-dev-lock'
ANCHOR = 'sentry-sdk==2.73.0 \\\n'
BLOCK = ('segno==1.6.6 \\\n'
         '    --hash=sha256:28c7d081ed0cf935e0411293a465efd4d500704072cdb039778a2ab8736190c7 \\\n'
         '    --hash=sha256:e60933afc4b52137d323a4434c8340e0ce1e58cec71439e46680d4db188f11b3\n'
         '    # via\n'
         '    #   -c requirements.txt\n'
         '    #   -r requirements.in\n')


def main():
    assert not (OUT/'copy.json').exists(), 'Already written.'
    raw = TARGET.read_bytes()
    text = raw.decode('utf-8')
    checks = {'lf_only': '\r\n' not in text, 'segno_absent': 'segno' not in text, 'anchor_once': text.count(ANCHOR) == 1}
    print(checks)
    assert all(checks.values()), checks
    (OUT/'main-before').mkdir(parents=True, exist_ok=True)
    (OUT/'main-before/requirements-dev.txt').write_bytes(raw)
    TARGET.write_bytes(text.replace(ANCHOR, BLOCK + ANCHOR).encode('utf-8'))
    record = {'file': 'backend/requirements-dev.txt', 'landed': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),
              'main_before_sha256': hashlib.sha256(raw).hexdigest(), 'main_after_sha256': hashlib.sha256(TARGET.read_bytes()).hexdigest(),
              'approved_by_user': True, 'peer_clear': True}
    (OUT/'copy.json').write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps(record))


if __name__ == '__main__':
    main()
