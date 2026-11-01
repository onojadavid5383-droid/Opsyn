"""Register dedicated export permissions.

Revision ID: 0105
Revises: 0104
"""
from alembic import op
import sqlalchemy as sa

revision = "0105"
down_revision = "0104"
branch_labels = None
depends_on = None

PERMISSIONS = [
    ("customers.export", "Export Customers", "customers", "Export tenant customer records"),
    ("customers.export_pii", "Export Customer PII", "customers", "Export unmasked customer contact data"),
    ("audit.export", "Export Audit Logs", "audit", "Export tenant audit records"),
    ("staff.export", "Export Staff Reports", "staff", "Export staff report records"),
    ("forms.export", "Export Form Submissions", "forms", "Export tenant form submissions"),
    ("infrastructure.export", "Export Infrastructure Files", "infrastructure", "Download upload templates and error reports"),
]


def upgrade() -> None:
    conn = op.get_bind()
    for key, label, module, description in PERMISSIONS:
        conn.execute(sa.text("""
            INSERT INTO feature_permissions (feature_key, feature_label, module, description)
            VALUES (:key, :label, :module, :description)
            ON CONFLICT (feature_key) DO NOTHING
        """), {"key": key, "label": label, "module": module, "description": description})
    # Build order/filter indexes without blocking writes on populated tables.
    with op.get_context().autocommit_block():
        op.create_index("ix_customers_export_tenant_order", "customers",
                        ["tenant_id", "is_deleted", "created_at", "id"],
                        postgresql_concurrently=True)
        op.create_index("ix_audit_export_tenant_order", "audit_logs",
                        ["tenant_id", "created_at", "id"], postgresql_concurrently=True)
        op.create_index("ix_staff_profiles_export_order", "staff_profiles",
                        ["tenant_id", "created_at", "id"], postgresql_concurrently=True)
        op.create_index("ix_form_submissions_export_order", "form_submissions",
                        ["tenant_id", "schema_id", "is_deleted", "submitted_at", "id"],
                        postgresql_concurrently=True)
        op.create_index("ix_infra_staging_export_order", "infrastructure_upload_staging",
                        ["session_id", "is_valid", "row_number"], postgresql_concurrently=True)


def downgrade() -> None:
    conn = op.get_bind()
    for key, *_ in PERMISSIONS:
        conn.execute(sa.text("DELETE FROM department_feature_grants WHERE feature_key=:key"), {"key": key})
        conn.execute(sa.text("DELETE FROM role_feature_overrides WHERE feature_key=:key"), {"key": key})
        conn.execute(sa.text("DELETE FROM feature_permissions WHERE feature_key=:key"), {"key": key})
    with op.get_context().autocommit_block():
        for name, table in [
            ("ix_infra_staging_export_order", "infrastructure_upload_staging"),
            ("ix_form_submissions_export_order", "form_submissions"),
            ("ix_staff_profiles_export_order", "staff_profiles"),
            ("ix_audit_export_tenant_order", "audit_logs"),
            ("ix_customers_export_tenant_order", "customers"),
        ]:
            op.drop_index(name, table_name=table, postgresql_concurrently=True)
