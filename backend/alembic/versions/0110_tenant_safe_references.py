"""
Tenant-safe references -- a lifecycle row can only reference a row of its own tenant.

Revision: 0110

RLS (0107) checks only the tenant_id of the row being written. A foreign key
check bypasses RLS, so with single-column foreign keys a tenant A row could
point at a tenant B asset, cable, port, design... and the database accepted
it (proven as the restricted opsyn_app role, chunk 0.4 of
docs/reports/module-restructuring; capability matrix T1).

Every domain reference between tenant-scoped lifecycle tables (38 of them
across 11 referenced tables, listed in REFERENCES; none deferrable, all
ON UPDATE NO ACTION / MATCH SIMPLE as before) becomes a composite key

    (tenant_id, <column>) -> <table>(tenant_id, id)

backed by a UNIQUE (tenant_id, id) on each referenced table, so a
cross-tenant reference is refused like a missing one. The ON DELETE action
of each key is kept exactly; SET NULL becomes SET NULL (<column>) (PG >= 15)
so tenant_id is never nulled. Constraint names are unchanged.

Out of scope, deliberately: actor columns referencing users (created_by,
decided_by, ...) -- attribution, not network/design structure; and the
polymorphic approval_requests.subject_id, which has no foreign key.

Existing data is checked first. Any cross-tenant reference already present
aborts the migration with the offending constraint and row count -- it is
reported, never "fixed" by guessing which tenant is right.
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision = "0110"
down_revision = "0109"
branch_labels = None
depends_on = None

# (table, constraint, column, referenced table, ON DELETE)
REFERENCES: tuple[tuple[str, str, str, str, str], ...] = (
    ("approval_comments", "approval_comments_design_id_fkey", "design_id", "designs", "CASCADE"),
    ("approval_comments", "approval_comments_request_id_fkey", "request_id", "approval_requests", "CASCADE"),
    ("approval_requests", "approval_requests_design_id_fkey", "design_id", "designs", "CASCADE"),
    ("approval_steps", "approval_steps_request_id_fkey", "request_id", "approval_requests", "CASCADE"),
    ("boq_items", "boq_items_boq_id_fkey", "boq_id", "project_boq", "CASCADE"),
    ("boq_items", "boq_items_product_id_fkey", "product_id", "products", "SET NULL"),
    ("deployments", "deployments_design_id_fkey", "design_id", "designs", "CASCADE"),
    ("deployments", "deployments_version_id_fkey", "version_id", "design_versions", "SET NULL"),
    ("design_input_uploads", "design_input_uploads_design_id_fkey", "design_id", "designs", "CASCADE"),
    ("design_inputs", "design_inputs_design_id_fkey", "design_id", "designs", "CASCADE"),
    ("design_inputs", "design_inputs_upload_id_fkey", "upload_id", "design_input_uploads", "SET NULL"),
    ("design_operations", "design_operations_design_id_fkey", "design_id", "designs", "CASCADE"),
    ("design_validation_issues", "design_validation_issues_design_id_fkey", "design_id", "designs", "CASCADE"),
    ("design_validation_issues", "design_validation_issues_version_id_fkey", "version_id", "design_versions", "SET NULL"),
    ("design_versions", "design_versions_design_id_fkey", "design_id", "designs", "CASCADE"),
    ("design_versions", "design_versions_parent_version_id_fkey", "parent_version_id", "design_versions", "SET NULL"),
    ("designs", "fk_designs_current_version", "current_version_id", "design_versions", "SET NULL"),
    ("designs", "designs_project_id_fkey", "project_id", "projects", "CASCADE"),
    ("fttx_design_runs", "fttx_design_runs_design_id_fkey", "design_id", "designs", "SET NULL"),
    ("fttx_design_runs", "fttx_design_runs_design_version_id_fkey", "design_version_id", "design_versions", "SET NULL"),
    ("net_assets", "fk_net_assets_design", "design_id", "designs", "CASCADE"),
    ("net_assets", "net_assets_parent_id_fkey", "parent_id", "net_assets", "SET NULL"),
    ("net_assets", "net_assets_project_id_fkey", "project_id", "projects", "SET NULL"),
    ("net_cables", "fk_net_cables_design", "design_id", "designs", "CASCADE"),
    ("net_cables", "net_cables_dest_asset_id_fkey", "dest_asset_id", "net_assets", "SET NULL"),
    ("net_cables", "net_cables_project_id_fkey", "project_id", "projects", "SET NULL"),
    ("net_cables", "net_cables_source_asset_id_fkey", "source_asset_id", "net_assets", "SET NULL"),
    ("net_connections", "fk_net_connections_design", "design_id", "designs", "CASCADE"),
    ("net_connections", "net_connections_dest_asset_id_fkey", "dest_asset_id", "net_assets", "CASCADE"),
    ("net_connections", "net_connections_dest_port_id_fkey", "dest_port_id", "net_ports", "SET NULL"),
    ("net_connections", "net_connections_fiber_id_fkey", "fiber_id", "net_fibers", "SET NULL"),
    ("net_connections", "net_connections_source_asset_id_fkey", "source_asset_id", "net_assets", "CASCADE"),
    ("net_connections", "net_connections_source_port_id_fkey", "source_port_id", "net_ports", "SET NULL"),
    ("net_connections", "net_connections_via_cable_id_fkey", "via_cable_id", "net_cables", "SET NULL"),
    ("net_fibers", "net_fibers_cable_id_fkey", "cable_id", "net_cables", "CASCADE"),
    ("net_ports", "net_ports_asset_id_fkey", "asset_id", "net_assets", "CASCADE"),
    ("project_boq", "project_boq_design_id_fkey", "design_id", "designs", "SET NULL"),
    ("project_boq", "project_boq_project_id_fkey", "project_id", "projects", "CASCADE"),
)
REFERENCED = sorted({ref for *_, ref, _ in REFERENCES})


def _uq(table: str) -> str:
    return f"uq_{table}_tenant_id"


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Refuse to proceed over existing cross-tenant references
    found = []
    for table, name, col, ref, _ in REFERENCES:
        n = bind.execute(text(f"""
            SELECT count(*) FROM {table} s JOIN {ref} r ON r.id = s.{col} WHERE r.tenant_id <> s.tenant_id
        """)).scalar_one()
        if n:
            found.append(f"{name}: {n} row(s) of {table} reference another tenant's {ref}")
    if found:
        raise RuntimeError("0110: cross-tenant references exist; resolve them before migrating:\n  " + "\n  ".join(found))

    # 2. Composite targets
    for ref in REFERENCED:
        op.execute(f"ALTER TABLE {ref} ADD CONSTRAINT {_uq(ref)} UNIQUE (tenant_id, id)")

    # 3. Same names and ON DELETE behaviour, now tenant-scoped. NOT VALID + VALIDATE keeps the
    #    validation scan under the lighter SHARE UPDATE EXCLUSIVE lock.
    for table, name, col, ref, on_delete in REFERENCES:
        action = f"SET NULL ({col})" if on_delete == "SET NULL" else on_delete
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {name}")
        op.execute(f"""
            ALTER TABLE {table} ADD CONSTRAINT {name} FOREIGN KEY (tenant_id, {col})
            REFERENCES {ref} (tenant_id, id) ON DELETE {action} NOT VALID
        """)
        op.execute(f"ALTER TABLE {table} VALIDATE CONSTRAINT {name}")


def downgrade() -> None:
    for table, name, col, ref, on_delete in REFERENCES:
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {name}")
        op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} FOREIGN KEY ({col}) REFERENCES {ref} (id) ON DELETE {on_delete}")
    for ref in REFERENCED:
        op.execute(f"ALTER TABLE {ref} DROP CONSTRAINT {_uq(ref)}")
