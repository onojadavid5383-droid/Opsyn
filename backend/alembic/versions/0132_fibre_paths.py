"""Fibre terminations and splices: what a fibre is connected to at each end (chunk 5.3).

A fibre is (cable, fibre number); its two ends are side A (at the cable's source device) and side B (at its
destination). Until now nothing said where a fibre end goes, so no path could be followed past a cable.

- `net_fiber_ends`: one row per fibre end that is connected -- EITHER terminated on a port (`port_id`) OR joined in a
  splice (`splice_id`), never both (CHECK). A fibre end is used once (UNIQUE cable, fibre, side) and a port takes one
  fibre (UNIQUE port_id): the database refuses a second use, whatever the caller.
- `net_splices`: where two fibre ends are joined (the closure / joint `asset_id`), with an optional measured loss. A
  splice joins exactly two fibre ends (checked by the service; a splice's ends go with it).
Forced RLS and composite tenant FKs on both. Nothing is backfilled: no terminations or splices were recorded before.
Follows 0131. Downgrade refuses while any is recorded.
"""
from alembic import op

revision = "0132"
down_revision = "0131"
branch_labels = None
depends_on = None

RLS = (
    "ALTER TABLE {t} ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE {t} FORCE ROW LEVEL SECURITY",
    """CREATE POLICY tenant_isolation ON {t}
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)""",
)


def upgrade() -> None:
    op.execute("""
        CREATE TABLE net_splices (
            id          uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   uuid          NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            asset_id    uuid          NOT NULL,
            loss_db     numeric(6, 3) CHECK (loss_db IS NULL OR loss_db BETWEEN 0 AND 30),
            note        text,
            created_by  uuid          REFERENCES users(id) ON DELETE SET NULL,
            created_at  timestamptz   NOT NULL DEFAULT now(),
            CONSTRAINT uq_net_splices_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT net_splices_asset_fkey FOREIGN KEY (tenant_id, asset_id)
                REFERENCES net_assets (tenant_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_net_splices_asset ON net_splices (asset_id)")
    op.execute("""
        CREATE TABLE net_fiber_ends (
            id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   uuid        NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            cable_id    uuid        NOT NULL,
            fiber_no    integer     NOT NULL CHECK (fiber_no >= 1),
            side        char(1)     NOT NULL CHECK (side IN ('A', 'B')),
            port_id     uuid,
            splice_id   uuid,
            created_by  uuid        REFERENCES users(id) ON DELETE SET NULL,
            created_at  timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT net_fiber_ends_one_link CHECK (num_nonnulls(port_id, splice_id) = 1),
            CONSTRAINT uq_net_fiber_ends_end UNIQUE (cable_id, fiber_no, side),
            CONSTRAINT uq_net_fiber_ends_port UNIQUE (port_id),
            CONSTRAINT net_fiber_ends_cable_fkey FOREIGN KEY (tenant_id, cable_id)
                REFERENCES net_cables (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT net_fiber_ends_port_fkey FOREIGN KEY (tenant_id, port_id)
                REFERENCES net_ports (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT net_fiber_ends_splice_fkey FOREIGN KEY (tenant_id, splice_id)
                REFERENCES net_splices (tenant_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_net_fiber_ends_splice ON net_fiber_ends (splice_id) WHERE splice_id IS NOT NULL")
    for t in ("net_splices", "net_fiber_ends"):
        for stmt in RLS:
            op.execute(stmt.format(t=t))


def downgrade() -> None:
    used = op.get_bind().exec_driver_sql(
        "SELECT (SELECT count(*) FROM net_fiber_ends) + (SELECT count(*) FROM net_splices)").scalar()
    if used:
        raise RuntimeError(f"{used} fibre terminations or splices are recorded; below 0132 they can't be kept. "
                           "Nothing is deleted to make that fit")
    op.execute("DROP TABLE net_fiber_ends")
    op.execute("DROP TABLE net_splices")
