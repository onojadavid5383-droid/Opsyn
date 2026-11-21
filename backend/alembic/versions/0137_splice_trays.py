"""Record physical splice trays and uniquely assign splice positions."""
from alembic import op

revision = "0137"
down_revision = "0136"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE net_splice_trays (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL,
            asset_id uuid NOT NULL,
            tray_no integer NOT NULL CHECK (tray_no > 0),
            capacity integer NOT NULL CHECK (capacity BETWEEN 1 AND 288),
            created_by uuid REFERENCES users(id) ON DELETE SET NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            FOREIGN KEY (tenant_id, asset_id) REFERENCES net_assets (tenant_id, id) ON DELETE CASCADE,
            UNIQUE (tenant_id, asset_id, tray_no),
            UNIQUE (tenant_id, asset_id, id)
        )
    """)
    op.execute("ALTER TABLE net_splice_trays ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE net_splice_trays FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON net_splice_trays
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    """)
    op.execute("""
        ALTER TABLE net_splices ADD COLUMN tray_id uuid, ADD COLUMN position_no integer,
        ADD CONSTRAINT net_splices_tray_fkey FOREIGN KEY (tenant_id, asset_id, tray_id)
            REFERENCES net_splice_trays (tenant_id, asset_id, id),
        ADD CONSTRAINT net_splices_tray_position CHECK (
            (tray_id IS NULL AND position_no IS NULL) OR
            (tray_id IS NOT NULL AND position_no IS NOT NULL AND position_no > 0)
        )
    """)
    op.execute("CREATE UNIQUE INDEX uq_net_splices_tray_position ON net_splices (tray_id, position_no) WHERE tray_id IS NOT NULL")


def downgrade():
    op.execute("SET LOCAL row_security = off")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM net_splice_trays) THEN
                RAISE EXCEPTION 'Recorded splice trays would be lost';
            END IF;
        END $$;
    """)
    op.execute("ALTER TABLE net_splices DROP COLUMN position_no, DROP COLUMN tray_id")
    op.execute("DROP TABLE net_splice_trays")
