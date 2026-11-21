#!/usr/bin/env python3
"""Capture only the owned workspace API delta and create a fresh test clone."""
import ast
import hashlib
import importlib.util
import json
import re
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MAIN = Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main')
REPORTS = ROOT / 'docs/reports/infrastructure-implementation'
EVIDENCE = REPORTS / 'evidence/IF-4B.17'


def prepare():
    if (EVIDENCE / 'backend-source.json').exists():
        raise RuntimeError('Preserve the existing workspace capture; do not replace it.')
    base = json.loads((REPORTS / 'evidence/IF-4B.16/source-snapshot.json').read_text())
    backend = MAIN / 'backend'
    files = {backend / name for name in base['files']}
    for directory in ('app', 'alembic', 'scripts'):
        files.update((backend / directory).rglob('*.py'))
    blobs = {file.relative_to(backend).as_posix(): file.read_bytes() for file in sorted(files)}
    hashes = {name: hashlib.sha256(value).hexdigest() for name, value in blobs.items()}
    changed = [name for name in hashes if hashes[name] != base['files'].get(name)]
    owned = ['app/modules/field_collection/intake.py', 'app/modules/field_collection/router.py',
             'app/modules/field_collection/workspace.py']
    assert all(name in changed for name in owned)
    external = [name for name in changed if name not in owned]
    # Preserve the restructuring work rather than overwriting it with 0129-era
    # source. Review its explicit linear migration and readiness compatibility.
    assert 'alembic/versions/0130_multi_package.py' in external
    assert 'app/modules/field_collection/readiness.py' in external
    revisions, parents = set(), set()
    for name, content in blobs.items():
        if '/versions/' not in name or not name.endswith('.py'):
            continue
        values = {}
        for node in ast.parse(content).body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in ('revision', 'down_revision'):
                        values[target.id] = ast.literal_eval(node.value)
        if 'revision' in values:
            revisions.add(values['revision'])
            parent = values['down_revision']
            parents.update(parent if isinstance(parent, (tuple, list)) else [parent])
            if values['revision'] == '0130':
                assert parent == 'if_collection_0002'
    assert revisions - parents == {'0130'}
    label = uuid4().hex[:16]
    folder = ROOT / '.if-tools/workspace-backend' / label
    source = folder / 'source'
    source.mkdir(parents=True, exist_ok=False)
    for name, value in blobs.items():
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
    assert hashes == {name: hashlib.sha256((MAIN / 'backend' / name).read_bytes()).hexdigest() for name in hashes}
    spec = importlib.util.spec_from_file_location('recovery_tool', Path(__file__).with_name('rehearse_recovery.py'))
    recovery = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    parent = json.loads((REPORTS / 'evidence/IF-4B.16/summary.json').read_text())['database']
    if not re.fullmatch(r'if_topology_[0-9a-f]{16}', parent):
        raise RuntimeError('Only the verified topology clone can be used.')
    database = 'if_workspace_' + label
    recovery.sql('postgres', 'CREATE DATABASE ' + recovery.ident(database) + ' TEMPLATE ' + recovery.ident(parent))
    metadata = {'files': hashes, 'host_snapshot_path': str(source), 'database': database,
                'base_phase': 'IF-4B.16', 'changed_files_from_base': changed,
                'source_database': parent, 'schema_head': '0130',
                'owned_source_delta': owned, 'restructuring_input_preserved': external,
                'uncommitted_source': True, 'production_deployment': False}
    (EVIDENCE / 'backend-source.json').write_text(json.dumps(metadata, indent=2) + '\n')
    (EVIDENCE / 'source-reconciliation.json').write_text(json.dumps({
        'prior_phase': 'IF-4B.16', 'new_linear_head': '0130', 'migration_parent': 'if_collection_0002',
        'external_input_files_preserved': external, 'shared_changes_overwritten': False,
        'readiness_compatibility_supplied_by_main': True,
        'restructuring_chunk_completion_not_asserted': True}, indent=2) + '\n')
    (ROOT / '.if-tools/workspace-backend/current.json').write_text(json.dumps(metadata, indent=2) + '\n')
    (ROOT / '.if-tools/workspace-backend.env').write_text('IF_WORKSPACE_SOURCE=' + source.as_posix()
        + '\nIF_WORKSPACE_ROOT=' + ROOT.as_posix() + '\nIF_WORKSPACE_TOOLS=' + (ROOT / '.if-tools').as_posix()
        + '\nIF_WORKSPACE_REPORTS=' + REPORTS.as_posix() + '\n')
    print(json.dumps({'captured_source_files': len(hashes), 'database': database, 'changed_files': changed,
                      'earlier_snapshots_and_databases_preserved': True}))


if __name__ == '__main__':
    prepare()
