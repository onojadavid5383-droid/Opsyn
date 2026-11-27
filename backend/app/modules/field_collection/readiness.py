"""Strict v0001 startup preflight using actual database identities/privileges.

No DDL, migrations, broad grants or provider I/O. Future schema versions require
an explicit reviewed compatibility update, not a lexical revision comparison.
"""
import re
import secrets

from sqlalchemy import text

from .migration_support import ACTORS, load_bundle

REVISION = 'if_collection_0001'
# '0130' (GIS lifecycle chunk 4.4: several packages per design) follows if_collection_0002 in the one migration line.
# Reviewed for compatibility on 2026-11-13: it adds deployment_id to net_assets / net_cables / design_asset_refs, a
# label on deployments, deployment_dependencies and approval-request indexes; it touches nothing in fc_inbox and no
# object this module's grants or policies cover. Each later revision needs the same explicit review.
SUPPORTED_REVISIONS = frozenset((REVISION, 'if_collection_0002', '0130', '0131', '0132', '0133', '0134', 'if_collection_0003', '0135', '0136', '0137', '0138', '0139', 'if_collection_0004', '0140', '0141', '0142', '0143', '0144'))
# if_collection_0003 (IF-4B.26) adds fc_inbox.collector_grants. It is verified whenever present and required at every
# supported revision except those below, which precede it. Later revisions in the one line keep it, so a new entry
# above requires the table by default; never add a revision here.
PRE_GRANTS_REVISIONS = frozenset((REVISION, 'if_collection_0002', '0130', '0131', '0132', '0133', '0134'))
# 0136 (virtual cabinet), 0137 (splice trays) and 0138 (legacy infrastructure retirement) were reviewed on 2026-11-19:
# they change net_assets/net_ports/net_cables/net_splices and the legacy infrastructure_* tables, add tenant-RLS public
# tables granted only to the app role, and touch nothing in fc_inbox, the review guard or this module's grants;
# field collection reads only named net_assets columns. 0139 (connection allocation, reviewed 2026-11-20) adds columns to
# net_cables/net_fiber_ends, a splice-tray key and the tenant-RLS net_connection_operations table: same conclusion.
# 0140 (designs.selected_method), 0141 (project abbreviation, net_assets.proposed_code, DEVICE_ID submission kind;
# ASSET_POSITION kept) and 0142 (PostGIS geometry_overlaps LEAKPROOF) were reviewed 2026-11-23: same conclusion.
# 0143 extends the allowed port types on net_ports without changing the collection schema.
# 0144 (as-built capture, reviewed 2026-11-25; written as 0143 and re-chained after the FDT-ports 0143) adds net_assets
# capture_status/street/source_street, the ASBUILT_CAPTURE kind, SUPERSEDED status and columns on field_submissions, and
# the tenant-RLS public tables asbuilt_point_adjustments and package_assignments; it touches nothing in fc_inbox, the
# review guard or this module's grants: same conclusion.
# if_collection_0004 (IF-4B.26C) adds fc_inbox.collector_identities and collector_credential_events, under the same
# rule: verified whenever present, required at every supported revision except these, which precede it (closed;
# revisions after if_collection_0004 never go here).
PRE_IDENTITY_REVISIONS = PRE_GRANTS_REVISIONS | {'if_collection_0003', '0135', '0136', '0137', '0138', '0139'}
GRANTS_TABLE = 'collector_grants'
GRANTS_UPDATES = {'outcome', 'resolved_at'}
# Tables added after the v0001 bundle: name -> (revisions before it, app UPDATE columns, tenant-scoped user FKs).
LATER_TABLES = {
    GRANTS_TABLE: (PRE_GRANTS_REVISIONS, GRANTS_UPDATES, ('requested_by',)),
    'collector_identities': (PRE_IDENTITY_REVISIONS, {'state', 'central_actor_id', 'revoked_by', 'revoked_at', 'updated_at'},
                             ('user_id', 'created_by', 'revoked_by')),
    'collector_credential_events': (PRE_IDENTITY_REVISIONS, set(), ('actor_user_id',)),
}
POLICY = "(tenant_id = (NULLIF(current_setting('app.tenant_id'::text, true), ''::text))::uuid)"
RAW_TABLES = frozenset({'publications', 'publication_artifacts', 'receipts', 'observations', 'media'})
APP_UPDATES = {
    'receipts': {'status'}, 'work_items': {'active'}, 'connections': {'active'},
    'discovery_checkpoints': {'version', 'cycle', 'cursor', 'updated_at'},
    'discovery_jobs': {'state', 'page_id', 'revision', 'claims', 'steps', 'failures', 'code',
                       'lease_token', 'lease_until', 'next_attempt_at', 'updated_at'},
}
ROLE_SQL = """SELECT current_user AS username,session_user AS login,
    current_database() AS database_name,r.oid AS role_oid,r.rolsuper,r.rolbypassrls,
    r.rolcreaterole,r.rolcreatedb,r.rolreplication,r.rolcanlogin,
    EXISTS(SELECT 1 FROM pg_auth_members m WHERE m.member=r.oid) AS memberships
    FROM pg_roles r WHERE r.rolname=current_user"""
PRIVILEGES_SQL = """SELECT c.relname AS name,
    has_table_privilege(c.oid,'SELECT') AS sel,has_table_privilege(c.oid,'INSERT') AS ins,
    has_table_privilege(c.oid,'UPDATE') AS upd,has_table_privilege(c.oid,'DELETE') AS del,
    has_table_privilege(c.oid,'TRUNCATE') AS trunc,has_table_privilege(c.oid,'TRIGGER') AS trig,
    has_any_column_privilege(c.oid,'SELECT') AS col_sel,
    has_any_column_privilege(c.oid,'INSERT') AS col_ins,
    has_any_column_privilege(c.oid,'REFERENCES') AS refs
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='fc_inbox' AND c.relkind='r'"""
UPDATES_SQL = """SELECT c.relname AS name,a.attname AS column_name
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
    WHERE n.nspname='fc_inbox' AND c.relkind='r' AND has_column_privilege(c.oid,a.attnum,'UPDATE')"""


class ReadinessError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__('Collection readiness refused (' + code + ').')


def _verify_role(role):
    if (role['username'] != role['login'] or not role['rolcanlogin'] or role['memberships']
            or any(role[key] for key in ('rolsuper', 'rolbypassrls', 'rolcreaterole', 'rolcreatedb', 'rolreplication'))):
        raise ReadinessError('runtime_role')


def _verify_policies(rows, tables):
    if len(rows) != len(tables) or {row['name'] for row in rows} != set(tables):
        raise ReadinessError('tenant_policy')
    for row in rows:
        if (row['policy_name'] != 'tenant_isolation' or row['command'] != '*'
                or not row['permissive'] or list(row['roles']) != [0]
                or row['qual'] != POLICY or row['check_expr'] != POLICY):
            raise ReadinessError('tenant_policy')


def _verify_privileges(rows, updates, tables, *, raw):
    app_updates = {**APP_UPDATES, **{name: spec[1] for name, spec in LATER_TABLES.items() if name in tables and spec[1]}}
    if {row['name'] for row in rows} != set(tables):
        raise ReadinessError('runtime_grants')
    for row in rows:
        select = row['name'] in RAW_TABLES if raw else True
        insert = row['name'] in RAW_TABLES if raw else row['name'] not in ('receipts', 'observations', 'media')
        if (row['sel'] != select or row['col_sel'] != select or row['ins'] != insert
                or row['col_ins'] != insert or any(row[key] for key in ('upd', 'del', 'trunc', 'trig', 'refs'))):
            raise ReadinessError('runtime_grants')
    expected = ({('receipts', name) for name in ('status', 'issues', 'updated_at')} if raw else
                {(table, name) for table, columns in app_updates.items() for name in columns})
    if {(row['name'], row['column_name']) for row in updates} != expected:
        raise ReadinessError('runtime_grants')


async def verify_installation(db, raw):
    statements, tables = load_bundle()
    if not await db.scalar(text("""SELECT to_regnamespace('fc_inbox') IS NOT NULL
        AND to_regclass('public.alembic_version') IS NOT NULL""")):
        raise ReadinessError('schema_version')
    versions = (await db.execute(text('SELECT version_num FROM public.alembic_version'))).scalars().all()
    if len(versions) != 1 or versions[0] not in SUPPORTED_REVISIONS:
        raise ReadinessError('schema_version')
    tables = list(tables)
    for name, (before, _, _) in LATER_TABLES.items():
        if await db.scalar(text(f"SELECT to_regclass('fc_inbox.{name}') IS NOT NULL")):
            tables.append(name)
        elif versions[0] not in before:
            raise ReadinessError('schema_shape')
    await db.execute(text("SELECT set_config('app.tenant_id','',true)"))
    await raw.execute("SELECT set_config('app.tenant_id','',true)")
    application = (await db.execute(text(ROLE_SQL))).mappings().one()
    inbox = await raw.fetchrow(ROLE_SQL)
    _verify_role(application)
    _verify_role(inbox)
    if application['username'] == inbox['username']:
        raise ReadinessError('runtime_role')
    if application['database_name'] != inbox['database_name']:
        raise ReadinessError('database_identity')
    # Database names/server metadata alone cannot establish a common database.
    # A random transaction advisory lock proves both live sessions share it.
    challenge = secrets.randbits(63)
    await db.execute(text('SELECT pg_advisory_xact_lock(:key)'), {'key': challenge})
    if await raw.fetchval('SELECT pg_try_advisory_xact_lock($1)', challenge):
        raise ReadinessError('database_identity')
    unexpected = await db.scalar(text("""SELECT
        EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='fc_inbox' AND c.relkind NOT IN ('r','i'))
        OR (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
            WHERE n.nspname='fc_inbox')<>1"""))
    if unexpected:
        raise ReadinessError('schema_shape')
    catalog = (await db.execute(text("""SELECT c.relname AS name,c.relrowsecurity,c.relforcerowsecurity,
        c.relowner,n.nspowner FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='fc_inbox' AND c.relkind='r'"""))).mappings().all()
    if len(catalog) != len(tables) or {row['name'] for row in catalog} != set(tables):
        raise ReadinessError('schema_shape')
    for row in catalog:
        if (not row['relrowsecurity'] or not row['relforcerowsecurity']
                or row['relowner'] in (application['role_oid'], inbox['role_oid'])
                or row['nspowner'] in (application['role_oid'], inbox['role_oid'])):
            raise ReadinessError('tenant_isolation')
    policies = (await db.execute(text("""SELECT c.relname AS name,p.polname AS policy_name,
        p.polcmd::text AS command,p.polpermissive AS permissive,p.polroles AS roles,
        pg_get_expr(p.polqual,p.polrelid) AS qual,pg_get_expr(p.polwithcheck,p.polrelid) AS check_expr
        FROM pg_policy p JOIN pg_class c ON c.oid=p.polrelid JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='fc_inbox' AND c.relkind='r'"""))).mappings().all()
    _verify_policies(policies, tables)
    keys = (await db.execute(text("""SELECT c.conname,c.convalidated,c.condeferrable,
        c.confupdtype::text AS on_update,c.confdeltype::text AS on_delete,child.relname AS child,
        parent.relname AS parent,np.nspname AS parent_schema,
        ARRAY(SELECT a.attname::text FROM unnest(c.conkey) WITH ORDINALITY k(num,pos)
            JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=k.num ORDER BY k.pos) AS child_keys,
        ARRAY(SELECT a.attname::text FROM unnest(c.confkey) WITH ORDINALITY k(num,pos)
            JOIN pg_attribute a ON a.attrelid=c.confrelid AND a.attnum=k.num ORDER BY k.pos) AS parent_keys
        FROM pg_constraint c JOIN pg_class child ON child.oid=c.conrelid
        JOIN pg_namespace nc ON nc.oid=child.relnamespace JOIN pg_class parent ON parent.oid=c.confrelid
        JOIN pg_namespace np ON np.oid=parent.relnamespace
        WHERE nc.nspname='fc_inbox' AND c.contype='f' AND c.conname LIKE 'if_fc_%'"""))).mappings().all()
    expected_keys = {f'if_fc_{table}_{column}_tenant': (table, ['tenant_id', column], 'users')
                     for table, columns in ACTORS.items() for column in columns}
    expected_keys['if_fc_publication_version'] = ('publications', ['tenant_id', 'schema_version_id'], 'form_schema_versions')
    for name, (_, _, actors) in LATER_TABLES.items():
        if name in tables:
            for column in actors:
                expected_keys[f'if_fc_{name}_{column}_tenant'] = (name, ['tenant_id', column], 'users')
    if len(keys) != len(expected_keys) or {key['conname'] for key in keys} != set(expected_keys):
        raise ReadinessError('tenant_references')
    for key in keys:
        child, columns, parent = expected_keys[key['conname']]
        if (key['child'] != child or list(key['child_keys']) != columns or key['parent'] != parent
                or key['parent_schema'] != 'public' or list(key['parent_keys']) != ['tenant_id', 'id']
                or not key['convalidated'] or key['condeferrable']
                or key['on_update'] != 'a' or key['on_delete'] != 'a'):
            raise ReadinessError('tenant_references')
    guard = (await db.execute(text("""SELECT p.oid AS function_oid,p.prosrc,p.prosecdef,p.proconfig,
        has_function_privilege(p.oid,'EXECUTE') AS application_execute,t.tgtype,t.tgnargs,
        t.tgenabled::text AS enabled,t.tgqual IS NULL AS no_filter,t.tgconstraint=0 AS ordinary
        FROM pg_trigger t JOIN pg_proc p ON p.oid=t.tgfoid JOIN pg_namespace n ON n.oid=p.pronamespace
        WHERE t.tgrelid=to_regclass('public.field_submissions') AND t.tgname='if_receipt_review_guard'
          AND NOT t.tgisinternal AND n.nspname='fc_inbox' AND p.proname='guard_receipt_review' AND p.pronargs=0"""))).mappings().all()
    function = next(s for s in statements if 'CREATE FUNCTION fc_inbox.guard_receipt_review()' in s)
    expected_body = re.search(r'AS \$\$(.*?)\$\$', function, re.S).group(1).replace('\r\n', '\n')
    if (len(guard) != 1 or guard[0]['prosrc'].replace('\r\n', '\n') != expected_body
            or guard[0]['prosecdef'] or list(guard[0]['proconfig'] or []) != ['search_path=pg_catalog, public, fc_inbox']
            or not guard[0]['application_execute']
            or guard[0]['tgtype'] != 23 or guard[0]['tgnargs'] != 0 or guard[0]['enabled'] not in ('O', 'A')
            or not guard[0]['no_filter'] or not guard[0]['ordinary']):
        raise ReadinessError('review_guard')
    if await raw.fetchval("SELECT has_function_privilege($1::oid,'EXECUTE')", guard[0]['function_oid']):
        raise ReadinessError('runtime_grants')
    app_grants = (await db.execute(text(PRIVILEGES_SQL))).mappings().all()
    app_updates = (await db.execute(text(UPDATES_SQL))).mappings().all()
    _verify_privileges(app_grants, app_updates, tables, raw=False)
    _verify_privileges(await raw.fetch(PRIVILEGES_SQL), await raw.fetch(UPDATES_SQL), tables, raw=True)
    # The existing form builder uses the application's public CREATE grant
    # (0108). Retain it; collection objects must remain migration-owned, and
    # the raw inbox role may create objects in neither schema.
    if await db.scalar(text("SELECT has_schema_privilege('fc_inbox','CREATE')")):
        raise ReadinessError('runtime_grants')
    if await raw.fetchval("SELECT has_schema_privilege('fc_inbox','CREATE') OR has_schema_privilege('public','CREATE')"):
        raise ReadinessError('runtime_grants')
    public_access = await raw.fetchval("""SELECT EXISTS(
        SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')
          AND NOT EXISTS(SELECT 1 FROM pg_depend d WHERE d.classid='pg_class'::regclass
              AND d.objid=c.oid AND d.deptype='e' AND d.refclassid='pg_extension'::regclass)
          AND (has_any_column_privilege(c.oid,'SELECT') OR has_any_column_privilege(c.oid,'INSERT')
               OR has_any_column_privilege(c.oid,'UPDATE') OR has_any_column_privilege(c.oid,'REFERENCES')
               OR has_table_privilege(c.oid,'DELETE') OR has_table_privilege(c.oid,'TRUNCATE')
               OR has_table_privilege(c.oid,'TRIGGER')))""")
    if public_access:
        raise ReadinessError('runtime_grants')
    # Supplement structural checks: absent tenant context must reveal no rows.
    for table in tables:
        if await db.scalar(text(f'SELECT EXISTS(SELECT 1 FROM fc_inbox.{table} LIMIT 1)')):
            raise ReadinessError('tenant_isolation')
    return {'revision': versions[0], 'tables_verified': len(tables), 'separate_roles': True}
