#!/usr/bin/env python3
"""User-authorized additive integration; preserve pre-existing restructuring work."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
EVIDENCE = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-4B.14'
SHARED = {'backend/main.py', 'backend/app/core/config.py', 'backend/alembic.ini', 'backend/alembic/env.py',
          'backend/app/events/bus.py'}
PLANS = {'docs/plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md', 'docs/plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md'}
PREFIX = 'docs/reports/infrastructure-implementation/'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture():
    target = EVIDENCE / 'main-before.json'
    if target.exists():
        raise RuntimeError('Refusing to overwrite the shared-source baseline.')
    if not (MAIN / 'backend/main.py').is_file() or not (MAIN / '.git').exists():
        raise RuntimeError('Expected shared application checkout is absent.')
    names = set()
    for args in (['ls-files', '-z'], ['ls-files', '--others', '--exclude-standard', '-z']):
        result = subprocess.run(['git', '-c', 'safe.directory=' + MAIN.as_posix(), '-C', str(MAIN), *args],
                                capture_output=True, check=True)
        names.update(name.decode('utf-8') for name in result.stdout.split(b'\0') if name)
    files = {}
    for name in sorted(names):
        path = MAIN / name
        if (not path.is_file() or any(part in {'.git', '.if-tools', '.agents', '.codex', '.claude',
                '__pycache__', 'node_modules'} for part in Path(name).parts)
                or path.name.startswith('.env') or path.suffix in {'.pyc', '.pyo'}):
            continue
        if not path.resolve().is_relative_to(MAIN.resolve()):
            raise RuntimeError('Source path escapes shared checkout.')
        files[name] = digest(path)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({'date': '2026-11-13', 'user_shared_handover_confirmed': True,
        'committed_combined_baseline': False, 'files': files, 'permitted_shared_edits': sorted(SHARED),
        'owned_plans': sorted(PLANS), 'owned_report_prefix': PREFIX}, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'baseline_files': len(files), 'baseline_overwritten': False,
                      'existing_field_collection_module': (MAIN / 'backend/app/modules/field_collection').exists()}))


def sync():
    if not (EVIDENCE / 'main-before.json').is_file():
        raise RuntimeError('Capture shared-source provenance first.')
    manifest = EVIDENCE / 'copied-files.json'
    before = json.loads(manifest.read_text()) if manifest.exists() else {}
    copies = {}
    module = ROOT / 'backend/app/modules/field_collection'
    pairs = [(path, path.relative_to(ROOT)) for path in module.rglob('*')
             if path.is_file() and path.suffix in {'.py', '.sql', '.md', '.json'}]
    pairs += [(path, path.relative_to(ROOT)) for path in (ROOT / 'backend/tests/unit').glob('test_field_collection_*.py')]
    fixtures = ROOT / 'backend/tests/fixtures/field_collection'
    pairs += [(path, path.relative_to(ROOT)) for path in fixtures.rglob('*')
              if path.is_file() and path.suffix in {'.py', '.json'}]
    pairs += [(path, Path('backend/contract_tests/field_collection') / path.name)
              for path in (ROOT / 'backend/tests/integration').glob('test_field_collection_*db.py')]
    # Preflight every destination before copying any source.
    for source, relative in pairs:
        target, key = MAIN / relative, relative.as_posix()
        if target.exists() and digest(target) not in (digest(source), before.get(key)):
            raise RuntimeError('Destination has an unowned change: ' + key)
    for source, relative in pairs:
        target = MAIN / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        copies[relative.as_posix()] = digest(target)
    manifest.write_text(json.dumps(copies, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'owned_files_synchronized': len(copies), 'shared_entry_points_overwritten': False,
                      'native_contract_directory': 'backend/contract_tests/field_collection'}))


def verify():
    baseline = json.loads((EVIDENCE / 'main-before.json').read_text())['files']
    changed = [name for name, value in baseline.items() if name not in SHARED | PLANS
               and not name.startswith(PREFIX)
               and (not (MAIN / name).is_file() or digest(MAIN / name) != value)]
    if changed:
        raise RuntimeError('Unexpected changes outside integration boundary: ' + ','.join(changed))
    result = {'pre_existing_files_checked': len(baseline), 'unrelated_files_unchanged': True,
              'permitted_shared_edits': sorted(SHARED)}
    (EVIDENCE / 'preservation.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('capture', 'sync', 'verify'))
    globals()[parser.parse_args().mode]()
