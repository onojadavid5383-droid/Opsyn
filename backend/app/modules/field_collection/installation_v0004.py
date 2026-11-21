"""IF-4B.26C v0004: collector identities (Opsyn user -> Central App User) and their credential audit.

No table holds an App User token: Central returns it on demand and Opsyn never stores it.
- collector_identities: one row per provisioned App User; at most one PROVISIONING/ACTIVE row per
  (tenant, connection, user) and one row per Central actor. App role: SELECT, INSERT and
  UPDATE(state, central_actor_id, revoked_by, revoked_at, updated_at); no DELETE.
- collector_credential_events: append-only audit (SELECT, INSERT only).
Both are tenant-isolated with forced RLS and the module's tenant policy; the raw inbox role has no access.
Removal is refused while any row exists.
"""
from sqlalchemy import text

from .installation_v0002 import validate_role
from .migration_support import _maintenance

IDENTITIES = 'collector_identities'
EVENTS = 'collector_credential_events'
IDENTITY_UPDATE_COLUMNS = ('state', 'central_actor_id', 'revoked_by', 'revoked_at', 'updated_at')
STATES = ('PROVISIONING', 'ACTIVE', 'REVOKING', 'REVOKED', 'FAILED')
ACTIONS = ('PROVISION_REQUESTED', 'PROVISION', 'SHOW_QR', 'SELF_SHOW_QR', 'SELF_SAVE_QR',
           'REVOKE_REQUESTED', 'REVOKE', 'REPLACE_REQUESTED')
OUTCOMES = ('RECORDED', 'CONFIRMED', 'ALREADY', 'UNCERTAIN', 'REFUSED')
TENANT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
ACTOR = 'BETWEEN 1 AND 9007199254740991'


def _in(values):
    return '(' + ','.join(f"'{value}'" for value in values) + ')'


def _policy(table):
    return (f'ALTER TABLE fc_inbox.{table} ENABLE ROW LEVEL SECURITY',
            f'ALTER TABLE fc_inbox.{table} FORCE ROW LEVEL SECURITY',
            f'CREATE POLICY tenant_isolation ON fc_inbox.{table} USING (tenant_id = {TENANT}) '
            f'WITH CHECK (tenant_id = {TENANT})')


DDL = (
    f'''CREATE TABLE fc_inbox.{IDENTITIES} (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES public.tenants(id),
    connection_id uuid NOT NULL,
    project_id bigint NOT NULL CHECK (project_id > 0),
    user_id uuid NOT NULL,
    design_id uuid NOT NULL,
    display_tag text NOT NULL CHECK (display_tag ~ '^opsyn-[0-9a-f]{{32}}$'),
    central_actor_id bigint CHECK (central_actor_id {ACTOR}),
    state text NOT NULL DEFAULT 'PROVISIONING' CHECK (state IN {_in(STATES)}),
    replaces uuid,
    idempotency_key uuid NOT NULL,
    request_sha256 text NOT NULL CHECK (request_sha256 ~ '^[0-9a-f]{{64}}$'),
    created_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    revoked_by uuid,
    revoked_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (state IN ('PROVISIONING','FAILED') OR central_actor_id IS NOT NULL),
    CHECK ((state IN ('REVOKING','REVOKED')) = (revoked_by IS NOT NULL)),
    CHECK ((state = 'REVOKED') = (revoked_at IS NOT NULL)),
    CHECK (replaces IS NULL OR replaces <> id),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, idempotency_key),
    UNIQUE (tenant_id, display_tag),
    FOREIGN KEY (tenant_id, connection_id, project_id) REFERENCES fc_inbox.connections (tenant_id, id, project_id),
    FOREIGN KEY (tenant_id, design_id) REFERENCES public.designs (tenant_id, id),
    FOREIGN KEY (tenant_id, replaces) REFERENCES fc_inbox.{IDENTITIES} (tenant_id, id),
    CONSTRAINT if_fc_{IDENTITIES}_user_id_tenant FOREIGN KEY (tenant_id, user_id) REFERENCES public.users (tenant_id, id),
    CONSTRAINT if_fc_{IDENTITIES}_created_by_tenant
        FOREIGN KEY (tenant_id, created_by) REFERENCES public.users (tenant_id, id),
    CONSTRAINT if_fc_{IDENTITIES}_revoked_by_tenant
        FOREIGN KEY (tenant_id, revoked_by) REFERENCES public.users (tenant_id, id)
)''',
    # No duplicate App Users: one current identity per collector and connection, one identity per actor.
    f'''CREATE UNIQUE INDEX if_{IDENTITIES}_current ON fc_inbox.{IDENTITIES} (tenant_id, connection_id, user_id)
        WHERE state IN ('PROVISIONING','ACTIVE')''',
    f'''CREATE UNIQUE INDEX if_{IDENTITIES}_actor ON fc_inbox.{IDENTITIES} (tenant_id, connection_id, central_actor_id)
        WHERE central_actor_id IS NOT NULL''',
    f'CREATE INDEX if_{IDENTITIES}_user ON fc_inbox.{IDENTITIES} (tenant_id, user_id, created_at)',
    f'CREATE INDEX if_{IDENTITIES}_design ON fc_inbox.{IDENTITIES} (tenant_id, design_id)',
    f'CREATE INDEX if_{IDENTITIES}_replaces ON fc_inbox.{IDENTITIES} (tenant_id, replaces)',
    f'CREATE INDEX if_{IDENTITIES}_created_by ON fc_inbox.{IDENTITIES} (created_by)',
    f'CREATE INDEX if_{IDENTITIES}_revoked_by ON fc_inbox.{IDENTITIES} (revoked_by)',
    *_policy(IDENTITIES),
    f'''CREATE TABLE fc_inbox.{EVENTS} (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES public.tenants(id),
    identity_id uuid NOT NULL,
    actor_user_id uuid NOT NULL,
    action text NOT NULL CHECK (action IN {_in(ACTIONS)}),
    outcome text NOT NULL CHECK (outcome IN {_in(OUTCOMES)}),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, identity_id) REFERENCES fc_inbox.{IDENTITIES} (tenant_id, id),
    CONSTRAINT if_fc_{EVENTS}_actor_user_id_tenant
        FOREIGN KEY (tenant_id, actor_user_id) REFERENCES public.users (tenant_id, id)
)''',
    f'CREATE INDEX if_{EVENTS}_identity ON fc_inbox.{EVENTS} (tenant_id, identity_id, created_at)',
    f'CREATE INDEX if_{EVENTS}_actor ON fc_inbox.{EVENTS} (actor_user_id)',
    *_policy(EVENTS),
)


def install_identity_tables(bind, application_role):
    quoted = validate_role(bind, application_role)
    _maintenance(bind)
    for table in (IDENTITIES, EVENTS):
        if bind.execute(text(f"SELECT to_regclass('fc_inbox.{table}') IS NOT NULL")).scalar_one():
            raise RuntimeError(f'An existing {table} table requires explicit reconciliation.')
    for statement in DDL:
        bind.exec_driver_sql(statement)
    bind.exec_driver_sql(f'GRANT SELECT, INSERT ON fc_inbox.{IDENTITIES}, fc_inbox.{EVENTS} TO {quoted}')
    bind.exec_driver_sql(f'GRANT UPDATE ({",".join(IDENTITY_UPDATE_COLUMNS)}) ON fc_inbox.{IDENTITIES} TO {quoted}')


def remove_identity_tables(bind):
    _maintenance(bind)
    for table in (EVENTS, IDENTITIES):
        if bind.execute(text(f'SELECT EXISTS(SELECT 1 FROM fc_inbox.{table} LIMIT 1)')).scalar_one():
            raise RuntimeError('Collector identity history remains; archive/reconcile before a separately authorized '
                               'downgrade (revoke App Users on Central first).')
    bind.exec_driver_sql(f'DROP TABLE fc_inbox.{EVENTS}')
    bind.exec_driver_sql(f'DROP TABLE fc_inbox.{IDENTITIES}')
