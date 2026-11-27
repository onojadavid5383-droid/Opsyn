"""Fingerprint the disposable 0134 clone after a stage; compare with the 0130 baseline."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
EVIDENCE = ROOT/'docs/reports/infrastructure-implementation/evidence/IF-4B.24/head-0134'


def main(stage):
    assert stage in ('upgrade-first', 'downgrade', 'upgrade-restored', 'final')
    spec = importlib.util.spec_from_file_location('recovery', Path(__file__).with_name('rehearse_recovery.py'))
    recovery = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    meta = json.loads((EVIDENCE/'backend-source.json').read_text())
    before = json.loads((EVIDENCE/'source-database-before.json').read_text())
    after = recovery.fingerprint(meta['regression_database'])
    assert recovery.fingerprint(meta['source_database']) == before, 'Source database changed.'
    old = {row['table']: row for row in before['tables']}
    new = {row['table']: row for row in after['tables']}
    summary = {'stage': stage, 'head': after['head'], 'tables_before': len(old), 'tables_after': len(new),
               'added_tables': sorted(set(new)-set(old)), 'removed_tables': sorted(set(old)-set(new)),
               'row_count_changes': sorted(t for t in old if t in new and old[t]['rows'] != new[t]['rows']),
               'row_hash_changes': sorted(t for t in old if t in new and old[t]['sha256'] != new[t]['sha256']),
               'security_equal_to_0130': after['security_sha256'] == before['security_sha256'],
               'source_database_unchanged': True}
    (EVIDENCE/(stage+'-fingerprint.json')).write_text(json.dumps(after, indent=2)+'\n')
    (EVIDENCE/(stage+'-comparison.json')).write_text(json.dumps(summary, indent=2)+'\n')
    print(json.dumps(summary))


if __name__ == '__main__':
    main(sys.argv[1])
