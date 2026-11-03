"""Persist one-time token redemption independently of the Redis cache.

Revision: 0109

Only the privileged authentication session needs this global hash registry.
The marker and password update commit atomically. Keep expired markers until
an operator-approved retention job removes them; tokens themselves expire.
"""

from alembic import op

revision = "0109"
down_revision = "0108"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE auth_token_redemptions (
            token_hash varchar(64) PRIMARY KEY,
            expires_at timestamptz NOT NULL,
            redeemed_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    # Migration 0108 gives the app role default DML grants. This registry is
    # deliberately system-only, so ordinary requests cannot erase used markers.
    op.execute("REVOKE ALL ON auth_token_redemptions FROM PUBLIC, opsyn_app")


def downgrade() -> None:
    # Removing this registry discards replay protection for tokens whose Redis
    # markers have been lost. Roll back only after outstanding links expire.
    op.execute("DROP TABLE auth_token_redemptions")
