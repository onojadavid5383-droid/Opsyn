"""IF-4B.26C-B frontend gates on the staged snapshot: unit | navigation | lint | typecheck | build."""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
EVIDENCE = ROOT/'docs/reports/infrastructure-implementation/evidence/IF-security-ingestion/ui'
COMMANDS = {
    'unit': ['node', 'node_modules/vitest/vitest.mjs', 'run', 'src/features/field-collection', '--maxWorkers=1',
             '--testTimeout=15000'],
    'navigation': ['node', 'node_modules/vitest/vitest.mjs', 'run', 'src/__tests__/shell.test.tsx',
                   'src/__tests__/project-collections.test.tsx', 'src/__tests__/task-scope-views.test.tsx', '--maxWorkers=1'],
    'full': ['node', 'node_modules/vitest/vitest.mjs', 'run'],
    'onboarding-nav': ['node', 'node_modules/vitest/vitest.mjs', 'run', 'src/features/field-collection/onboarding.navigation.test.ts',
                       'src/features/field-collection/assignment.navigation.test.ts', 'src/features/field-collection/publication.navigation.test.ts'],
    'lint': ['node', 'node_modules/eslint/bin/eslint.js', 'src/features/field-collection', '--report-unused-disable-directives'],
    'typecheck': ['node', 'node_modules/typescript/bin/tsc', '--noEmit'],
    'build': ['npm.cmd', 'run', 'build'],
}


def main(stage, label):
    meta = json.loads((ROOT/'.if-tools/security-ui.json').read_text())
    frontend = Path(meta['frontend_snapshot'])
    for name, digest in meta['owned_sha256'].items():
        assert hashlib.sha256((frontend/name).read_bytes()).hexdigest() == digest, 'Staged overlay changed: '+name
    environment = {k: v for k, v in os.environ.items() if not k.startswith('VITE_')}
    environment.update(VITE_API_BASE_URL='/api/v1', VITE_API_PROXY_TARGET='http://127.0.0.1:18092')
    started = time.monotonic()
    with (EVIDENCE/(label+'.txt')).open('w', encoding='utf-8') as output:
        result = subprocess.run(COMMANDS[stage], cwd=frontend, env=environment, stdout=output,
                                stderr=subprocess.STDOUT, timeout=900, check=False)
    record = {'stage': stage, 'exit_code': result.returncode, 'duration_seconds': round(time.monotonic()-started, 3),
              'isolated_source': True, 'private_dotenv_loaded': False}
    (EVIDENCE/(label+'.json')).write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps(record))
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'frontend-'+sys.argv[1]))
