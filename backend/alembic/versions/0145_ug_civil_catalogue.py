"""Underground civil catalogue: chamber and duct types per tenant (underground plan Phase 3, §15.1, §15.4).

- `ug_chamber_types`: handhole/manhole types (SMALL/MEDIUM/LARGE ...) with internal dimensions, the device
  slots the chamber can host, duct entries and the expansion reserve (plan §9.4: 25 %).
- `ug_duct_types`: duct types with internal/external diameter, ways and permissible fill (§10.2, §10.4).

Both optionally point at a priced product in `products` (same tenant) for costing (§15.5, Phase 6).
Technical limits live in CHECK constraints, so the database refuses impossible rows whatever the
API does (test plan P3-S03). Tenant isolation is the 0107 shape: RLS enabled and FORCED, one
`tenant_isolation` policy on app.tenant_id, so the swept-schema test covers them (P3-S01).

Revision ID: 0145
Revises: 0144
"""
from alembic import op

revision = "0145"
down_revision = "0144"
branch_labels = None
depends_on = None

TENANT_POLICY = """
    CREATE POLICY tenant_isolation ON {t}
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
"""


def _rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(TENANT_POLICY.format(t=table))


def upgrade():
    op.execute("""
        CREATE TABLE ug_chamber_types (
            id                 uuid         PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id          uuid         NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            code               varchar(40)  NOT NULL,
            name               varchar(200) NOT NULL,
            kind               varchar(10)  NOT NULL CHECK (kind IN ('handhole', 'manhole')),
            size_class         varchar(10)  NOT NULL CHECK (size_class IN ('SMALL', 'MEDIUM', 'LARGE')),
            internal_length_mm integer      NOT NULL CHECK (internal_length_mm BETWEEN 200 AND 10000),
            internal_width_mm  integer      NOT NULL CHECK (internal_width_mm BETWEEN 200 AND 10000),
            internal_depth_mm  integer      NOT NULL CHECK (internal_depth_mm BETWEEN 200 AND 10000),
            device_slots       integer      NOT NULL CHECK (device_slots BETWEEN 0 AND 64),
            duct_entries       integer      NOT NULL CHECK (duct_entries BETWEEN 1 AND 64),
            reserve_pct        integer      NOT NULL DEFAULT 25 CHECK (reserve_pct BETWEEN 0 AND 90),
            product_id         uuid,
            is_active          boolean      NOT NULL DEFAULT true,
            created_by         uuid         REFERENCES users(id) ON DELETE SET NULL,
            created_at         timestamptz  NOT NULL DEFAULT now(),
            updated_at         timestamptz  NOT NULL DEFAULT now(),
            CONSTRAINT uq_ug_chamber_types_code UNIQUE (tenant_id, code),
            CONSTRAINT ug_chamber_types_product_fkey FOREIGN KEY (tenant_id, product_id)
                REFERENCES products (tenant_id, id) ON DELETE SET NULL (product_id)
        )
    """)
    op.execute("""
        CREATE TABLE ug_duct_types (
            id                   uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id            uuid          NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            code                 varchar(40)   NOT NULL,
            name                 varchar(200)  NOT NULL,
            material             varchar(20)   NOT NULL CHECK (material IN ('HDPE', 'uPVC', 'GI', 'Microduct')),
            internal_diameter_mm numeric(6, 1) NOT NULL CHECK (internal_diameter_mm > 0 AND internal_diameter_mm <= 500),
            external_diameter_mm numeric(6, 1) NOT NULL,
            ways                 integer       NOT NULL CHECK (ways BETWEEN 1 AND 48),
            permissible_fill_pct integer       NOT NULL DEFAULT 40 CHECK (permissible_fill_pct BETWEEN 1 AND 100),
            product_id           uuid,
            is_active            boolean       NOT NULL DEFAULT true,
            created_by           uuid          REFERENCES users(id) ON DELETE SET NULL,
            created_at           timestamptz   NOT NULL DEFAULT now(),
            updated_at           timestamptz   NOT NULL DEFAULT now(),
            CONSTRAINT uq_ug_duct_types_code UNIQUE (tenant_id, code),
            CONSTRAINT ug_duct_types_diameters CHECK (external_diameter_mm > internal_diameter_mm),
            CONSTRAINT ug_duct_types_product_fkey FOREIGN KEY (tenant_id, product_id)
                REFERENCES products (tenant_id, id) ON DELETE SET NULL (product_id)
        )
    """)
    for table in ("ug_chamber_types", "ug_duct_types"):
        op.execute(f"CREATE INDEX ix_{table}_tenant ON {table} (tenant_id)")
        _rls(table)


def downgrade():
    for table in ("ug_duct_types", "ug_chamber_types"):
        op.execute(f"DROP TABLE IF EXISTS {table}")
