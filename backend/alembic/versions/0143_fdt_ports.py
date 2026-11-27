"""Allow dedicated fibre termination ports on FDTs."""

from alembic import op

revision = "0143"
down_revision = "0142"
branch_labels = None
depends_on = None

EXISTING_TYPES = "'PON', 'UPLINK', 'SPLITTER_IN', 'SPLITTER_OUT', 'FAT_OUT', 'ODF', 'ETHERNET', 'CABINET'"


def _set_port_types(types: str) -> None:
    op.execute("ALTER TABLE net_ports DROP CONSTRAINT net_ports_port_type_check")
    op.execute(f"""
        ALTER TABLE net_ports ADD CONSTRAINT net_ports_port_type_check
        CHECK (port_type IN ({types}))
    """)


def upgrade() -> None:
    _set_port_types(f"{EXISTING_TYPES}, 'FDT_IN', 'FDT_OUT'")


def downgrade() -> None:
    # PostgreSQL rejects the downgrade if it would invalidate recorded ports.
    _set_port_types(EXISTING_TYPES)
