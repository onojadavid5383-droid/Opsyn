"""Capacity reservations, allocations and observations (chunk 5.4).

The plan: design, installed, reserved, allocated and observed capacity are distinct, each with a source; double
allocation is refused; reservations have an owner and an expiry.

- `net_capacity_claims`: a port, or a cable fibre (cable, fibre number), RESERVED or ALLOCATED for an owner (a customer,
  a service, a project: who it is for), with a purpose and the person who claimed it. A reservation has an expiry
  (CHECK); an allocation has none. A claim ends when released (who, when, why: "released", "expired", "allocated").
  **One active claim per port and per fibre**: partial unique indexes on the unreleased claims, so the database
  refuses a double allocation whatever the caller. Exactly one resource per claim (CHECK).
- `net_capacity_observations`: a measured / reported figure for a device or a cable (`used`: ports or fibres in use),
  with its source (field, NMS, import), when it was observed and who recorded it. Kept as history; the latest counts.
Forced RLS and composite tenant FKs. Nothing backfilled. Follows 0132. Downgrade refuses while any is recorded.
"""
from alembic import op

revision = "0133"
down_revision = "0132"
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
        CREATE TABLE net_capacity_claims (
            id              uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id       uuid          NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            port_id         uuid,
            cable_id        uuid,
            fiber_no        integer       CHECK (fiber_no IS NULL OR fiber_no >= 1),
            kind            varchar(10)   NOT NULL CHECK (kind IN ('RESERVED', 'ALLOCATED')),
            owner           varchar(200)  NOT NULL CHECK (length(btrim(owner)) > 0),
            purpose         text,
            expires_at      timestamptz,
            source          varchar(20)   NOT NULL DEFAULT 'manual' CHECK (source IN ('manual', 'import', 'design')),
            created_by      uuid          REFERENCES users(id) ON DELETE SET NULL,
            created_at      timestamptz   NOT NULL DEFAULT clock_timestamp(),
            released_at     timestamptz,
            released_by     uuid          REFERENCES users(id) ON DELETE SET NULL,
            release_reason  varchar(20)   CHECK (release_reason IS NULL OR release_reason IN ('released', 'expired', 'allocated')),
            CONSTRAINT net_capacity_claims_one_resource CHECK (
                (port_id IS NOT NULL AND cable_id IS NULL AND fiber_no IS NULL)
                OR (port_id IS NULL AND cable_id IS NOT NULL AND fiber_no IS NOT NULL)),
            CONSTRAINT net_capacity_claims_expiry CHECK (kind <> 'RESERVED' OR expires_at IS NOT NULL),
            CONSTRAINT net_capacity_claims_released CHECK ((released_at IS NULL) = (release_reason IS NULL)),
            CONSTRAINT net_capacity_claims_port_fkey FOREIGN KEY (tenant_id, port_id)
                REFERENCES net_ports (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT net_capacity_claims_cable_fkey FOREIGN KEY (tenant_id, cable_id)
                REFERENCES net_cables (tenant_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("""CREATE UNIQUE INDEX uq_net_capacity_claims_port ON net_capacity_claims (port_id)
                  WHERE released_at IS NULL AND port_id IS NOT NULL""")
    op.execute("""CREATE UNIQUE INDEX uq_net_capacity_claims_fibre ON net_capacity_claims (cable_id, fiber_no)
                  WHERE released_at IS NULL AND cable_id IS NOT NULL""")
    op.execute("""CREATE INDEX ix_net_capacity_claims_expiry ON net_capacity_claims (expires_at)
                  WHERE released_at IS NULL AND kind = 'RESERVED'""")
    op.execute("""
        CREATE TABLE net_capacity_observations (
            id           uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    uuid          NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            asset_id     uuid,
            cable_id     uuid,
            measure      varchar(20)   NOT NULL DEFAULT 'used' CHECK (measure IN ('used')),
            value        integer       NOT NULL CHECK (value >= 0),
            source       varchar(20)   NOT NULL CHECK (source IN ('field', 'nms', 'import')),
            observed_at  timestamptz   NOT NULL,
            note         text,
            recorded_by  uuid          REFERENCES users(id) ON DELETE SET NULL,
            created_at   timestamptz   NOT NULL DEFAULT clock_timestamp(),
            CONSTRAINT net_capacity_observations_one_target CHECK (num_nonnulls(asset_id, cable_id) = 1),
            CONSTRAINT net_capacity_observations_asset_fkey FOREIGN KEY (tenant_id, asset_id)
                REFERENCES net_assets (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT net_capacity_observations_cable_fkey FOREIGN KEY (tenant_id, cable_id)
                REFERENCES net_cables (tenant_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_net_capacity_observations_asset ON net_capacity_observations (asset_id, observed_at DESC)")
    op.execute("CREATE INDEX ix_net_capacity_observations_cable ON net_capacity_observations (cable_id, observed_at DESC)")
    for t in ("net_capacity_claims", "net_capacity_observations"):
        for stmt in RLS:
            op.execute(stmt.format(t=t))


def downgrade() -> None:
    used = op.get_bind().exec_driver_sql(
        "SELECT (SELECT count(*) FROM net_capacity_claims) + (SELECT count(*) FROM net_capacity_observations)").scalar()
    if used:
        raise RuntimeError(f"{used} capacity claims or observations are recorded; below 0133 they can't be kept. "
                           "Nothing is deleted to make that fit")
    op.execute("DROP TABLE net_capacity_observations")
    op.execute("DROP TABLE net_capacity_claims")
