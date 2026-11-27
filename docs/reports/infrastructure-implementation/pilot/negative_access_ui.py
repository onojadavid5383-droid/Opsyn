"""IF-4B.26B negative controls on the staged snapshot only: each mutation must fail its test; bytes restored."""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
EVIDENCE = ROOT/'docs/reports/infrastructure-implementation/evidence/IF-4B.26B'
PAGE = 'src/features/field-collection/CollectionAssignmentsPage.tsx'
TEST = 'src/features/field-collection/CollectionAssignmentsPage.test.tsx'
MUTATIONS = {
    'retry-new-key': ("onClick={() => change.mutate(attempt)}",
                      "onClick={() => change.mutate({ ...attempt, idempotency_key: crypto.randomUUID() })}",
                      'retries a failed change with the exact same key'),
    'denied-history-shown': ("if (history.isError && isDenied(history.error)) return null;", "",
                             'shows no access controls when the access history is denied'),
}


def main():
    meta = json.loads((ROOT/'.if-tools/access-ui.json').read_text())
    frontend = Path(meta['frontend_snapshot'])
    page = frontend/PAGE
    original = page.read_bytes()
    assert hashlib.sha256(original).hexdigest() == meta['owned_sha256'][PAGE]
    results = {}
    for name, (old, new, expected) in MUTATIONS.items():
        text = original.decode()
        assert text.count(old) == 1, name
        try:
            page.write_text(text.replace(old, new), encoding='utf-8', newline='')
            run = subprocess.run(['node', 'node_modules/vitest/vitest.mjs', 'run', TEST, '--maxWorkers=1', '--testTimeout=15000'],
                                 cwd=frontend, capture_output=True, text=True, encoding='utf-8', check=False)
        finally:
            page.write_bytes(original)
        output = run.stdout+run.stderr
        (EVIDENCE/('negative-'+name+'.txt')).write_text(output, encoding='utf-8')
        failed = [line.strip() for line in output.splitlines() if line.strip().startswith(('×', 'FAIL'))]
        results[name] = {'exit_code': run.returncode, 'expected_failure': expected,
                         'caught': run.returncode != 0 and any(expected in line for line in failed),
                         'failed_lines': failed[:6]}
    assert hashlib.sha256(page.read_bytes()).hexdigest() == meta['owned_sha256'][PAGE], 'Restore failed.'
    results['restored'] = True
    (EVIDENCE/'negative-controls.json').write_text(json.dumps(results, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0 if all(v['caught'] for k, v in results.items() if k != 'restored') else 1


if __name__ == '__main__':
    raise SystemExit(main())
