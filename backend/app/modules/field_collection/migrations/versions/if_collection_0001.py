"""Owned candidate installation after inspected lifecycle 0129; not shared registration.

Online only: source-marker/schema/data preflight cannot be bypassed by SQL export.
Future revisions must preserve this implementation and its pinned SQL assets.
"""
from alembic import context, op

from app.modules.field_collection.migration_support import downgrade_schema, upgrade_schema

revision = 'if_collection_0001'
down_revision = '0129'
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError('Field-collection installation requires online preflight.')
    upgrade_schema(op.get_bind(), context.config.attributes.get('field_collection_roles'))


def downgrade():
    if context.is_offline_mode():
        raise RuntimeError('Field-collection downgrade requires online evidence preflight.')
    downgrade_schema(op.get_bind())
