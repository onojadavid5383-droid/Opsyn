"""Several construction packages per design, their dependencies, partial handover (chunk 4.4, DC-40..42).

Until now a design had one package (DC-9): every row of the design was released, accepted and handed over together.

- `net_assets`, `net_cables`, `design_asset_refs` gain `deployment_id`: the package an item was released in. It stays
  on the row after handover (which package built this asset). Backfilled for every existing package: an open package
  owns its design's rows; a handed-over package owns the rows whose `origin_design_id` is its design (there was exactly
  one package per design, checked below). The row audit triggers are switched off for the backfill and `updated_at` is
  not touched (staleness checks read it).
- `deployments.label`: an optional name for a package (for example "FDT-01 area").
- `deployment_dependencies`: package X can't be handed over before package Y is in service (DC-41: derived from
  connectivity, or added by hand with a reason). No self-dependency; one row per pair. Forced RLS, composite tenant FKs.
- `uq_deployments_open` (one open package per design) is dropped: several packages can be in construction at once. An
  item still belongs to one package only (its single `deployment_id`).
- Approval requests: an as-built BOQ belongs to a package's as-built revision, and two packages can have theirs in
  review at the same time. The one-pending-request-per-design rule (0093, 0127) now excludes as-built BOQs, which get
  one pending request per as-built revision instead.

Follows `if_collection_0002` (the field-collection migrations were chained after 0129).

Downgrade refuses while any design has more than one package, or while more than one as-built BOQ of a design is in
review: the old rules can't represent that, and nothing is deleted to make it fit.
"""
from alembic import op

revision = "0130"
down_revision = "if_collection_0002"
branch_labels = None
depends_on = None

ITEM_TABLES = ("net_assets", "net_cables", "design_asset_refs")


def upgrade() -> None:
    bind = op.get_bind()
    crowded = bind.exec_driver_sql(
        "SELECT count(*) FROM (SELECT design_id FROM deployments GROUP BY design_id HAVING count(*) > 1) x").scalar()
    if crowded:
        raise RuntimeError(f"{crowded} design(s) already have more than one package: the backfill can't tell which "
                           "package owns which row")

    op.execute("ALTER TABLE deployments ADD COLUMN label varchar(120)")
    for t in ITEM_TABLES:
        op.execute(f"ALTER TABLE {t} ADD COLUMN deployment_id uuid")
        op.execute(f"""
            ALTER TABLE {t} ADD CONSTRAINT {t}_deployment_fkey FOREIGN KEY (tenant_id, deployment_id)
                REFERENCES deployments (tenant_id, id) ON DELETE SET NULL (deployment_id)
        """)

    # Backfill (explicit step): no audit rows, updated_at untouched
    op.execute("SELECT set_config('app.audit_bulk', 'off', true)")
    for t in ("net_assets", "net_cables"):
        op.execute(f"""
            UPDATE {t} r SET deployment_id = d.id FROM deployments d
            WHERE r.tenant_id = d.tenant_id AND r.deployment_id IS NULL
              AND ((d.status IN ('IN_PROGRESS', 'ACCEPTED') AND r.design_id = d.design_id)
                OR (d.status = 'PROMOTED' AND r.design_id IS NULL AND r.origin_design_id = d.design_id))
        """)
    op.execute("""
        UPDATE design_asset_refs r SET deployment_id = d.id FROM deployments d
        WHERE r.tenant_id = d.tenant_id AND r.design_id = d.design_id AND r.deployment_id IS NULL
    """)
    op.execute("SELECT set_config('app.audit_bulk', '', true)")
    # Validation: every row of a design under construction now has its package
    left = bind.exec_driver_sql("""
        SELECT (SELECT count(*) FROM net_assets r JOIN deployments d ON d.design_id = r.design_id
                 WHERE d.status IN ('IN_PROGRESS', 'ACCEPTED') AND r.deleted_at IS NULL AND r.deployment_id IS NULL)
             + (SELECT count(*) FROM net_cables r JOIN deployments d ON d.design_id = r.design_id
                 WHERE d.status IN ('IN_PROGRESS', 'ACCEPTED') AND r.deleted_at IS NULL AND r.deployment_id IS NULL)
    """).scalar()
    if left:
        raise RuntimeError(f"{left} rows of designs under construction were left without a package")
    for t in ITEM_TABLES:
        op.execute(f"CREATE INDEX ix_{t}_deployment ON {t} (deployment_id) WHERE deployment_id IS NOT NULL")

    op.execute("""
        CREATE TABLE deployment_dependencies (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            deployment_id uuid NOT NULL,
            depends_on_id uuid NOT NULL,
            origin varchar(12) NOT NULL CHECK (origin IN ('connectivity', 'manual')),
            reason text,
            created_by uuid REFERENCES users(id) ON DELETE SET NULL,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            CONSTRAINT uq_deployment_dependency UNIQUE (deployment_id, depends_on_id),
            CONSTRAINT deployment_dependency_self_check CHECK (deployment_id <> depends_on_id),
            CONSTRAINT deployment_dependency_reason_check CHECK (origin <> 'manual' OR length(btrim(reason)) > 0),
            CONSTRAINT deployment_dependency_package_fkey FOREIGN KEY (tenant_id, deployment_id)
                REFERENCES deployments (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT deployment_dependency_upstream_fkey FOREIGN KEY (tenant_id, depends_on_id)
                REFERENCES deployments (tenant_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_deployment_dependencies_upstream ON deployment_dependencies (depends_on_id)")
    op.execute("ALTER TABLE deployment_dependencies ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE deployment_dependencies FORCE ROW LEVEL SECURITY")
    op.execute("""CREATE POLICY tenant_isolation ON deployment_dependencies
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)""")

    op.execute("DROP INDEX uq_deployments_open")
    op.execute("CREATE INDEX ix_deployments_design ON deployments (design_id, package_seq)")

    op.execute("DROP INDEX uq_approval_requests_pending_subject")
    op.execute("""
        CREATE UNIQUE INDEX uq_approval_requests_pending_subject ON approval_requests (design_id, subject_type)
        WHERE status = 'PENDING' AND subject_type <> 'VARIATION' AND coalesce(payload->>'as_built', '') <> 'true'
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_approval_requests_pending_asbuilt ON approval_requests (subject_id)
        WHERE status = 'PENDING' AND subject_type = 'BOQ' AND coalesce(payload->>'as_built', '') = 'true'
    """)


def downgrade() -> None:
    bind = op.get_bind()
    crowded = bind.exec_driver_sql(
        "SELECT count(*) FROM (SELECT design_id FROM deployments GROUP BY design_id HAVING count(*) > 1) x").scalar()
    if crowded:
        raise RuntimeError(f"{crowded} design(s) have more than one package; below 0130 a design has one package. "
                           "Nothing is deleted to make that fit")
    pending = bind.exec_driver_sql("""
        SELECT count(*) FROM (SELECT design_id FROM approval_requests
            WHERE status = 'PENDING' AND subject_type = 'BOQ' GROUP BY design_id HAVING count(*) > 1) x
    """).scalar()
    if pending:
        raise RuntimeError(f"{pending} design(s) have more than one BOQ in review; decide or withdraw them first")
    op.execute("DROP INDEX uq_approval_requests_pending_asbuilt")
    op.execute("DROP INDEX uq_approval_requests_pending_subject")
    op.execute("""
        CREATE UNIQUE INDEX uq_approval_requests_pending_subject ON approval_requests (design_id, subject_type)
        WHERE status = 'PENDING' AND subject_type <> 'VARIATION'
    """)
    op.execute("DROP INDEX ix_deployments_design")
    op.execute("""
        CREATE UNIQUE INDEX uq_deployments_open ON deployments (design_id)
        WHERE status IN ('IN_PROGRESS', 'ACCEPTED')
    """)
    op.execute("DROP TABLE deployment_dependencies")
    for t in ITEM_TABLES:
        op.execute(f"DROP INDEX ix_{t}_deployment")
        op.execute(f"ALTER TABLE {t} DROP CONSTRAINT {t}_deployment_fkey")
        op.execute(f"ALTER TABLE {t} DROP COLUMN deployment_id")
    op.execute("ALTER TABLE deployments DROP COLUMN label")
