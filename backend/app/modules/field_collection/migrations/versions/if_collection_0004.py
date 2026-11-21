"""IF-4B.26C: collector identities and credential audit; slot agreed with the restructuring session (19 Nov);
re-chained after 0139 (main's head on 20 Nov: 0136 virtual cabinet, 0137 splice trays, 0138 legacy retirement,
0139 connection allocation).

Whichever of this and the restructuring session's next migration lands in main first keeps its parent;
the other re-chains to the then-current head before its copy (single `alembic heads` confirmed).
"""
from alembic import context, op

from app.modules.field_collection.installation_v0002 import application_role
from app.modules.field_collection.installation_v0004 import install_identity_tables, remove_identity_tables

revision = 'if_collection_0004'
down_revision = '0139'
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError('Collector identity installation requires online role preflight.')
    install_identity_tables(op.get_bind(), application_role(context.config))


def downgrade():
    if context.is_offline_mode():
        raise RuntimeError('Collector identity removal requires online evidence preflight.')
    remove_identity_tables(op.get_bind())
