"""Store the design method selected at creation."""

from alembic import op

revision = "0140"
down_revision = "if_collection_0004"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE designs ADD COLUMN selected_method varchar(6)
        CONSTRAINT ck_designs_selected_method CHECK (selected_method IN ('manual', 'auto'))
    """)


def downgrade():
    op.drop_column("designs", "selected_method")
