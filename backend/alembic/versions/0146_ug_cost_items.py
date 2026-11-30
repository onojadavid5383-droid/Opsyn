"""Underground construction cost items: which priced product each civil-works item is bought as (plan §16.3,
Phase 6).

`ug_cost_items` maps the engine's fixed cost items (trench per installation method, crossing per construction
method, chamber installation, reuse of existing chambers and ducts) to a product in the tenant's catalogue. The
rate is that product's `standard_cost` (numeric, never float) in the tenant's base currency: the platform's
priced-BOQ convention (DC-11), so a rate has one home and one audit trail. Chamber and duct material is priced
through the products linked to `ug_chamber_types` / `ug_duct_types` (0145).

Same tenancy as 0145: composite FK to products(tenant_id, id), RLS enabled and FORCED with the 0107 policy.

Revision ID: 0146
Revises: 0145
"""
from alembic import op

revision = "0146"
down_revision = "0145"
branch_labels = None
depends_on = None

# Frozen at this revision (engine/civil/costing.py COST_ITEMS); a later revision widens the CHECK itself.
COST_ITEM_CODES = ("TRENCH_DUCT", "TRENCH_BLOWN", "TRENCH_DIRECT_BURIED", "CROSSING_HDD", "CROSSING_OPEN_CUT",
                   "CHAMBER_INSTALL", "REUSE_CHAMBER", "REUSE_DUCT")

TENANT_POLICY = """
    CREATE POLICY tenant_isolation ON {t}
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
"""


def upgrade():
    codes = ", ".join(f"'{c}'" for c in COST_ITEM_CODES)
    op.execute(f"""
        CREATE TABLE ug_cost_items (
            id          uuid         PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   uuid         NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            item_code   varchar(40)  NOT NULL CHECK (item_code IN ({codes})),
            product_id  uuid         NOT NULL,
            is_active   boolean      NOT NULL DEFAULT true,
            created_by  uuid         REFERENCES users(id) ON DELETE SET NULL,
            created_at  timestamptz  NOT NULL DEFAULT now(),
            updated_at  timestamptz  NOT NULL DEFAULT now(),
            CONSTRAINT uq_ug_cost_items_code UNIQUE (tenant_id, item_code),
            CONSTRAINT ug_cost_items_product_fkey FOREIGN KEY (tenant_id, product_id)
                REFERENCES products (tenant_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_ug_cost_items_tenant ON ug_cost_items (tenant_id)")
    op.execute("ALTER TABLE ug_cost_items ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ug_cost_items FORCE ROW LEVEL SECURITY")
    op.execute(TENANT_POLICY.format(t="ug_cost_items"))


def downgrade():
    op.execute("DROP TABLE IF EXISTS ug_cost_items")
