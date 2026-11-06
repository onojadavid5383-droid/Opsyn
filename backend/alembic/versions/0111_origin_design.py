"""
Promoted network rows keep their own lineage; the design they came from is recorded on its own.

Revision: 0111

Promotion (deployment.promote) moved a design's rows into the live network
and set lineage_id = design_id, overwriting every row's own lineage with the
design's id: two promoted devices then shared one "lineage", and a feature
could no longer be followed from proposal to live asset (capability matrix
A.2, chunk 0.4 of docs/reports/module-restructuring).

This adds origin_design_id to net_assets and net_cables -- the design a live
row was promoted from -- tenant-scoped like every other reference (0110):
(tenant_id, origin_design_id) -> designs(tenant_id, id), ON DELETE SET NULL
(origin_design_id). Promotion now writes origin_design_id and leaves
lineage_id alone.

Backfill: rows already promoted by the old code carry the design's id in
lineage_id; that becomes their origin_design_id. Their lineage_id is left as
it is -- the per-row lineage it overwrote is gone and is not invented.

Downgrade drops the column; origins recorded after this revision are lost
(lineage_id is not overwritten to compensate).
"""

from __future__ import annotations

from alembic import op

revision = "0111"
down_revision = "0110"
branch_labels = None
depends_on = None

TABLES = ("net_assets", "net_cables")


def upgrade() -> None:
    for t in TABLES:
        op.execute(f"ALTER TABLE {t} ADD COLUMN origin_design_id uuid")
        op.execute(f"""
            UPDATE {t} r SET origin_design_id = r.lineage_id
            FROM designs d
            WHERE r.design_id IS NULL AND d.id = r.lineage_id AND d.tenant_id = r.tenant_id
        """)
        op.execute(f"""
            ALTER TABLE {t} ADD CONSTRAINT fk_{t}_origin_design FOREIGN KEY (tenant_id, origin_design_id)
            REFERENCES designs (tenant_id, id) ON DELETE SET NULL (origin_design_id) NOT VALID
        """)
        op.execute(f"ALTER TABLE {t} VALIDATE CONSTRAINT fk_{t}_origin_design")
        op.execute(f"CREATE INDEX ix_{t}_origin_design ON {t} (tenant_id, origin_design_id) WHERE origin_design_id IS NOT NULL")


def downgrade() -> None:
    for t in TABLES:
        op.execute(f"DROP INDEX IF EXISTS ix_{t}_origin_design")
        op.execute(f"ALTER TABLE {t} DROP CONSTRAINT IF EXISTS fk_{t}_origin_design")
        op.execute(f"ALTER TABLE {t} DROP COLUMN IF EXISTS origin_design_id")
