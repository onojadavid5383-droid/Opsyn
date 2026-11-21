"""Durable handover batches and post-commit notification outbox (chunk 3.6).

Legacy PROMOTED packages are left intact; no historical mappings are invented.
Revision ID: 0126; Revises: 0125.
"""
from alembic import op

revision = "0126"
down_revision = "0125"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE handover_batches (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(id),
            deployment_id uuid NOT NULL UNIQUE,
            design_id uuid NOT NULL,
            asbuilt_version_id uuid NOT NULL,
            published_by uuid REFERENCES users(id) ON DELETE SET NULL,
            published_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            result jsonb NOT NULL,
            CONSTRAINT uq_handover_batch_tenant UNIQUE (tenant_id, id),
            CONSTRAINT handover_package_fkey FOREIGN KEY (tenant_id, deployment_id) REFERENCES deployments(tenant_id,id) ON DELETE RESTRICT,
            CONSTRAINT handover_design_fkey FOREIGN KEY (tenant_id, design_id) REFERENCES designs(tenant_id,id) ON DELETE RESTRICT,
            CONSTRAINT handover_version_fkey FOREIGN KEY (tenant_id, asbuilt_version_id) REFERENCES design_versions(tenant_id,id) ON DELETE RESTRICT
        )
    """)
    op.execute("CREATE INDEX ix_handover_design ON handover_batches(tenant_id, design_id)")
    op.execute("""
        CREATE TABLE handover_outbox (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(id),
            batch_id uuid NOT NULL UNIQUE,
            event_type varchar(80) NOT NULL DEFAULT 'network.handover.completed',
            payload jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            delivered_at timestamptz,
            attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
            next_attempt_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            last_error varchar(100),
            CONSTRAINT handover_event_batch_fkey FOREIGN KEY (tenant_id, batch_id) REFERENCES handover_batches(tenant_id,id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_handover_outbox_pending ON handover_outbox(created_at, id) WHERE delivered_at IS NULL")
    for table in ("handover_batches", "handover_outbox"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""CREATE POLICY tenant_isolation ON {table}
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)""")


def downgrade() -> None:
    op.execute("DROP TABLE handover_outbox")
    op.execute("DROP TABLE handover_batches")
