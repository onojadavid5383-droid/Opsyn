"""Shared-host deployment review access; preserve immutable v0001 assets."""
from alembic import context, op

from app.modules.field_collection.installation_v0002 import application_role, grant_review_access

revision = 'if_collection_0002'
down_revision = 'if_collection_0001'
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError('Shared review role binding requires online preflight.')
    grant_review_access(op.get_bind(), application_role(context.config))


def downgrade():
    # Preserve pre-existing/full grants and retained receipt review. v0001's
    # empty-only removal drops its schema; it remains the evidence safety gate.
    pass
