"""Field submissions (chunk 3.2): what the field captures is reviewed before it changes the working rows.

Until now as-built capture wrote straight into net_assets / net_cables. A submission records what the field reports
against a released construction package (0121) and changes nothing until a reviewer accepts it:

  kind              ASSET_POSITION   a device's as-built point
                    CABLE_ROUTE      a cable's as-built line
                    SUBSTITUTION     a device installed with other attributes (model, capacity, ...)
                    CONNECTION       a connection added or removed between two of the package's devices
  target_kind/id    the asset or cable it is about (NULL for a new connection; its ends are in the payload)
  payload           the captured geometry / attributes / {change, source_id, dest_id}
  base_updated_at   the target row's updated_at when captured: a review against a row changed since is stale (409)
  client_op_id      the field device's operation id: a retried upload returns the first submission (unique per tenant)
  status            SUBMITTED -> ACCEPTED | REJECTED (a rejection needs a reason)

Tenant isolation: tenant_id + the 0107-shape FORCEd policy; tenant-safe FKs to the package and the design.

Revision ID: 0122
Revises: 0121
"""
from __future__ import annotations

from alembic import op

revision = "0122"
down_revision = "0121"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE deployments ADD CONSTRAINT uq_deployments_tenant_id UNIQUE (tenant_id, id)")
    op.execute("""
        CREATE TABLE field_submissions (
            id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id        uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            deployment_id    uuid NOT NULL,
            design_id        uuid NOT NULL,
            kind             varchar(20) NOT NULL
                             CHECK (kind IN ('ASSET_POSITION', 'CABLE_ROUTE', 'SUBSTITUTION', 'CONNECTION')),
            target_kind      varchar(10) CHECK (target_kind IN ('asset', 'cable')),
            target_id        uuid,
            payload          jsonb NOT NULL,
            base_updated_at  timestamptz,
            client_op_id     varchar(100),
            status           varchar(10) NOT NULL DEFAULT 'SUBMITTED' CHECK (status IN ('SUBMITTED', 'ACCEPTED', 'REJECTED')),
            note             text,
            submitted_by     uuid REFERENCES users(id) ON DELETE SET NULL,
            submitted_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
            reviewed_by      uuid REFERENCES users(id) ON DELETE SET NULL,
            reviewed_at      timestamptz,
            review_note      text,
            CONSTRAINT field_submissions_deployment_fkey FOREIGN KEY (tenant_id, deployment_id)
                REFERENCES deployments (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT field_submissions_design_fkey FOREIGN KEY (tenant_id, design_id)
                REFERENCES designs (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT field_submissions_target_check CHECK ((kind = 'CONNECTION') = (target_kind IS NULL)
                                                             AND (target_kind IS NULL) = (target_id IS NULL)),
            CONSTRAINT field_submissions_review_check CHECK ((status = 'SUBMITTED') = (reviewed_at IS NULL)),
            CONSTRAINT field_submissions_reject_reason CHECK (status <> 'REJECTED' OR length(trim(coalesce(review_note, ''))) > 0)
        )
    """)
    op.execute("CREATE UNIQUE INDEX uq_field_submissions_op ON field_submissions (tenant_id, client_op_id) WHERE client_op_id IS NOT NULL")
    op.execute("CREATE INDEX ix_field_submissions_deployment ON field_submissions (deployment_id, status)")
    op.execute("CREATE INDEX ix_field_submissions_target ON field_submissions (target_id) WHERE target_id IS NOT NULL")
    op.execute("ALTER TABLE field_submissions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE field_submissions FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON field_submissions
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    """)


def downgrade() -> None:
    op.execute("DROP TABLE field_submissions")
    op.execute("ALTER TABLE deployments DROP CONSTRAINT uq_deployments_tenant_id")
