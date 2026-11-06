"""
Priced BOQ: templates loaded into a design, reasoned adjustments, frozen rates.

Revision: 0118

Chunk 2.4 of docs/reports/module-restructuring (DC-11, DC-21, DC-22, DC-24).

design_boq_templates     catalogue templates loaded into a design's BOQ. A
                         template linked to a feature type brings all its items
                         x that feature's count in the design; unlinked x 1.
design_boq_adjustments   reasoned changes to the priced BOQ, which survive
                         regeneration because they are data, not edits of lines:
                           add      a manual item (product, quantity, reason)
                           exclude  an item of a loaded template that isn't
                                    needed (template, product, reason)
Both are design data: version snapshots carry them (versions.take), so a
baseline counts with its own version's choices.

boq_items (priced lines are item_source 'product'):
  rate_date, rate_source   where the unit rate came from and when it was set;
                           unit_cost / total_cost (existing) hold the rate and
                           the exact line total, copied at submission and
                           frozen once the BOQ is decided
  template_id              the template a line came from
  origin                   adds 'template'
project_boq:
  currency                 the tenant's base currency (DC-11) when written
  warnings                 named problems at submission (unmapped features,
                           missing rates, retired products)
total_cost (existing) is the amount: the exact sum of priced line totals, no
tax (DC-24).
"""

from __future__ import annotations

from alembic import op

revision = "0118"
down_revision = "0117"
branch_labels = None
depends_on = None


def _rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY tenant_isolation ON {table}
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    """)


def upgrade() -> None:
    op.execute("""
        CREATE TABLE design_boq_templates (
            id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   uuid NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
            design_id   uuid NOT NULL,
            template_id uuid NOT NULL,
            loaded_by   uuid REFERENCES users (id) ON DELETE SET NULL,
            loaded_at   timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_design_boq_templates UNIQUE (design_id, template_id),
            CONSTRAINT fk_design_boq_templates_design FOREIGN KEY (tenant_id, design_id)
                REFERENCES designs (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_design_boq_templates_template FOREIGN KEY (tenant_id, template_id)
                REFERENCES product_templates (tenant_id, id) ON DELETE RESTRICT
        )
    """)
    op.execute("""
        CREATE TABLE design_boq_adjustments (
            id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   uuid NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
            design_id   uuid NOT NULL,
            kind        varchar(10) NOT NULL CHECK (kind IN ('add', 'exclude')),
            product_id  uuid NOT NULL,
            template_id uuid,
            quantity    numeric(15, 3),
            reason      text NOT NULL CHECK (length(trim(reason)) > 0),
            created_by  uuid REFERENCES users (id) ON DELETE SET NULL,
            created_at  timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_design_boq_adjustments_shape CHECK (
                (kind = 'add' AND quantity > 0 AND template_id IS NULL)
                OR (kind = 'exclude' AND quantity IS NULL AND template_id IS NOT NULL)),
            CONSTRAINT fk_design_boq_adjustments_design FOREIGN KEY (tenant_id, design_id)
                REFERENCES designs (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_design_boq_adjustments_product FOREIGN KEY (tenant_id, product_id)
                REFERENCES products (tenant_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_design_boq_adjustments_template FOREIGN KEY (tenant_id, template_id)
                REFERENCES product_templates (tenant_id, id) ON DELETE RESTRICT
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_design_boq_exclusions ON design_boq_adjustments (design_id, template_id, product_id)
        WHERE kind = 'exclude'
    """)
    op.execute("CREATE INDEX ix_design_boq_adjustments_design ON design_boq_adjustments (tenant_id, design_id)")
    _rls("design_boq_templates")
    _rls("design_boq_adjustments")

    op.execute("""
        ALTER TABLE boq_items
            ADD COLUMN rate_date   timestamptz,
            ADD COLUMN rate_source varchar(20),
            ADD COLUMN template_id uuid
    """)
    op.execute("ALTER TABLE boq_items DROP CONSTRAINT ck_boq_items_origin")
    op.execute("""
        ALTER TABLE boq_items ADD CONSTRAINT ck_boq_items_origin
            CHECK (origin IN ('derived', 'allowance', 'manual', 'template'))
    """)
    op.execute("ALTER TABLE project_boq ADD COLUMN currency varchar(3), ADD COLUMN warnings jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE project_boq DROP COLUMN warnings, DROP COLUMN currency")
    op.execute("DELETE FROM boq_items WHERE origin = 'template'")
    op.execute("ALTER TABLE boq_items DROP CONSTRAINT ck_boq_items_origin")
    op.execute("""
        ALTER TABLE boq_items ADD CONSTRAINT ck_boq_items_origin CHECK (origin IN ('derived', 'allowance', 'manual'))
    """)
    op.execute("ALTER TABLE boq_items DROP COLUMN template_id, DROP COLUMN rate_source, DROP COLUMN rate_date")
    op.execute("DROP TABLE IF EXISTS design_boq_adjustments")
    op.execute("DROP TABLE IF EXISTS design_boq_templates")
