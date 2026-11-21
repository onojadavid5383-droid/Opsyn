"""Add approved virtual cabinet layouts to live network assets."""
from alembic import op

revision = "0136"
down_revision = "0135"
branch_labels = None
depends_on = None

LEGACY_TYPES = "'PON', 'UPLINK', 'SPLITTER_IN', 'SPLITTER_OUT', 'FAT_OUT', 'ODF', 'ETHERNET'"


def upgrade():
    op.execute("""
        ALTER TABLE net_assets ADD COLUMN cabinet_module_size integer,
        ADD CONSTRAINT net_assets_cabinet_layout_check CHECK (
            cabinet_module_size IS NULL OR (
                asset_type = 'CABINET' AND capacity IS NOT NULL AND
                CASE WHEN cabinet_module_size IN (12, 24, 48)
                     THEN capacity BETWEEN cabinet_module_size AND 4096 AND capacity % cabinet_module_size = 0
                     ELSE false END
            )
        )
    """)
    op.execute("ALTER TABLE net_ports DROP CONSTRAINT net_ports_port_type_check")
    op.execute(f"""
        ALTER TABLE net_ports ADD CONSTRAINT net_ports_port_type_check
        CHECK (port_type IN ({LEGACY_TYPES}, 'CABINET'))
    """)
    op.execute("""
        ALTER TABLE net_cables ADD COLUMN fibres_per_tube integer,
        ADD CONSTRAINT net_cables_tube_construction_check CHECK (
            fibres_per_tube IS NULL OR
            CASE WHEN fibres_per_tube BETWEEN 1 AND 48
                 THEN fiber_count IS NOT NULL AND fiber_count > 0 AND fiber_count % fibres_per_tube = 0
                 ELSE false END
        )
    """)
    op.execute("""
        CREATE TABLE net_patch_ends (
            port_id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL,
            patch_id uuid NOT NULL,
            side char(1) NOT NULL CHECK (side IN ('A', 'B')),
            UNIQUE (tenant_id, patch_id, side),
            FOREIGN KEY (tenant_id, port_id) REFERENCES net_ports (tenant_id, id) ON DELETE RESTRICT
        )
    """)
    op.execute("ALTER TABLE net_patch_ends ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE net_patch_ends FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON net_patch_ends
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    """)


def downgrade():
    op.execute("SET LOCAL row_security = off")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM net_assets WHERE cabinet_module_size IS NOT NULL)
               OR EXISTS (SELECT 1 FROM net_cables WHERE fibres_per_tube IS NOT NULL)
               OR EXISTS (SELECT 1 FROM net_ports WHERE port_type = 'CABINET')
               OR EXISTS (SELECT 1 FROM net_patch_ends) THEN
                RAISE EXCEPTION 'Cabinet layouts exist and would be lost';
            END IF;
        END $$;
    """)
    op.execute("DROP TABLE net_patch_ends")
    op.execute("ALTER TABLE net_ports DROP CONSTRAINT net_ports_port_type_check")
    op.execute(f"""
        ALTER TABLE net_ports ADD CONSTRAINT net_ports_port_type_check
        CHECK (port_type IN ({LEGACY_TYPES}))
    """)
    op.execute("ALTER TABLE net_assets DROP COLUMN cabinet_module_size")
    op.execute("ALTER TABLE net_cables DROP COLUMN fibres_per_tube")
