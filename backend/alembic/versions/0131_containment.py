"""Containment and support as explicit records (chunk 5.2, DC-43).

The plan: a cable occupies a duct, a box is mounted on a pole, equipment is housed at a site -- recorded, never inferred
from geometry (two features drawn at the same place are not thereby related).

- `net_ducts`: ducts are their own linear records (DC-43), with the same identity, design, package and lifecycle columns
  as `net_cables` (a duct is drawn in a design, released in a package, built, verified, accepted and handed over like a
  cable). Size, sub-duct count and ownership are columns; each end is a structure (chamber, handhole, cabinet, site...)
  checked by the service. Codes as cables: unique among live ducts, and within a design. Row audit trigger
  (`network_audit_row('duct')`; the audit trail's entity types gain 'duct'), forced RLS, composite tenant FKs.
- `net_cable_ducts`: the duct sections a cable runs through, in order (`seq` 1..n), optionally in a numbered sub-duct.
  It belongs to the cable (deleted with it; goes live with it). One row per (cable, seq); a cable passes a duct once.
- `net_supports`: an asset mounted on another (`MOUNTED_ON`: a FAT or closure on a pole). It belongs to the supported
  asset; one support per asset; never itself.
- Field tests, evidence and defects can be about a duct (`target_kind` 'duct'): a duct is built, tested, inspected
  and verified like a cable.
- Housing (equipment at a site, a splitter in a cabinet) stays `net_assets.parent_id`, already explicit; the service now
  checks the host can house it.

Nothing is backfilled: existing plant has no recorded duct or mounting, and proximity is not evidence (the review
plan). Follows 0130.
"""
from alembic import op

revision = "0131"
down_revision = "0130"
branch_labels = None
depends_on = None

RLS = (
    "ALTER TABLE {t} ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE {t} FORCE ROW LEVEL SECURITY",
    """CREATE POLICY tenant_isolation ON {t}
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)""",
)
# network/lifecycle.py LIFECYCLE_STATES, frozen here (a migration must not change when that module does)
LIFECYCLE = ("DRAFT", "PLANNED", "DESIGNED", "UNDER_REVIEW", "APPROVED", "CONSTRUCTION", "INSTALLED", "TESTING",
             "VERIFIED", "ACTIVE", "FAULTY", "RETIRED", "REJECTED")


# field records whose target can now be a duct, and what they allowed before (0124, 0129)
TARGETS = {"field_tests": "'asset', 'cable'", "field_evidence": "'asset', 'cable', 'package'",
           "field_defects": "'asset', 'cable', 'package'"}


def upgrade() -> None:
    states = ", ".join(f"'{s}'" for s in LIFECYCLE)
    op.execute(f"""
        CREATE TABLE net_ducts (
            id                uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id         uuid          NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            asset_code        varchar(100)  NOT NULL,
            name              varchar(200),
            geom              geometry(LineString, 4326) NOT NULL,
            design_geom       geometry(LineString, 4326),
            asbuilt_geom      geometry(LineString, 4326),
            length_m          numeric(12, 2),
            size_mm           integer       CHECK (size_mm IS NULL OR size_mm BETWEEN 10 AND 2000),
            subduct_count     integer       NOT NULL DEFAULT 1 CHECK (subduct_count BETWEEN 1 AND 48),
            ownership         varchar(20)   CHECK (ownership IS NULL OR ownership IN ('OWNED', 'LEASED', 'SHARED')),
            from_asset_id     uuid,
            to_asset_id       uuid,
            lifecycle_status  varchar(20)   NOT NULL DEFAULT 'PLANNED' CHECK (lifecycle_status IN ({states})),
            creation_method   varchar(20)   NOT NULL DEFAULT 'MANUAL',
            project_id        uuid,
            design_id         uuid,
            origin_design_id  uuid,
            deployment_id     uuid,
            lineage_id        uuid          NOT NULL DEFAULT gen_random_uuid(),
            attributes        jsonb         NOT NULL DEFAULT '{{}}'::jsonb,
            installed_at      timestamptz,
            installed_by      uuid          REFERENCES users(id) ON DELETE SET NULL,
            verified_at       timestamptz,
            verified_by       uuid          REFERENCES users(id) ON DELETE SET NULL,
            verify_override_reason text,
            created_by        uuid          REFERENCES users(id) ON DELETE SET NULL,
            updated_by        uuid          REFERENCES users(id) ON DELETE SET NULL,
            created_at        timestamptz   NOT NULL DEFAULT now(),
            updated_at        timestamptz   NOT NULL DEFAULT now(),
            deleted_at        timestamptz,
            deleted_by        uuid          REFERENCES users(id) ON DELETE SET NULL,
            CONSTRAINT uq_net_ducts_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT net_ducts_ends_check CHECK (from_asset_id IS NULL OR to_asset_id IS NULL OR from_asset_id <> to_asset_id),
            CONSTRAINT net_ducts_from_fkey FOREIGN KEY (tenant_id, from_asset_id)
                REFERENCES net_assets (tenant_id, id) ON DELETE SET NULL (from_asset_id),
            CONSTRAINT net_ducts_to_fkey FOREIGN KEY (tenant_id, to_asset_id)
                REFERENCES net_assets (tenant_id, id) ON DELETE SET NULL (to_asset_id),
            CONSTRAINT net_ducts_design_fkey FOREIGN KEY (tenant_id, design_id)
                REFERENCES designs (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT net_ducts_project_fkey FOREIGN KEY (tenant_id, project_id)
                REFERENCES projects (tenant_id, id) ON DELETE SET NULL (project_id),
            CONSTRAINT net_ducts_deployment_fkey FOREIGN KEY (tenant_id, deployment_id)
                REFERENCES deployments (tenant_id, id) ON DELETE SET NULL (deployment_id)
        )
    """)
    op.execute("CREATE INDEX ix_net_ducts_geom ON net_ducts USING gist (geom)")
    op.execute("CREATE INDEX ix_net_ducts_design ON net_ducts (design_id) WHERE design_id IS NOT NULL")
    op.execute("CREATE INDEX ix_net_ducts_deployment ON net_ducts (deployment_id) WHERE deployment_id IS NOT NULL")
    op.execute("CREATE INDEX ix_net_ducts_ends ON net_ducts (from_asset_id, to_asset_id)")
    op.execute("""CREATE UNIQUE INDEX uq_net_ducts_live_code ON net_ducts (tenant_id, asset_code)
                  WHERE design_id IS NULL AND deleted_at IS NULL""")
    op.execute("""CREATE UNIQUE INDEX uq_net_ducts_design_code ON net_ducts (tenant_id, design_id, asset_code)
                  WHERE design_id IS NOT NULL AND deleted_at IS NULL""")

    op.execute("""
        CREATE TABLE net_cable_ducts (
            id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   uuid        NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            cable_id    uuid        NOT NULL,
            duct_id     uuid        NOT NULL,
            seq         integer     NOT NULL CHECK (seq >= 1),
            subduct     integer     CHECK (subduct IS NULL OR subduct >= 1),
            created_by  uuid        REFERENCES users(id) ON DELETE SET NULL,
            created_at  timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_net_cable_ducts_seq UNIQUE (cable_id, seq),
            CONSTRAINT uq_net_cable_ducts_once UNIQUE (cable_id, duct_id),
            CONSTRAINT net_cable_ducts_cable_fkey FOREIGN KEY (tenant_id, cable_id)
                REFERENCES net_cables (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT net_cable_ducts_duct_fkey FOREIGN KEY (tenant_id, duct_id)
                REFERENCES net_ducts (tenant_id, id) ON DELETE RESTRICT
        )
    """)
    op.execute("CREATE INDEX ix_net_cable_ducts_duct ON net_cable_ducts (duct_id)")

    op.execute("""
        CREATE TABLE net_supports (
            id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id      uuid        NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            asset_id       uuid        NOT NULL,
            host_asset_id  uuid        NOT NULL,
            kind           varchar(12) NOT NULL DEFAULT 'MOUNTED_ON' CHECK (kind IN ('MOUNTED_ON')),
            created_by     uuid        REFERENCES users(id) ON DELETE SET NULL,
            created_at     timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_net_supports_asset UNIQUE (asset_id),
            CONSTRAINT net_supports_self_check CHECK (asset_id <> host_asset_id),
            CONSTRAINT net_supports_asset_fkey FOREIGN KEY (tenant_id, asset_id)
                REFERENCES net_assets (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT net_supports_host_fkey FOREIGN KEY (tenant_id, host_asset_id)
                REFERENCES net_assets (tenant_id, id) ON DELETE RESTRICT
        )
    """)
    op.execute("CREATE INDEX ix_net_supports_host ON net_supports (host_asset_id)")

    for t in ("net_ducts", "net_cable_ducts", "net_supports"):
        for stmt in RLS:
            op.execute(stmt.format(t=t))
    # the audit trail records ducts too (0092 allowed asset, cable, connection, design)
    op.execute("ALTER TABLE network_audit_log DROP CONSTRAINT network_audit_log_entity_type_check")
    op.execute("""ALTER TABLE network_audit_log ADD CONSTRAINT network_audit_log_entity_type_check
                  CHECK (entity_type IN ('asset', 'cable', 'connection', 'design', 'duct'))""")
    # a duct is built, tested, inspected and verified like a cable: tests, evidence and defects can be about one
    for t, kinds in TARGETS.items():
        op.execute(f"ALTER TABLE {t} DROP CONSTRAINT {t}_target_kind_check")
        op.execute(f"ALTER TABLE {t} ADD CONSTRAINT {t}_target_kind_check CHECK (target_kind IN ({kinds}, 'duct'))")
    op.execute("""
        CREATE TRIGGER net_ducts_audit AFTER INSERT OR UPDATE OR DELETE ON net_ducts
        FOR EACH ROW EXECUTE FUNCTION network_audit_row('duct')
    """)


def downgrade() -> None:
    bind = op.get_bind()
    used = bind.exec_driver_sql("""
        SELECT (SELECT count(*) FROM net_ducts) + (SELECT count(*) FROM net_cable_ducts)
             + (SELECT count(*) FROM net_supports)
             + (SELECT count(*) FROM field_tests WHERE target_kind = 'duct')
             + (SELECT count(*) FROM field_evidence WHERE target_kind = 'duct')
             + (SELECT count(*) FROM field_defects WHERE target_kind = 'duct')
    """).scalar()
    if used:
        raise RuntimeError(f"{used} duct, cable-in-duct or mounting records exist; below 0131 they can't be kept. "
                           "Nothing is deleted to make that fit")
    audited = bind.exec_driver_sql("SELECT count(*) FROM network_audit_log WHERE entity_type = 'duct'").scalar()
    if audited:
        raise RuntimeError(f"{audited} audit entries are about ducts; below 0131 the audit trail can't hold them. "
                           "Nothing is deleted to make that fit")
    for t in ("net_supports", "net_cable_ducts", "net_ducts"):
        op.execute(f"DROP TABLE {t}")
    for t, kinds in TARGETS.items():                 # no duct rows are left (no ducts), so the old rule holds
        op.execute(f"ALTER TABLE {t} DROP CONSTRAINT {t}_target_kind_check")
        op.execute(f"ALTER TABLE {t} ADD CONSTRAINT {t}_target_kind_check CHECK (target_kind IN ({kinds}))")
    op.execute("ALTER TABLE network_audit_log DROP CONSTRAINT network_audit_log_entity_type_check")
    op.execute("""ALTER TABLE network_audit_log ADD CONSTRAINT network_audit_log_entity_type_check
                  CHECK (entity_type IN ('asset', 'cable', 'connection', 'design'))""")
