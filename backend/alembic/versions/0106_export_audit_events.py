"""Add export audit metadata and enforce append-only audit records.

Revision ID: 0106
Revises: 0105
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0106"
down_revision = "0105"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("audit_logs", sa.Column("request_id", sa.String(100), nullable=True))
    op.add_column("audit_logs", sa.Column("role_level", sa.Integer(), nullable=True))
    op.add_column("audit_logs", sa.Column("endpoint", sa.String(255), nullable=True))
    op.add_column("audit_logs", sa.Column("filters", JSONB(), nullable=True))
    op.add_column("audit_logs", sa.Column("columns", JSONB(), nullable=True))
    op.add_column("audit_logs", sa.Column("row_count", sa.Integer(), nullable=True))
    op.add_column("audit_logs", sa.Column("status", sa.String(20), nullable=True))
    with op.get_context().autocommit_block():
        op.create_index("ix_audit_logs_export_review", "audit_logs",
                        ["tenant_id", "action", "created_at"], postgresql_concurrently=True)
    op.execute("""
        CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs is append-only';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER audit_logs_append_only
        BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS audit_logs_append_only ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_log_mutation()")
    with op.get_context().autocommit_block():
        op.drop_index("ix_audit_logs_export_review", table_name="audit_logs", postgresql_concurrently=True)
    for column in ("status", "row_count", "columns", "filters", "endpoint", "role_level", "request_id"):
        op.drop_column("audit_logs", column)
