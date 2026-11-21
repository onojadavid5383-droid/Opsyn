"""Frozen v0001 migration implementation; no startup or automatic schema adoption.

Only an online Alembic migration owner may call installation/removal. Future
schema changes need a new revision, not edits to this bundle or its hash pin.
"""
import hashlib
import json
from pathlib import Path
import re

BUNDLE = Path(__file__).parent / 'migrations/sql/v0001'
MANIFEST_SHA256 = '4e3ced248107653bc2d0979bfc688c3cc4e78ae0b2ff1babeb7ff8be1a5dcbb5'
ACTORS = {
    'work_items': ('assigned_user_id', 'reviewer_user_id'), 'dispatches': ('forwarded_by',),
    'connections': ('created_by',), 'connection_events': ('actor_id',),
    'intake_bindings': ('created_by',), 'work_receipts': ('captured_by',),
    'work_issuances': ('issued_by',), 'publication_jobs': ('prepared_by',),
    'publication_confirmations': ('confirmed_by',), 'deliveries': ('delivered_by',),
    'discovery_pages': ('created_by',), 'discovery_attempts': ('captured_by',),
    'discovery_completions': ('completed_by',), 'discovery_jobs': ('requested_by',),
    'discovery_job_events': ('actor_id',),
}


def split_sql(script):
    """Split the pinned PostgreSQL scripts, preserving strings/comments/functions."""
    result, start, index, state, depth, meaningful = [], 0, 0, None, 0, False
    escaped = False
    while index < len(script):
        char, pair = script[index], script[index:index + 2]
        if state == 'line':
            if char == '\n':
                state = None
        elif state == 'block':
            if pair == '/*':
                depth += 1
                index += 1
            elif pair == '*/':
                depth -= 1
                index += 1
                if depth == 0:
                    state = None
        elif state in ("'", '"'):
            if escaped and char == '\\':
                index += 1
            elif char == state:
                if index + 1 < len(script) and script[index + 1] == state:
                    index += 1
                else:
                    state, escaped = None, False
        elif state is not None:
            if script.startswith(state, index):
                index += len(state) - 1
                state = None
        elif pair == '--':
            state = 'line'
            index += 1
        elif pair == '/*':
            state, depth = 'block', 1
            index += 1
        elif char in ("'", '"'):
            state, meaningful = char, True
            escaped = (char == "'" and index > 0 and script[index - 1] in 'Ee'
                       and (index == 1 or not (script[index - 2].isalnum() or script[index - 2] == '_')))
        elif char == '$' and (match := re.match(r'\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$', script[index:])):
            state, meaningful = match.group(), True
            index += len(state) - 1
        elif char == ';':
            if meaningful:
                result.append(script[start:index].strip())
            start, meaningful = index + 1, False
        elif not char.isspace():
            meaningful = True
        index += 1
    if state not in (None, 'line'):
        raise ValueError('Unterminated PostgreSQL statement in migration bundle.')
    if meaningful:
        result.append(script[start:].strip())
    return tuple(result)


def load_bundle(path=None):
    path = BUNDLE if path is None else Path(path)
    raw = (path / 'manifest.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA256:
        raise ValueError('Versioned migration manifest changed.')
    manifest = json.loads(raw)
    scripts = []
    for item in manifest['files']:
        if not re.fullmatch(r'[a-z_]+\.sql', item['name']):
            raise ValueError('Invalid migration asset name.')
        content = (path / item['name']).read_bytes()
        if hashlib.sha256(content).hexdigest() != item['sha256']:
            raise ValueError('Versioned migration SQL changed.')
        scripts.append(content.decode('utf-8'))
    statements = tuple(statement for script in scripts for statement in split_sql(script))
    tables = tuple(re.findall(r'CREATE TABLE fc_inbox\.([a-z_]+)', '\n'.join(scripts)))
    if not tables or len(tables) != len(set(tables)):
        raise ValueError('Invalid migration table manifest.')
    return statements, tables


def _execute(bind, statement, values=None):
    from sqlalchemy import text
    return bind.execute(text(statement), values or {})


def _maintenance(bind):
    _execute(bind, "SELECT pg_advisory_xact_lock(hashtextextended('opsyn:field_collection:v0001',0))")
    # A non-bypassing owner must fail rather than mistake RLS-hidden rows for
    # empty evidence. Never use these privileges for application requests.
    _execute(bind, 'SET LOCAL row_security=off')


def _grant_roles(bind, roles, tables):
    if roles is None:
        return  # secure schema-only installation; no PUBLIC/runtime grants
    if not isinstance(roles, dict) or set(roles) != {'application', 'inbox'}:
        raise ValueError('Explicit application and inbox roles are required together.')
    if roles['application'] == roles['inbox']:
        raise ValueError('Application and raw inbox roles must be distinct.')
    quoted = {}
    for kind, name in roles.items():
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,62}', name):
            raise ValueError('Invalid runtime role name.')
        flags = _execute(bind, '''SELECT rolsuper,rolbypassrls,rolname=current_user AS is_owner
            FROM pg_roles WHERE rolname=:r''', {'r': name}).mappings().first()
        if flags is None or flags['rolsuper'] or flags['rolbypassrls'] or flags['is_owner']:
            raise ValueError('Runtime roles must exist and be restricted non-owner roles.')
        quoted[kind] = bind.dialect.identifier_preparer.quote(name)
    app, inbox = quoted['application'], quoted['inbox']
    for role in (app, inbox):
        _execute(bind, f'GRANT USAGE ON SCHEMA fc_inbox TO {role}')
    _execute(bind, f'GRANT SELECT ON ALL TABLES IN SCHEMA fc_inbox TO {app}')
    app_insert = [table for table in tables if table not in ('receipts', 'observations', 'media')]
    _execute(bind, 'GRANT INSERT ON ' + ','.join(f'fc_inbox.{t}' for t in app_insert) + f' TO {app}')
    for table, columns in (
        ('receipts', 'status'),  # PostgreSQL FOR UPDATE privilege for review/readiness locking
        ('work_items', 'active'), ('connections', 'active'),
        ('discovery_checkpoints', 'version,cycle,cursor,updated_at'),
        ('discovery_jobs', 'state,page_id,revision,claims,steps,failures,code,lease_token,lease_until,next_attempt_at,updated_at'),
    ):
        _execute(bind, f'GRANT UPDATE ({columns}) ON fc_inbox.{table} TO {app}')
    _execute(bind, f'GRANT EXECUTE ON FUNCTION fc_inbox.guard_receipt_review() TO {app}')
    raw = 'fc_inbox.publications,fc_inbox.publication_artifacts,fc_inbox.receipts,fc_inbox.observations,fc_inbox.media'
    _execute(bind, f'GRANT SELECT,INSERT ON {raw} TO {inbox}')
    _execute(bind, f'GRANT UPDATE (status,issues,updated_at) ON fc_inbox.receipts TO {inbox}')


def upgrade_schema(bind, roles=None):
    statements, tables = load_bundle()  # verify every asset before any DDL
    _maintenance(bind)
    if _execute(bind, "SELECT to_regnamespace('fc_inbox') IS NOT NULL").scalar_one():
        raise RuntimeError('Existing fc_inbox schema requires explicit reconciliation; refusing automatic adoption.')
    if _execute(bind, "SELECT EXISTS(SELECT 1 FROM public.field_submissions WHERE client_op_id LIKE 'if:%')").scalar_one():
        raise RuntimeError('Legacy if: submission markers require reconciliation before installation.')
    for statement in statements:
        _execute(bind, statement)
    _execute(bind, 'ALTER TABLE public.users ADD CONSTRAINT if_users_tenant_id UNIQUE (tenant_id,id)')
    _execute(bind, '''ALTER TABLE fc_inbox.publications ADD CONSTRAINT if_fc_publication_version
        FOREIGN KEY (tenant_id,schema_version_id) REFERENCES public.form_schema_versions (tenant_id,id)''')
    _execute(bind, 'CREATE INDEX if_fc_publication_form_version ON fc_inbox.publications (tenant_id,schema_version_id)')
    for table, columns in ACTORS.items():
        for column in columns:
            name = f'if_fc_{table}_{column}_tenant'
            _execute(bind, f'''ALTER TABLE fc_inbox.{table} ADD CONSTRAINT {name}
                FOREIGN KEY (tenant_id,{column}) REFERENCES public.users (tenant_id,id)''')
    _grant_roles(bind, roles, tables)


def downgrade_schema(bind):
    _, tables = load_bundle()
    _maintenance(bind)
    for table in tables:
        if _execute(bind, f'SELECT EXISTS(SELECT 1 FROM fc_inbox.{table} LIMIT 1)').scalar_one():
            raise RuntimeError('Field-collection evidence remains; archive/reconcile before a separately authorized downgrade.')
    _execute(bind, 'DROP TRIGGER if_receipt_review_guard ON public.field_submissions')
    _execute(bind, 'DROP FUNCTION fc_inbox.guard_receipt_review()')
    for table in reversed(tables):
        if table != 'connections':  # retrofitted publication/work FKs point here
            _execute(bind, f'DROP TABLE fc_inbox.{table}')
    _execute(bind, 'DROP TABLE fc_inbox.connections')
    # RESTRICT preserves any unknown dependent object by rolling back the whole
    # operation. No CASCADE and no evidence deletion/automatic archival.
    _execute(bind, 'DROP SCHEMA fc_inbox RESTRICT')
    _execute(bind, 'ALTER TABLE public.users DROP CONSTRAINT if_users_tenant_id')
    _execute(bind, 'ALTER TABLE public.form_schema_versions DROP CONSTRAINT if_form_versions_tenant_id')
    _execute(bind, 'ALTER TABLE public.field_submissions DROP CONSTRAINT if_field_submissions_tenant_id')
