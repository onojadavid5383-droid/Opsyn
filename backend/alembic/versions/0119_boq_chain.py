"""
Master and child BOQs: numbering, parent chain, release to downstream teams.

Revision: 0119

Chunk 2.6 of docs/reports/module-restructuring (DC-17, DC-18, DC-19, DC-27).

project_boq:
  role             master | child. A BOQ submitted while its project has no
                   approved BOQ yet is a master; afterwards each submission is
                   a complete child of the project's latest approved BOQ.
  parent_boq_id    the parent (a child's), tenant-safe FK
  sequence         one sequence per project, never reused (UNIQUE)
  boq_number       becomes {project}-MBOQ-0001 / {project}-BOQ-000k, UNIQUE per
                   tenant; {project} = ticket number, else PRJ-<8 of the id>
  released_at/by   set when the BOQ is approved: only approved BOQs go on to
                   finance, stores, audit and deployment (DC-18)

Permission boq.receive: whoever the admin grants it (finance, stores, audit,
deployment staff) is notified when a BOQ is approved and released.

Backfill: existing baselines are numbered by app.modules.design.boq_numbering
(the rule the submission path uses), project by project in submission order.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0119"
down_revision = "0118"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.modules.design.boq_numbering import Event, backfill, project_prefix

    op.execute("""
        ALTER TABLE project_boq
            ADD COLUMN role          varchar(10) CONSTRAINT ck_project_boq_role CHECK (role IN ('master', 'child')),
            ADD COLUMN parent_boq_id uuid,
            ADD COLUMN sequence      integer CONSTRAINT ck_project_boq_sequence CHECK (sequence >= 1),
            ADD COLUMN released_at   timestamptz,
            ADD COLUMN released_by   uuid REFERENCES users (id) ON DELETE SET NULL,
            ADD CONSTRAINT fk_project_boq_parent FOREIGN KEY (tenant_id, parent_boq_id)
                REFERENCES project_boq (tenant_id, id) ON DELETE RESTRICT,
            ADD CONSTRAINT ck_project_boq_parent CHECK ((role = 'child') = (parent_boq_id IS NOT NULL) OR role IS NULL)
    """)
    conn = op.get_bind()
    rows = conn.execute(sa.text("""
        SELECT b.id, b.project_id, p.ticket_number, coalesce(b.submitted_at, b.created_at) AS submitted_at,
               CASE WHEN b.boq_status = 'approved' THEN coalesce(b.approved_at, b.updated_at) END AS approved_at,
               b.approved_by
        FROM project_boq b JOIN projects p ON p.id = b.project_id
        WHERE b.approval_request_id IS NOT NULL
        ORDER BY b.project_id
    """)).all()
    by_project: dict = {}
    for r in rows:
        by_project.setdefault((r.project_id, r.ticket_number), []).append(r)
    for (pid, ticket), items in by_project.items():
        numbered = backfill(project_prefix(ticket, pid), [Event(r.id, r.submitted_at, r.approved_at) for r in items])
        for r in items:
            n = numbered[r.id]
            conn.execute(sa.text("""
                UPDATE project_boq SET role = :role, sequence = :seq, boq_number = :no, parent_boq_id = :parent,
                       released_at = :rel, released_by = :rel_by
                WHERE id = :id
            """), {"role": n.role, "seq": n.seq, "no": n.number, "parent": n.parent, "id": r.id,
                   "rel": r.approved_at, "rel_by": r.approved_by if r.approved_at else None})
    op.execute("CREATE UNIQUE INDEX uq_project_boq_sequence ON project_boq (project_id, sequence) WHERE sequence IS NOT NULL")
    op.execute("""
        CREATE UNIQUE INDEX uq_project_boq_number ON project_boq (tenant_id, boq_number)
        WHERE approval_request_id IS NOT NULL
    """)
    op.execute("CREATE INDEX ix_project_boq_parent ON project_boq (tenant_id, parent_boq_id) WHERE parent_boq_id IS NOT NULL")
    conn.execute(sa.text("""
        INSERT INTO feature_permissions (feature_key, feature_label, module, description)
        VALUES ('boq.receive', 'Receive approved BOQs', 'boq',
                'Notified when a BOQ is approved and released to finance, stores, audit and deployment')
        ON CONFLICT (feature_key) DO NOTHING
    """))


def downgrade() -> None:
    op.execute("DELETE FROM role_feature_overrides WHERE feature_key = 'boq.receive'")
    op.execute("DELETE FROM department_feature_grants WHERE feature_key = 'boq.receive'")
    op.execute("DELETE FROM feature_permissions WHERE feature_key = 'boq.receive'")
    op.execute("DROP INDEX IF EXISTS ix_project_boq_parent")
    op.execute("DROP INDEX IF EXISTS uq_project_boq_number")
    op.execute("DROP INDEX IF EXISTS uq_project_boq_sequence")
    op.execute("""
        UPDATE project_boq SET boq_number = 'BOQ-R' || revision WHERE approval_request_id IS NOT NULL
    """)
    op.execute("""
        ALTER TABLE project_boq
            DROP CONSTRAINT ck_project_boq_parent, DROP CONSTRAINT fk_project_boq_parent,
            DROP COLUMN released_by, DROP COLUMN released_at, DROP COLUMN sequence, DROP COLUMN parent_boq_id,
            DROP COLUMN role
    """)
