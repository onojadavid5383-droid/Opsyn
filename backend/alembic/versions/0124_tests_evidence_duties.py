"""Tests, evidence and separation of duties (chunk 3.4, DC-10).

  net_assets / net_cables  installed_by, installed_at, verified_by, verified_at, verify_override_reason
                           (who did each step; an admin verifying their own installation must give a reason)
  field_tests              a test of a package item: kind (OPTICAL_POWER, OTDR, ...), PASS / FAIL, the reading, who, when
  field_evidence           a photo or file for an item (optionally for one test): declared size and SHA-256; it counts
                           only when COMPLETE -- the uploaded bytes matched the declaration (never a pending placeholder)
  field_evidence_content   the bytes (kept apart so listings stay light; DC-35: in the database for now, capped)
  deployment.verify        a permission separate from deployment.update. Existing holders of deployment.update are given
                           it too, so nobody's work stops on upgrade; the admin can then take it from installers.
                           Whoever installed an item can never verify it (admins only with a recorded reason).

Tenant isolation: tenant_id + the 0107-shape FORCEd policy on the three tables; tenant-safe FKs.

Revision ID: 0124
Revises: 0123
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0124"
down_revision = "0123"
branch_labels = None
depends_on = None

TABLES = ("field_tests", "field_evidence", "field_evidence_content")


def _rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY tenant_isolation ON {table}
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    """)


def upgrade() -> None:
    for t in ("net_assets", "net_cables"):
        op.execute(f"""
            ALTER TABLE {t}
                ADD COLUMN installed_by uuid REFERENCES users(id) ON DELETE SET NULL,
                ADD COLUMN installed_at timestamptz,
                ADD COLUMN verified_by uuid REFERENCES users(id) ON DELETE SET NULL,
                ADD COLUMN verified_at timestamptz,
                ADD COLUMN verify_override_reason text
        """)
    op.execute("""
        CREATE TABLE field_tests (
            id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id      uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            deployment_id  uuid NOT NULL,
            design_id      uuid NOT NULL,
            target_kind    varchar(10) NOT NULL CHECK (target_kind IN ('asset', 'cable')),
            target_id      uuid NOT NULL,
            test_kind      varchar(40) NOT NULL,
            result         varchar(4) NOT NULL CHECK (result IN ('PASS', 'FAIL')),
            reading        jsonb NOT NULL DEFAULT '{}',
            note           text,
            tested_by      uuid REFERENCES users(id) ON DELETE SET NULL,
            tested_at      timestamptz NOT NULL DEFAULT clock_timestamp(),
            CONSTRAINT uq_field_tests_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT field_tests_deployment_fkey FOREIGN KEY (tenant_id, deployment_id) REFERENCES deployments (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT field_tests_design_fkey FOREIGN KEY (tenant_id, design_id) REFERENCES designs (tenant_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_field_tests_target ON field_tests (target_id, test_kind)")
    op.execute("""
        CREATE TABLE field_evidence (
            id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id      uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            deployment_id  uuid NOT NULL,
            design_id      uuid NOT NULL,
            target_kind    varchar(10) NOT NULL CHECK (target_kind IN ('asset', 'cable')),
            target_id      uuid NOT NULL,
            test_id        uuid,
            filename       varchar(200) NOT NULL,
            content_type   varchar(100) NOT NULL,
            size_bytes     bigint NOT NULL CHECK (size_bytes > 0),
            sha256         char(64) NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
            status         varchar(10) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'COMPLETE')),
            uploaded_by    uuid REFERENCES users(id) ON DELETE SET NULL,
            created_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
            completed_at   timestamptz,
            CONSTRAINT uq_field_evidence_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT field_evidence_deployment_fkey FOREIGN KEY (tenant_id, deployment_id) REFERENCES deployments (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT field_evidence_design_fkey FOREIGN KEY (tenant_id, design_id) REFERENCES designs (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT field_evidence_test_fkey FOREIGN KEY (tenant_id, test_id) REFERENCES field_tests (tenant_id, id) ON DELETE SET NULL (test_id),
            CONSTRAINT field_evidence_complete_check CHECK ((status = 'COMPLETE') = (completed_at IS NOT NULL))
        )
    """)
    op.execute("CREATE INDEX ix_field_evidence_target ON field_evidence (target_id)")
    op.execute("""
        CREATE TABLE field_evidence_content (
            evidence_id    uuid PRIMARY KEY,
            tenant_id      uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            data           bytea NOT NULL,
            CONSTRAINT field_evidence_content_fkey FOREIGN KEY (tenant_id, evidence_id) REFERENCES field_evidence (tenant_id, id) ON DELETE CASCADE
        )
    """)
    for t in TABLES:
        _rls(t)
    conn = op.get_bind()
    conn.execute(sa.text("""
        INSERT INTO feature_permissions (feature_key, feature_label, module, description)
        VALUES ('deployment.verify', 'Verify installed work', 'deployment',
                'Verify (accept) installed devices and cables. Whoever installed an item cannot verify it.')
        ON CONFLICT (feature_key) DO NOTHING
    """))
    # Nobody's work stops on upgrade: whoever may update a deployment today may also verify, until the admin separates them
    conn.execute(sa.text("""
        INSERT INTO role_feature_overrides (tenant_id, role_id, feature_key, is_granted)
        SELECT tenant_id, role_id, 'deployment.verify', is_granted FROM role_feature_overrides
        WHERE feature_key = 'deployment.update' AND is_granted
        ON CONFLICT DO NOTHING
    """))
    conn.execute(sa.text("""
        INSERT INTO department_feature_grants (tenant_id, department_id, feature_key, min_role_level)
        SELECT tenant_id, department_id, 'deployment.verify', min_role_level FROM department_feature_grants
        WHERE feature_key = 'deployment.update'
        ON CONFLICT DO NOTHING
    """))


def downgrade() -> None:
    op.execute("DELETE FROM role_feature_overrides WHERE feature_key = 'deployment.verify'")
    op.execute("DELETE FROM department_feature_grants WHERE feature_key = 'deployment.verify'")
    op.execute("DELETE FROM feature_permissions WHERE feature_key = 'deployment.verify'")
    for t in reversed(TABLES):
        op.execute(f"DROP TABLE {t}")
    for t in ("net_assets", "net_cables"):
        op.execute(f"""
            ALTER TABLE {t} DROP COLUMN verify_override_reason, DROP COLUMN verified_at, DROP COLUMN verified_by,
                            DROP COLUMN installed_at, DROP COLUMN installed_by
        """)
