"""Record guided connection confirmations and optional port termination positions."""

from alembic import op

revision = "0139"
down_revision = "0138"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE net_cables ADD COLUMN endpoint_link_type varchar(16)
        CHECK (endpoint_link_type IN ('FEED', 'SPLIT', 'SPLICE', 'PATCH', 'DROP', 'UPLINK'))
    """)
    op.execute("ALTER TABLE net_splice_trays ADD CONSTRAINT uq_net_splice_trays_tenant_id UNIQUE (tenant_id, id)")
    op.execute("""
        ALTER TABLE net_fiber_ends
            ADD COLUMN termination_tray_id uuid,
            ADD COLUMN termination_position integer,
            ADD CONSTRAINT fk_net_fiber_ends_termination_tray FOREIGN KEY (tenant_id, termination_tray_id)
                REFERENCES net_splice_trays (tenant_id, id),
            ADD CONSTRAINT ck_net_fiber_ends_termination_position CHECK (
                (termination_tray_id IS NULL AND termination_position IS NULL)
                OR (termination_tray_id IS NOT NULL AND termination_position IS NOT NULL
                    AND termination_position > 0 AND port_id IS NOT NULL))
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_net_fiber_ends_termination_position
        ON net_fiber_ends (termination_tray_id, termination_position)
        WHERE termination_tray_id IS NOT NULL
    """)
    op.execute("""
        CREATE TABLE net_connection_operations (
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            operation_id uuid NOT NULL,
            actor_id uuid REFERENCES users(id) ON DELETE SET NULL,
            request_hash text NOT NULL,
            result jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id, operation_id)
        )
    """)
    op.execute("ALTER TABLE net_connection_operations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE net_connection_operations FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON net_connection_operations
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    """)


def downgrade():
    op.execute("SET LOCAL row_security = off")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM net_connection_operations) THEN
                RAISE EXCEPTION 'Guided connection confirmations would be lost';
            END IF;
        END $$
    """)
    op.execute("DROP TABLE net_connection_operations")
    op.execute("ALTER TABLE net_fiber_ends DROP COLUMN termination_tray_id, DROP COLUMN termination_position")
    op.execute("ALTER TABLE net_splice_trays DROP CONSTRAINT uq_net_splice_trays_tenant_id")
    op.execute("ALTER TABLE net_cables DROP COLUMN endpoint_link_type")
