"""Construction package (chunk 3.1, DC-9): a deployment becomes the released package.

One package per design release (DC-9; several packages and partial handover come in 4.4). The existing `deployments`
row already is the per-design release (design, version, who/when, note, status); it gains what makes it a package:

  package_number    {project}-PKG-000k, one sequence per project (as BOQ numbers, chunk 2.6), unique per tenant
  package_seq       that sequence
  boq_id            the approved BOQ baseline released with it (tenant-safe FK to project_boq, RESTRICT)
  boq_content_hash  that baseline's fingerprint at release (what the contractor was given); never without boq_id
                    (a baseline backfilled before 2.1 may have no fingerprint, so a backfilled link may carry none)

Backfill: existing deployments are numbered by start time within their project, and linked to the approved baseline of
their design version where one exists (deployments from before relational baselines keep boq_id NULL; nothing is
invented). New packages always carry boq_id: the release path refuses one without (2.8 gate).

Revision ID: 0121
Revises: 0120
"""
from __future__ import annotations

from alembic import op

revision = "0121"
down_revision = "0120"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE deployments
            ADD COLUMN package_number varchar(80),
            ADD COLUMN package_seq integer,
            ADD COLUMN boq_id uuid,
            ADD COLUMN boq_content_hash varchar(64)
    """)
    op.execute("""
        ALTER TABLE deployments ADD CONSTRAINT deployments_boq_fkey
            FOREIGN KEY (tenant_id, boq_id) REFERENCES project_boq (tenant_id, id) ON DELETE RESTRICT
    """)
    # Backfill: number per project by start time; link the approved baseline of the released version
    op.execute("SELECT set_config('app.audit_bulk', 'off', true)")
    op.execute("""
        WITH numbered AS (
            SELECT d.id,
                   row_number() OVER (PARTITION BY g.project_id ORDER BY d.started_at, d.id) AS seq,
                   coalesce(nullif(p.ticket_number, ''), 'PRJ-' || upper(left(replace(p.id::text, '-', ''), 8))) AS prefix
            FROM deployments d
            JOIN designs g ON g.id = d.design_id
            JOIN projects p ON p.id = g.project_id
        )
        UPDATE deployments d SET package_seq = n.seq,
               package_number = n.prefix || '-PKG-' || lpad(n.seq::text, 4, '0')
        FROM numbered n WHERE n.id = d.id
    """)
    op.execute("""
        UPDATE deployments d SET boq_id = (
            SELECT pb.id FROM project_boq pb
            WHERE pb.design_id = d.design_id AND pb.design_version_id = d.version_id AND pb.boq_status = 'approved'
              AND pb.tenant_id = d.tenant_id
            ORDER BY pb.revision DESC LIMIT 1)
    """)
    op.execute("""
        UPDATE deployments d SET boq_content_hash = pb.content_hash
        FROM project_boq pb WHERE pb.id = d.boq_id
    """)
    op.execute("SELECT set_config('app.audit_bulk', '', true)")
    leftover = op.get_bind().exec_driver_sql("SELECT count(*) FROM deployments WHERE package_number IS NULL").scalar()
    if leftover:
        raise RuntimeError(f"{leftover} deployments were not numbered")
    op.execute("ALTER TABLE deployments ALTER COLUMN package_number SET NOT NULL, ALTER COLUMN package_seq SET NOT NULL")
    op.execute("CREATE UNIQUE INDEX uq_deployments_package_number ON deployments (tenant_id, package_number)")
    op.execute("""
        ALTER TABLE deployments ADD CONSTRAINT deployments_boq_hash_check
            CHECK (boq_id IS NOT NULL OR boq_content_hash IS NULL)
    """)


def downgrade() -> None:
    op.execute("ALTER TABLE deployments DROP CONSTRAINT deployments_boq_hash_check")
    op.execute("DROP INDEX uq_deployments_package_number")
    op.execute("ALTER TABLE deployments DROP CONSTRAINT deployments_boq_fkey")
    op.execute("""
        ALTER TABLE deployments DROP COLUMN boq_content_hash, DROP COLUMN boq_id, DROP COLUMN package_seq,
                                DROP COLUMN package_number
    """)
