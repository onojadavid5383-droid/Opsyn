#!/usr/bin/env python3
"""Same-cluster disposable recovery rehearsal, never a production restore command."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
REPORTS = ROOT / 'docs/reports/infrastructure-implementation'
EVIDENCE = REPORTS / 'evidence/IF-4B.15'
CONTAINER = 'opsyn-if-inbox-test-db-1'


class Refused(RuntimeError):
    pass


def command(arguments, *, data=None, timeout=120):
    result = subprocess.run(arguments, input=data, capture_output=True, timeout=timeout, check=False)
    if result.returncode:
        # Never echo SQL rows, credentials or raw binary archive data.
        raise Refused('Owned recovery command failed: ' + arguments[0])
    return result.stdout


def sql(database, statement):
    return command(['docker', 'exec', '-i', CONTAINER, 'psql', '-X', '-qAt', '-U', 'postgres',
                    '-d', database, '-v', 'ON_ERROR_STOP=1'], data=statement.encode()).decode().strip()


def ident(value):
    return '"' + value.replace('"', '""') + '"'


def canonical_checks(database, constraints):
    """Reparse trusted catalog CHECK SQL in transaction-local, empty temp tables.

    pg_dump round trips can expand array coercions in deparsed CHECK text. Use
    PostgreSQL's own parser, never a regex that could erase a real difference.
    Source business tables are read only; temporary objects are rolled back.
    """
    statements = ['BEGIN;']
    for index, row in enumerate(constraints):
        schema, table, _name, definition = row
        if not definition.startswith('CHECK '):
            continue
        probe = ident('if_restore_check_' + str(index))
        statements.extend(['CREATE TEMP TABLE ' + probe + ' (LIKE ' + ident(schema) + '.' + ident(table) + ');',
            'ALTER TABLE ' + probe + ' ADD CONSTRAINT if_probe ' + definition + ';',
            "SELECT json_build_array(" + str(index) + ",pg_get_constraintdef(oid)) FROM pg_constraint WHERE conrelid='"
            + probe + "'::regclass AND conname='if_probe';"])
    statements.append('ROLLBACK;')
    for index, definition in (json.loads(line) for line in sql(database, '\n'.join(statements)).splitlines()):
        constraints[index][3] = definition


def fingerprint(database):
    tables = json.loads(sql(database, """SELECT json_agg(json_build_array(n.nspname,c.relname) ORDER BY n.nspname,c.relname)
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname IN ('public','fc_inbox') AND c.relkind IN ('r','p')
          AND NOT EXISTS(SELECT 1 FROM pg_depend d WHERE d.classid='pg_class'::regclass
              AND d.objid=c.oid AND d.deptype='e' AND d.refclassid='pg_extension'::regclass)"""))
    queries = []
    for schema, table in tables:
        name = schema + '.' + table
        queries.append("SELECT json_build_object('table'," + "'" + name.replace("'", "''") + "',"
            "'rows',count(*),'sha256',encode(sha256(convert_to(coalesce(string_agg(h,'' ORDER BY h),''),'UTF8')),'hex')) "
            "FROM (SELECT encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex') h FROM "
            + ident(schema) + '.' + ident(table) + ' t) rows;')
    rows = [json.loads(line) for line in sql(database,
        'BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n' + '\n'.join(queries) + '\nCOMMIT;').splitlines()]
    security = json.loads(sql(database, """SELECT json_build_object(
        'head',(SELECT json_agg(version_num ORDER BY version_num) FROM alembic_version),
        'tables',(SELECT json_agg(json_build_array(n.nspname,c.relname,c.relrowsecurity,c.relforcerowsecurity,
            pg_get_userbyid(c.relowner),c.relacl::text) ORDER BY n.nspname,c.relname)
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname IN ('public','fc_inbox') AND c.relkind IN ('r','p')),
        'policies',(SELECT json_agg(to_jsonb(p) ORDER BY schemaname,tablename,policyname)
            FROM pg_policies p WHERE schemaname IN ('public','fc_inbox')),
        'constraints',(SELECT json_agg(json_build_array(n.nspname,t.relname,c.conname,pg_get_constraintdef(c.oid))
            ORDER BY n.nspname,t.relname,c.conname) FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid
            JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname IN ('public','fc_inbox')),
        'guard',(SELECT json_agg(pg_get_triggerdef(t.oid) ORDER BY t.tgname) FROM pg_trigger t
            WHERE t.tgrelid='public.field_submissions'::regclass AND NOT t.tgisinternal),
        'roles',(SELECT json_agg(json_build_array(rolname,rolsuper,rolbypassrls,rolcreaterole,rolcreatedb,
            rolreplication,rolcanlogin) ORDER BY rolname) FROM pg_roles
            WHERE rolname IN ('if_inbox_app','if_inbox_raw','opsyn_app')))"""))
    canonical_checks(database, security['constraints'])
    return {'tables': rows, 'security_sha256': hashlib.sha256(json.dumps(security, sort_keys=True).encode()).hexdigest(),
            'head': security['head']}


def validate_target(source, target):
    if not re.fullmatch(r'if_bridge_[0-9a-f]{16}', source):
        raise Refused('Source must be a recorded disposable application database.')
    if not re.fullmatch(r'if_recovery_[0-9a-f]{16}', target) or target == source:
        raise Refused('Target must be a fresh generated disposable recovery database.')
    exists = sql('postgres', "SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname='" + target + "')")
    if exists != 'f':
        raise Refused('Target database already exists; no overwrite is supported.')


def validate_archive(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise Refused('Backup checksum mismatch; restore was not started.')


def write(name, value):
    (EVIDENCE / name).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def main():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    source = json.loads((REPORTS / 'evidence/IF-4B.14/summary.json').read_text())['database']
    target = 'if_recovery_' + uuid4().hex[:16]
    validate_target(source, target)
    private = ROOT / '.if-tools/recovery' / target
    private.mkdir(parents=True, exist_ok=False)
    write('attempt-' + target + '.json', {'source_database': source, 'restored_database': target,
        'status': 'started', 'source_rows_are_never_written': True})
    archive = private / 'snapshot.dump'
    started = time.monotonic()
    before = fingerprint(source)
    if before['head'] != ['if_collection_0002']:
        raise Refused('Source revision does not match the verified application contract.')
    write('source-before.json', before)
    backup_start = time.monotonic()
    archive.write_bytes(command(['docker', 'exec', CONTAINER, 'pg_dump', '-U', 'postgres', '-d', source,
                                '--format=custom', '--no-owner'], timeout=300))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    backup_seconds = round(time.monotonic() - backup_start, 3)
    refusals = []
    for bad in (source, 'opsyn', 'postgres', 'if_recovery_not-generated'):
        try:
            validate_target(source, bad)
        except Refused:
            refusals.append(bad)
        else:
            raise AssertionError('Unsafe target was admitted.')
    corrupt = private / 'corrupt.dump'
    corrupt.write_bytes(archive.read_bytes()[:-1])
    try:
        validate_archive(corrupt, digest)
    except Refused:
        corrupt_refused = True
    else:
        raise AssertionError('Corrupted archive was admitted.')
    validate_archive(archive, digest)
    container_archive = '/tmp/' + target + '.dump'
    command(['docker', 'cp', str(archive), CONTAINER + ':' + container_archive])
    # Listing verifies the archive header/TOC before any target database is created.
    toc = command(['docker', 'exec', CONTAINER, 'pg_restore', '--list', container_archive])
    (private / 'archive-list.txt').write_bytes(toc)
    validate_target(source, target)
    sql('postgres', 'CREATE DATABASE ' + ident(target))
    try:
        validate_target(source, target)
    except Refused:
        existing_refused = True
    else:
        raise AssertionError('Existing target was admitted.')
    restore_start = time.monotonic()
    command(['docker', 'exec', CONTAINER, 'pg_restore', '-U', 'postgres', '-d', target,
             '--single-transaction', '--exit-on-error', '--no-owner', container_archive], timeout=300)
    restored = fingerprint(target)
    restore_seconds = round(time.monotonic() - restore_start, 3)
    write('restored-before-probe.json', restored)
    if restored != before:
        raise AssertionError('Restored records/security differ; preserve both fingerprints for diagnosis.')
    after = fingerprint(source)
    write('source-after-restore.json', after)
    if before != after:
        raise AssertionError('Source changed during disposable restore.')
    metadata = {'source_database': source, 'restored_database': target, 'archive_sha256': digest,
                'archive_bytes': archive.stat().st_size, 'backup_seconds': backup_seconds,
                'restore_and_compare_seconds': restore_seconds,
                'prepare_seconds': round(time.monotonic() - started, 3), 'tables_compared': len(before['tables']),
                'rows_compared': sum(row['rows'] for row in before['tables']),
                'source_unchanged': True, 'restored_data_and_security_match': True,
                'unsafe_targets_refused': refusals, 'existing_target_refused': existing_refused,
                'corrupt_archive_refused_before_restore': corrupt_refused,
                'global_roles_restored': False, 'existing_same_cluster_roles_reused': True,
                'production_rpo_rto_proven': False, 'wal_pitr_implemented': False}
    write('restore-summary.json', metadata)
    (ROOT / '.if-tools/recovery/current.json').write_text(json.dumps({**metadata,
        'archive': str(archive), 'private': str(private)}, indent=2) + '\n')
    print(json.dumps(metadata, indent=2))


if __name__ == '__main__':
    main()
