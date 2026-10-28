"""Track the user who created each project for task approvals.

Revision ID: 0102
Revises: 0101
"""

from alembic import op
import sqlalchemy as sa


revision = "0102"
down_revision = "0101"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column("created_by", sa.UUID(), nullable=True),
    )
    op.create_foreign_key(
        "fk_projects_created_by_users",
        "projects",
        "users",
        ["created_by"],
        ["id"],
        ondelete="SET NULL",
    )
    # Older projects did not store their creator. Their recorded owner is the
    # closest existing attribution and remains eligible to approve linked work.
    op.execute(sa.text("UPDATE projects SET created_by = owner_id WHERE created_by IS NULL"))


def downgrade() -> None:
    op.drop_constraint("fk_projects_created_by_users", "projects", type_="foreignkey")
    op.drop_column("projects", "created_by")
