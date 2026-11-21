"""Persist the network tool group for catalogue products."""
from alembic import op

revision = "0120"
down_revision = "0119"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE products ADD COLUMN product_class varchar(30) CHECK (product_class IN ('splitters', 'cables', 'core', 'distribution', 'civil'))")


def downgrade():
    op.execute("ALTER TABLE products DROP COLUMN product_class")
