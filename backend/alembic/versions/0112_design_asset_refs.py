"""
Design references to live assets -- reuse an existing pole instead of duplicating it.

Revision: 0112

Auto design offered a live pole to the engine as an existing structure and
then stored the engine's pole as a NEW design row (existing=true, linked by
a text code). Promotion made that row a second live pole beside the original,
and the approved BOQ listed it (capability matrix D6, proven in chunk 0.8 of
docs/reports/module-restructuring).

design_asset_refs records what a design does with an EXISTING live asset --
for now only REUSE (use it as it is: nothing is created, bought or
promoted for it; modify/retire are later chunks). One row per design and
asset, with how the match was made (method, distance) for review.

Tenant-scoped like every other reference (0110): (tenant_id, design_id) ->
designs ON DELETE CASCADE (the reference is part of the design), and
(tenant_id, asset_id) -> net_assets ON DELETE RESTRICT (a referenced live
asset cannot be hard-deleted from under a design; retiring or soft-deleting
it is caught by validation, release and handover). RLS deny-by-default in the
0107 shape; the restricted app role gets access through 0108's default
privileges.
"""

from __future__ import annotations

from alembic import op

revision = "0112"
down_revision = "0111"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE design_asset_refs (
            id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id        uuid NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
            design_id        uuid NOT NULL,
            asset_id         uuid NOT NULL,
            change_kind      varchar(10) NOT NULL DEFAULT 'REUSE' CHECK (change_kind IN ('REUSE')),
            match_method     varchar(40) NOT NULL CHECK (match_method IN ('ENGINE_EXISTING_STRUCTURE', 'MANUAL')),
            match_distance_m numeric(8, 2),
            attributes       jsonb NOT NULL DEFAULT '{}',
            created_by       uuid REFERENCES users (id) ON DELETE SET NULL,
            created_at       timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_design_asset_refs UNIQUE (design_id, asset_id),
            CONSTRAINT fk_design_asset_refs_design FOREIGN KEY (tenant_id, design_id)
                REFERENCES designs (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_design_asset_refs_asset FOREIGN KEY (tenant_id, asset_id)
                REFERENCES net_assets (tenant_id, id) ON DELETE RESTRICT
        )
    """)
    op.execute("CREATE INDEX ix_design_asset_refs_asset ON design_asset_refs (tenant_id, asset_id)")
    op.execute("ALTER TABLE design_asset_refs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE design_asset_refs FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON design_asset_refs
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS design_asset_refs")
