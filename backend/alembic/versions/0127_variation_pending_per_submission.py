"""One pending variation per field submission, not per design (chunk 3.7).

0093 allowed one PENDING approval request per (design, subject type). That is right for a design version and its BOQ,
but a VARIATION (0123) belongs to one field submission: a package whose crew reported two out-of-tolerance changes could
put only the first into review, and the second failed on this index (an unhandled 500). The rule becomes:

- DESIGN_VERSION and BOQ: still one pending request per design;
- VARIATION: one pending request per field submission (its subject), as `submissions.raise_variation` already checks.

No data changes: every row valid under the old index is valid under the new pair. Downgrade restores the old index and
refuses (with a clear message) while a design has more than one variation pending, rather than dropping any of them.
"""
from alembic import op

revision = "0127"
down_revision = "0126"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE UNIQUE INDEX uq_approval_requests_pending_subject ON approval_requests (design_id, subject_type)
        WHERE status = 'PENDING' AND subject_type <> 'VARIATION'
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_approval_requests_pending_variation ON approval_requests (subject_id)
        WHERE status = 'PENDING' AND subject_type = 'VARIATION'
    """)
    op.execute("DROP INDEX uq_approval_requests_pending")


def downgrade() -> None:
    crowded = op.get_bind().exec_driver_sql("""
        SELECT count(*) FROM (
            SELECT design_id FROM approval_requests WHERE status = 'PENDING' AND subject_type = 'VARIATION'
            GROUP BY design_id HAVING count(*) > 1) x
    """).scalar()
    if crowded:
        raise RuntimeError(f"{crowded} design(s) have more than one variation pending; decide or withdraw them before "
                           "downgrading below 0127 (0093's index allows one per design)")
    op.execute("""
        CREATE UNIQUE INDEX uq_approval_requests_pending ON approval_requests (design_id, subject_type)
        WHERE status = 'PENDING'
    """)
    op.execute("DROP INDEX uq_approval_requests_pending_variation")
    op.execute("DROP INDEX uq_approval_requests_pending_subject")
