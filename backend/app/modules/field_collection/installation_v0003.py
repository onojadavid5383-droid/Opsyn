"""IF-4B.26 v0003: audited collector form-access intents (fc_inbox.collector_grants).

One tenant-isolated table, forced RLS with the module's tenant policy, app role SELECT/INSERT and
UPDATE(outcome,resolved_at) only, no raw-inbox access. Removal is refused while any row exists.
"""
from sqlalchemy import text

from .installation_v0002 import validate_role
from .migration_support import _maintenance

TABLE = 'collector_grants'
APP_UPDATE_COLUMNS = ('outcome', 'resolved_at')
TENANT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
DDL = (
    f'''CREATE TABLE fc_inbox.{TABLE} (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES public.tenants(id),
    work_item_id uuid NOT NULL,
    connection_id uuid NOT NULL,
    project_id bigint NOT NULL CHECK (project_id > 0),
    form_id varchar(64) NOT NULL,
    form_version text NOT NULL,
    central_actor_id bigint NOT NULL CHECK (central_actor_id BETWEEN 1 AND 9007199254740991),
    action text NOT NULL CHECK (action IN ('GRANT','REVOKE')),
    idempotency_key uuid NOT NULL,
    request_sha256 text NOT NULL CHECK (request_sha256 ~ '^[0-9a-f]{{64}}$'),
    requested_by uuid NOT NULL,
    outcome text NOT NULL DEFAULT 'PENDING'
        CHECK (outcome IN ('PENDING','CONFIRMED','ALREADY','UNCERTAIN','REFUSED')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    resolved_at timestamptz,
    CHECK ((outcome = 'PENDING') = (resolved_at IS NULL)),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, idempotency_key),
    FOREIGN KEY (tenant_id, work_item_id) REFERENCES fc_inbox.work_items (tenant_id, id),
    FOREIGN KEY (tenant_id, connection_id, project_id, form_id, form_version)
        REFERENCES fc_inbox.publications (tenant_id, connection_id, project_id, form_id, form_version),
    CONSTRAINT if_fc_{TABLE}_requested_by_tenant
        FOREIGN KEY (tenant_id, requested_by) REFERENCES public.users (tenant_id, id)
)''',
    f'CREATE INDEX if_{TABLE}_work ON fc_inbox.{TABLE} (tenant_id, work_item_id, created_at)',
    f'CREATE INDEX if_{TABLE}_pair ON fc_inbox.{TABLE} (tenant_id, connection_id, form_id, central_actor_id)',
    f'CREATE INDEX if_{TABLE}_publication ON fc_inbox.{TABLE} (tenant_id, connection_id, project_id, form_id, form_version)',
    f'CREATE INDEX if_{TABLE}_actor ON fc_inbox.{TABLE} (requested_by)',
    f'ALTER TABLE fc_inbox.{TABLE} ENABLE ROW LEVEL SECURITY',
    f'ALTER TABLE fc_inbox.{TABLE} FORCE ROW LEVEL SECURITY',
    f'CREATE POLICY tenant_isolation ON fc_inbox.{TABLE} USING (tenant_id = {TENANT}) WITH CHECK (tenant_id = {TENANT})',
)


def install_grants_table(bind, application_role):
    quoted = validate_role(bind, application_role)
    _maintenance(bind)
    if bind.execute(text(f"SELECT to_regclass('fc_inbox.{TABLE}') IS NOT NULL")).scalar_one():
        raise RuntimeError('An existing collector_grants table requires explicit reconciliation.')
    for statement in DDL:
        bind.exec_driver_sql(statement)
    bind.exec_driver_sql(f'GRANT SELECT, INSERT ON fc_inbox.{TABLE} TO {quoted}')
    bind.exec_driver_sql(f'GRANT UPDATE ({",".join(APP_UPDATE_COLUMNS)}) ON fc_inbox.{TABLE} TO {quoted}')


def remove_grants_table(bind):
    _maintenance(bind)
    if bind.execute(text(f'SELECT EXISTS(SELECT 1 FROM fc_inbox.{TABLE} LIMIT 1)')).scalar_one():
        raise RuntimeError('Collector access history remains; archive/reconcile before a separately authorized downgrade.')
    bind.exec_driver_sql(f'DROP TABLE fc_inbox.{TABLE}')
