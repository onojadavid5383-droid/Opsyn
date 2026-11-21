"""Material issue and return records per construction package line (chunk 4.2, DC-36).

Stores issue material against a line of the package's released BOQ baseline and take back what wasn't installed.
Each movement is a record, never edited: a correction is a new movement. `client_op_id` makes a retried submission
return the first record instead of a second one. Quantities are exact decimals, always positive; the kind gives the
direction. Tenant-safe composite foreign keys to the package and the baseline line; forced RLS (0107 shape).
New table only: no backfill (there is no earlier record of issues and returns to carry over).
"""
from alembic import op

revision = "0128"
down_revision = "0127"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE material_movements (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(id),
            deployment_id uuid NOT NULL,
            boq_item_id uuid NOT NULL,
            kind varchar(10) NOT NULL CHECK (kind IN ('ISSUE', 'RETURN')),
            quantity numeric(15,3) NOT NULL CHECK (quantity > 0),
            unit varchar(50) NOT NULL,
            note text,
            client_op_id varchar(100),
            recorded_by uuid REFERENCES users(id) ON DELETE SET NULL,
            recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            CONSTRAINT uq_material_movements_tenant UNIQUE (tenant_id, id),
            CONSTRAINT material_movement_package_fkey FOREIGN KEY (tenant_id, deployment_id)
                REFERENCES deployments(tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT material_movement_line_fkey FOREIGN KEY (tenant_id, boq_item_id)
                REFERENCES boq_items(tenant_id, id) ON DELETE RESTRICT
        )
    """)
    op.execute("CREATE INDEX ix_material_movements_package ON material_movements (tenant_id, deployment_id, boq_item_id)")
    op.execute("CREATE INDEX ix_material_movements_line ON material_movements (boq_item_id)")
    op.execute("""
        CREATE UNIQUE INDEX uq_material_movements_op ON material_movements (tenant_id, client_op_id)
        WHERE client_op_id IS NOT NULL
    """)
    op.execute("ALTER TABLE material_movements ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE material_movements FORCE ROW LEVEL SECURITY")
    op.execute("""CREATE POLICY tenant_isolation ON material_movements
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)""")


def downgrade() -> None:
    op.execute("DROP TABLE material_movements")
