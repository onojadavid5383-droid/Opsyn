#!/usr/bin/env python3
"""Create a new regression clone; never run destructive fixtures on the browser DB."""
import importlib.util
import json
import re
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
REPORTS = ROOT / 'docs/reports/infrastructure-implementation'
EVIDENCE = REPORTS / 'evidence/IF-4B.18'


def prepare():
    output = EVIDENCE / 'regression-database.json'
    if output.exists():
        raise RuntimeError('Preserve the prior regression clone and its evidence.')
    meta = json.loads((ROOT / '.if-tools/workspace-backend/current.json').read_text())
    source = meta['database']
    assert re.fullmatch(r'if_workspace_[0-9a-f]{16}', source)
    target = 'if_bridge_' + uuid4().hex[:16]
    spec = importlib.util.spec_from_file_location('recovery_sql', Path(__file__).with_name('rehearse_recovery.py'))
    recovery = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    assert recovery.sql('postgres', "SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname='"+target+"')") == 'f'
    recovery.sql('postgres', 'CREATE DATABASE ' + recovery.ident(target) + ' TEMPLATE ' + recovery.ident(source))
    output.write_text(json.dumps({'database': target, 'source_database': source,
        'schema_head': '0130', 'browser_database_used_for_further_regression_fixtures': False,
        'migration_or_production_changes': False}, indent=2)+'\n')
    print(json.dumps({'new_regression_database':target,'source_preserved':True}))


if __name__ == '__main__':
    prepare()
