"""
Product catalogue: templates, mappings from design features, length classes.

Revision: 0117

Chunk 2.3 of docs/reports/module-restructuring, decisions DC-20, DC-21, DC-23
(plan-reconciliation.md §4a). The 0099 `products` table is reused (DC-5): a
product is one item with its unit and rate.

  products.rate_updated_at   when standard_cost last changed (the rate's date,
                             copied into a BOQ at approval in 2.4)
  product_templates          a "folder" of related products (e.g. a Pole
                             template), optionally linked to a design feature
                             type (feature_kind asset|cable + feature_type,
                             e.g. asset POLE): loading it in a BOQ brings all
                             its items x that feature's count (2.4)
  product_template_items     the template's products with a default quantity
  product_mappings           which product a design feature IS (a FAT with a
                             1:8 splitter -> its product; a 12-fibre
                             box-to-box cable -> its product). Optional
                             fiber_count and attribute_match narrow a rule;
                             the most specific match wins, then priority
  cable_length_classes       DC-23 hook, empty until configured: per cable
                             category (+ optional fibre count), classes by
                             max_length_m mapped to a product; max_length_m
                             NULL = the bulk (per metre) product used beyond
                             the largest class. min_spare_m: optional margin

Products and template items are referenced with RESTRICT: a product in use is
deactivated (is_active), never deleted. Every table is tenant-scoped with
composite tenant FKs (0110) and the 0107 RLS policy. Permission
catalogue.manage (granted by the admin) guards every write.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0117"
down_revision = "0116"
branch_labels = None
depends_on = None

TABLES = ("product_templates", "product_template_items", "product_mappings", "cable_length_classes")


def _rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY tenant_isolation ON {table}
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    """)


def upgrade() -> None:
    op.execute("ALTER TABLE products ADD COLUMN rate_updated_at timestamptz")
    op.execute("UPDATE products SET rate_updated_at = updated_at WHERE standard_cost IS NOT NULL")
    op.execute("ALTER TABLE products ADD CONSTRAINT ck_products_cost CHECK (standard_cost IS NULL OR standard_cost >= 0)")

    op.execute("""
        CREATE TABLE product_templates (
            id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    uuid NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
            name         varchar(120) NOT NULL CHECK (length(trim(name)) > 0),
            description  text,
            feature_kind varchar(10) CHECK (feature_kind IN ('asset', 'cable')),
            feature_type varchar(30),
            is_active    boolean NOT NULL DEFAULT true,
            created_by   uuid REFERENCES users (id) ON DELETE SET NULL,
            created_at   timestamptz NOT NULL DEFAULT now(),
            updated_at   timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_product_templates_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT ck_product_templates_feature CHECK ((feature_kind IS NULL) = (feature_type IS NULL))
        )
    """)
    op.execute("CREATE UNIQUE INDEX uq_product_templates_name ON product_templates (tenant_id, lower(name))")

    op.execute("""
        CREATE TABLE product_template_items (
            id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   uuid NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
            template_id uuid NOT NULL,
            product_id  uuid NOT NULL,
            quantity    numeric(15, 3) NOT NULL CHECK (quantity > 0),
            sort_order  integer NOT NULL DEFAULT 0,
            note        text,
            CONSTRAINT uq_product_template_items UNIQUE (template_id, product_id),
            CONSTRAINT fk_template_items_template FOREIGN KEY (tenant_id, template_id)
                REFERENCES product_templates (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_template_items_product FOREIGN KEY (tenant_id, product_id)
                REFERENCES products (tenant_id, id) ON DELETE RESTRICT
        )
    """)

    op.execute("""
        CREATE TABLE product_mappings (
            id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id       uuid NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
            feature_kind    varchar(10) NOT NULL CHECK (feature_kind IN ('asset', 'cable')),
            feature_type    varchar(30) NOT NULL,
            fiber_count     integer CHECK (fiber_count IS NULL OR fiber_count > 0),
            attribute_match jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(attribute_match) = 'object'),
            product_id      uuid NOT NULL,
            priority        integer NOT NULL DEFAULT 0,
            note            text,
            created_by      uuid REFERENCES users (id) ON DELETE SET NULL,
            created_at      timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT fk_product_mappings_product FOREIGN KEY (tenant_id, product_id)
                REFERENCES products (tenant_id, id) ON DELETE RESTRICT
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_product_mappings_rule ON product_mappings
            (tenant_id, feature_kind, feature_type, coalesce(fiber_count, 0), attribute_match)
    """)

    op.execute("""
        CREATE TABLE cable_length_classes (
            id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id      uuid NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
            cable_category varchar(30) NOT NULL,
            fiber_count    integer CHECK (fiber_count IS NULL OR fiber_count > 0),
            max_length_m   numeric(10, 2) CHECK (max_length_m IS NULL OR max_length_m > 0),
            min_spare_m    numeric(10, 2) NOT NULL DEFAULT 0 CHECK (min_spare_m >= 0),
            product_id     uuid NOT NULL,
            created_by     uuid REFERENCES users (id) ON DELETE SET NULL,
            created_at     timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT fk_length_classes_product FOREIGN KEY (tenant_id, product_id)
                REFERENCES products (tenant_id, id) ON DELETE RESTRICT
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_cable_length_classes ON cable_length_classes
            (tenant_id, cable_category, coalesce(fiber_count, 0), coalesce(max_length_m, -1))
    """)

    for t in TABLES:
        _rls(t)

    op.get_bind().execute(sa.text("""
        INSERT INTO feature_permissions (feature_key, feature_label, module, description)
        VALUES ('catalogue.manage', 'Manage product catalogue', 'catalogue',
                'Create and edit products, templates, design-to-product mappings and cable length classes')
        ON CONFLICT (feature_key) DO NOTHING
    """))


def downgrade() -> None:
    op.execute("DELETE FROM role_feature_overrides WHERE feature_key = 'catalogue.manage'")
    op.execute("DELETE FROM department_feature_grants WHERE feature_key = 'catalogue.manage'")
    op.execute("DELETE FROM feature_permissions WHERE feature_key = 'catalogue.manage'")
    for t in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {t}")
    op.execute("ALTER TABLE products DROP CONSTRAINT ck_products_cost")
    op.execute("ALTER TABLE products DROP COLUMN rate_updated_at")
