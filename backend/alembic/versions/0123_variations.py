"""Variations (chunk 3.3): a field submission outside tolerance needs an approved variation before acceptance.

A variation is an approval request (the existing engine, chunk 1.2) with subject_type VARIATION whose subject is the
field submission (0122). Each submission records how it was measured against the tolerance and whether it needs one:

  field_submissions.measure               {"measure": "moved_m" | "length_change_m" | "scope", "value", "limit"}
  field_submissions.needs_variation       true when outside tolerance (substitutions and connection changes always)
  field_submissions.variation_request_id  the variation raised for it (tenant-safe FK)

Existing submissions predate tolerances: needs_variation stays false for them (nothing is invented).

Revision ID: 0123
Revises: 0122
"""
from __future__ import annotations

from alembic import op

revision = "0123"
down_revision = "0122"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE approval_requests DROP CONSTRAINT approval_requests_subject_type_check")
    op.execute("""
        ALTER TABLE approval_requests ADD CONSTRAINT approval_requests_subject_type_check
            CHECK (subject_type IN ('DESIGN_VERSION', 'BOQ', 'VARIATION'))
    """)
    op.execute("""
        ALTER TABLE field_submissions
            ADD COLUMN measure jsonb,
            ADD COLUMN needs_variation boolean NOT NULL DEFAULT false,
            ADD COLUMN variation_request_id uuid,
            ADD CONSTRAINT field_submissions_variation_fkey FOREIGN KEY (tenant_id, variation_request_id)
                REFERENCES approval_requests (tenant_id, id) ON DELETE SET NULL (variation_request_id)
    """)
    op.execute("CREATE UNIQUE INDEX uq_field_submissions_variation ON field_submissions (variation_request_id) "
               "WHERE variation_request_id IS NOT NULL")


def downgrade() -> None:
    op.execute("DROP INDEX uq_field_submissions_variation")
    op.execute("""
        ALTER TABLE field_submissions DROP CONSTRAINT field_submissions_variation_fkey,
            DROP COLUMN variation_request_id, DROP COLUMN needs_variation, DROP COLUMN measure
    """)
    op.execute("DELETE FROM approval_steps WHERE request_id IN (SELECT id FROM approval_requests WHERE subject_type = 'VARIATION')")
    op.execute("DELETE FROM approval_requests WHERE subject_type = 'VARIATION'")
    op.execute("ALTER TABLE approval_requests DROP CONSTRAINT approval_requests_subject_type_check")
    op.execute("""
        ALTER TABLE approval_requests ADD CONSTRAINT approval_requests_subject_type_check
            CHECK (subject_type IN ('DESIGN_VERSION', 'BOQ'))
    """)
