"""IF-4B.26: audited collector form-access intents; slot agreed with the restructuring session (18 Nov).

Whichever of this and the restructuring session's next migration lands in main first keeps its parent;
the other re-chains to the then-current head before its copy (single `alembic heads` confirmed).
"""
from alembic import context, op

from app.modules.field_collection.installation_v0002 import application_role
from app.modules.field_collection.installation_v0003 import install_grants_table, remove_grants_table

revision = 'if_collection_0003'
down_revision = '0134'
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError('Collector access installation requires online role preflight.')
    install_grants_table(op.get_bind(), application_role(context.config))


def downgrade():
    if context.is_offline_mode():
        raise RuntimeError('Collector access removal requires online evidence preflight.')
    remove_grants_table(op.get_bind())
