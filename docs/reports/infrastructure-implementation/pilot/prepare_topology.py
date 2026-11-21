#!/usr/bin/env python3
"""Create one disposable topology clone and private, dedicated system identity."""
import importlib.util
import json
import re
import secrets
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
REPORTS = ROOT / 'docs/reports/infrastructure-implementation'
EVIDENCE = REPORTS / 'evidence/IF-4B.16'


def prepare():
    spec = importlib.util.spec_from_file_location('recovery_tool', Path(__file__).with_name('rehearse_recovery.py'))
    recovery = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    source = json.loads((REPORTS / 'evidence/IF-4B.15/restore-summary.json').read_text())['restored_database']
    if not re.fullmatch(r'if_recovery_[0-9a-f]{16}', source):
        raise RuntimeError('Only the verified disposable restore may be cloned.')
    label = uuid4().hex[:16]
    database, role = 'if_topology_' + label, 'if_topology_system_' + label
    private = ROOT / '.if-tools/topology' / label
    private.mkdir(parents=True, exist_ok=False)
    credentials = {'system_role': role, 'system_password': secrets.token_hex(32),
                   'secret_key': secrets.token_hex(32)}
    # All identifiers are generated internally, and passwords are hex only.
    recovery.sql('postgres', 'CREATE DATABASE ' + recovery.ident(database) + ' TEMPLATE ' + recovery.ident(source))
    recovery.sql('postgres', 'CREATE ROLE ' + recovery.ident(role) + " LOGIN PASSWORD '" + credentials['system_password']
        + "' BYPASSRLS NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION")
    recovery.sql(database, 'GRANT CONNECT ON DATABASE ' + recovery.ident(database) + ' TO ' + recovery.ident(role)
        + '; GRANT USAGE ON SCHEMA public TO ' + recovery.ident(role)
        + '; GRANT SELECT ON public.users,public.roles,public.staff_profiles,public.user_scopes TO ' + recovery.ident(role))
    (private / 'credentials.json').write_text(json.dumps(credentials, indent=2) + '\n')
    metadata = {'database': database, 'source_database': source, 'system_role': role,
                'private_relative': private.relative_to(ROOT / '.if-tools').as_posix(),
                'production_environment': False, 'shared_source_modified': False}
    (ROOT / '.if-tools/topology/current.json').write_text(json.dumps(metadata, indent=2) + '\n')
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / 'preparation.json').write_text(json.dumps(metadata, indent=2) + '\n')
    print(json.dumps(metadata, indent=2))


if __name__ == '__main__':
    prepare()
