"""User-approved (20 Nov) cleanup of the shared IF test server: drop disposable if_bridge_* / if_assignment_* clones.

Kept: every database any harness pointer or evidence names as a template/source/parent, every database still named by
a current .if-tools pointer, and every other prefix. The 0130 template and browser-lineage parent are fingerprinted
before and after. `plan` writes the list; `drop` drops exactly that list (no FORCE: a connected database is refused).
"""
import importlib.util
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
REPORTS = ROOT/'docs/reports/infrastructure-implementation'
OUT = REPORTS/'evidence/test-server-cleanup-2026-11-20'
PATTERN = re.compile(r'^if_(bridge|assignment)_[0-9a-f]{16}$')
REFERENCE = re.compile(r'"(?:template_database|source_database|template|database|parent)": "(if_[a-z_]+[0-9a-f]{16})"')
GUARDED = ('if_discovery_c4a163563de847ce', 'if_brief_89a853560b204b53')


def tools():
    spec = importlib.util.spec_from_file_location('recovery', Path(__file__).with_name('rehearse_recovery.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def referenced():
    names = set()
    for path in list((ROOT/'.if-tools').rglob('*.json')) + list(REPORTS.rglob('*.json')):
        try:
            names.update(REFERENCE.findall(path.read_text(encoding='utf-8', errors='ignore')))
        except OSError:
            continue
    return names


def plan():
    OUT.mkdir(parents=True, exist_ok=True)
    t = tools()
    names = t.sql('postgres', 'SELECT datname FROM pg_database WHERE NOT datistemplate ORDER BY 1').split()
    keep_refs = referenced()
    pointers = set()
    for path in (ROOT/'.if-tools').glob('*/current.json'):
        pointers.update(REFERENCE.findall(path.read_text()))
    sources = {n for n in keep_refs if n in names} - set()
    evidence_sources = set()
    for path in REPORTS.rglob('*.json'):
        text = path.read_text(encoding='utf-8', errors='ignore')
        evidence_sources.update(re.findall(r'"(?:template_database|source_database|template|parent)": "(if_[a-z_]+[0-9a-f]{16})"', text))
    keep = set(GUARDED) | evidence_sources | pointers
    drop = [n for n in names if PATTERN.match(n) and n not in keep]
    size = t.sql('postgres', "SELECT pg_size_pretty(sum(pg_database_size(datname))) FROM pg_database WHERE datname = ANY(ARRAY["
                 + ','.join("'" + n + "'" for n in drop) + "]::text[])") if drop else '0'
    record = {'planned_at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'drop': drop, 'drop_count': len(drop),
              'drop_size': size, 'kept_pattern_matches': sorted(n for n in names if PATTERN.match(n) and n in keep),
              'kept_other': sorted(n for n in names if not PATTERN.match(n)), 'guarded_fingerprints': {g: t.fingerprint(g) for g in GUARDED},
              'referenced_unused_in_planning': len(sources)}
    (OUT/'plan.json').write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps({k: record[k] for k in ('drop_count', 'drop_size', 'kept_pattern_matches')}, indent=2))


def drop():
    t = tools()
    record = json.loads((OUT/'plan.json').read_text())
    dropped, refused = [], []
    for name in record['drop']:
        assert PATTERN.match(name) and name not in GUARDED
        try:
            t.sql('postgres', 'DROP DATABASE ' + t.ident(name))
            dropped.append(name)
        except Exception as error:  # noqa: BLE001 -- e.g. a connected database; recorded, never forced
            refused.append({'database': name, 'reason': type(error).__name__})
    after = {g: t.fingerprint(g) for g in GUARDED}
    result = {'dropped_at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'dropped': len(dropped), 'refused': refused,
              'guarded_unchanged': after == record['guarded_fingerprints'],
              'remaining': t.sql('postgres', "SELECT count(*)||' databases, '||pg_size_pretty(sum(pg_database_size(datname))) "
                                 "FROM pg_database WHERE NOT datistemplate")}
    (OUT/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    plan() if sys.argv[1] == 'plan' else drop()
