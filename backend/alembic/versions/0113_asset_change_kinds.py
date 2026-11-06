"""
Designs propose MODIFY and RETIRE of live assets, besides REUSE.

Revision: 0113

0112 let a design reference an existing live asset only to REUSE it as it
is. A design must also be able to propose changing a live asset (name,
description, capacity, attributes) or retiring it, without copying it into
the design (DC-7: in-place proposal model, explicit change references).
Chunk 1.5c of docs/reports/module-restructuring.

design_asset_refs gains:
  - change_kind     REUSE | MODIFY | RETIRE (still one reference per design and asset)
  - proposed        the proposed field values (MODIFY only; required for it)
  - reason          why (required by the service for RETIRE; optional for MODIFY)
  - base_updated_at the live asset's updated_at when the change was proposed.
                    Handover applies a MODIFY/RETIRE only if the live asset has
                    not changed since (reconciliation, never a silent overwrite);
                    required for MODIFY and RETIRE.

All new columns are nullable with no default so older version snapshots
(jsonb_populate_record in versions.restore) still restore as REUSE rows.
"""

from __future__ import annotations

from alembic import op

revision = "0113"
down_revision = "0112"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE design_asset_refs ADD COLUMN proposed jsonb")
    op.execute("ALTER TABLE design_asset_refs ADD COLUMN reason text")
    op.execute("ALTER TABLE design_asset_refs ADD COLUMN base_updated_at timestamptz")
    op.execute("ALTER TABLE design_asset_refs DROP CONSTRAINT design_asset_refs_change_kind_check")
    op.execute("""
        ALTER TABLE design_asset_refs ADD CONSTRAINT design_asset_refs_change_kind_check
            CHECK (change_kind IN ('REUSE', 'MODIFY', 'RETIRE'))
    """)
    op.execute("""
        ALTER TABLE design_asset_refs ADD CONSTRAINT ck_design_asset_refs_modify_proposed
            CHECK (change_kind <> 'MODIFY' OR (proposed IS NOT NULL AND jsonb_typeof(proposed) = 'object'))
    """)
    op.execute("""
        ALTER TABLE design_asset_refs ADD CONSTRAINT ck_design_asset_refs_change_base
            CHECK (change_kind = 'REUSE' OR base_updated_at IS NOT NULL)
    """)


def downgrade() -> None:
    # MODIFY/RETIRE proposals can't be represented before 0113: they are dropped
    op.execute("DELETE FROM design_asset_refs WHERE change_kind <> 'REUSE'")
    op.execute("ALTER TABLE design_asset_refs DROP CONSTRAINT ck_design_asset_refs_change_base")
    op.execute("ALTER TABLE design_asset_refs DROP CONSTRAINT ck_design_asset_refs_modify_proposed")
    op.execute("ALTER TABLE design_asset_refs DROP CONSTRAINT design_asset_refs_change_kind_check")
    op.execute("""
        ALTER TABLE design_asset_refs ADD CONSTRAINT design_asset_refs_change_kind_check
            CHECK (change_kind IN ('REUSE'))
    """)
    op.execute("ALTER TABLE design_asset_refs DROP COLUMN base_updated_at")
    op.execute("ALTER TABLE design_asset_refs DROP COLUMN reason")
    op.execute("ALTER TABLE design_asset_refs DROP COLUMN proposed")
