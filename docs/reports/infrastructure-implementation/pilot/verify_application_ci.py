#!/usr/bin/env python3
"""Run the established backend gates on a clean combined-source copy; redact exported output."""
import json
import os
import re
import runpy
import subprocess
import sys
import time
from pathlib import Path

BACKEND = Path('/ci-backend')
PRIVATE = Path('/ci-private')
REPORTS = Path('/if-reports')


def stage(name):
    # Import the installed Alembic before adding the app's shadow package.
    from alembic import command
    from alembic.config import Config
    sys.path.insert(0, str(BACKEND))
    os.chdir(BACKEND)
    if name == 'migrate':
        command.upgrade(Config(str(BACKEND / 'alembic.ini')), 'head')
        return 0
    if name == 'prepare-gis':
        sys.argv = [str(BACKEND / 'scripts/prepare_network_gis_test_db.py')]
        runpy.run_module('scripts.prepare_network_gis_test_db', run_name='__main__')
        return 0
    if name == 'pytest':
        import pytest
        return pytest.main(['tests/unit', 'tests/integration', 'tests/e2e', '-q', '--tb=short', '-p', 'no:cacheprovider'])
    raise RuntimeError('Unknown CI stage.')


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--stage':
        return stage(sys.argv[2])
    evidence = REPORTS / 'evidence/IF-4B.14'
    secrets = json.loads(Path('/field-tools/inbox-test/credentials.json').read_text())
    results = []
    stages = ('ruff', 'migrate', 'prepare-gis', 'pytest')
    if sys.argv[1:] == ['--resume-pytest']:
        previous = json.loads((evidence / 'combined-ci-stages.json').read_text())
        if (len(previous) != 4 or [entry['stage'] for entry in previous[:3]] != list(stages[:3])
                or any(entry['exit_code'] for entry in previous[:3]) or previous[-1]['stage'] != 'pytest'):
            raise RuntimeError('No successful setup gates are available for a scoped pytest retry.')
        results = previous[:3]
        stages = ('pytest',)
    for name in stages:
        command = (['ruff', 'check', 'app/'] if name == 'ruff' else
                   [sys.executable, str(Path(__file__)), '--stage', name])
        start = time.monotonic()
        log = PRIVATE / (name + '.txt')
        with log.open('w') as stream:
            result = subprocess.run(command, cwd=BACKEND if name == 'ruff' else '/tmp',
                                    stdout=stream, stderr=subprocess.STDOUT, timeout=3600, check=False)
        output = log.read_text(errors='replace')
        results.append({'stage': name, 'exit_code': result.returncode,
                        'duration_seconds': round(time.monotonic() - start, 3)})
        print(json.dumps(results[-1]), flush=True)
        (evidence / 'combined-ci-stages.json').write_text(json.dumps(results, indent=2) + '\n')
        if name in ('ruff', 'pytest'):
            exported = output
            for secret in secrets.values():
                exported = exported.replace(secret, '[REDACTED]')
            (evidence / ('combined-' + name + '.txt')).write_text(exported)
        if result.returncode:
            return result.returncode
    counts = {name: int(match.group(1)) if (match := re.search(r'(\d+) ' + name, output)) else 0
              for name in ('passed', 'failed', 'skipped', 'xfailed', 'xpassed', 'errors')}
    (evidence / 'combined-ci-counts.json').write_text(json.dumps(counts, indent=2) + '\n')
    if counts['failed'] or counts['errors'] or not counts['passed']:
        return 1
    print(json.dumps(counts), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
