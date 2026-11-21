"""As-built acceptance (chunk 3.5): revision B frozen, the as-built child BOQ, then handover.

  deployments.status            IN_PROGRESS -> ACCEPTED -> PROMOTED (acceptance before handover)
  deployments.asbuilt_version_id  revision B: the design as built, frozen at acceptance (revision A, approved, untouched)
  deployments.accepted_by/at    who accepted, when
  project_boq.as_built_deployment_id  the as-built child BOQ (DC-17, DC-22) names the package it closes
  asbuilt.accept                the permission to accept; existing holders of deployment.update get it too (as 0124 did
                                for deployment.verify), so nobody's work stops on upgrade

Existing deployments: IN_PROGRESS stay so (they now need acceptance before handover); PROMOTED ones predate acceptance and
keep no revision B link (nothing is invented).

Revision ID: 0125
Revises: 0124
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0125"
down_revision = "0124"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE deployments DROP CONSTRAINT deployments_status_check")
    op.execute("ALTER TABLE deployments ADD CONSTRAINT deployments_status_check CHECK (status IN ('IN_PROGRESS', 'ACCEPTED', 'PROMOTED'))")
    op.execute("""
        ALTER TABLE deployments
            ADD COLUMN asbuilt_version_id uuid,
            ADD COLUMN accepted_by uuid REFERENCES users(id) ON DELETE SET NULL,
            ADD COLUMN accepted_at timestamptz,
            ADD CONSTRAINT deployments_asbuilt_version_fkey FOREIGN KEY (tenant_id, asbuilt_version_id)
                REFERENCES design_versions (tenant_id, id) ON DELETE RESTRICT,
            ADD CONSTRAINT deployments_accepted_check CHECK ((status = 'IN_PROGRESS') OR (accepted_at IS NOT NULL) OR (status = 'PROMOTED'))
    """)
    # one package of a design open (being built, or accepted and awaiting handover) at a time
    op.execute("DROP INDEX uq_deployments_open")
    op.execute("CREATE UNIQUE INDEX uq_deployments_open ON deployments (design_id) WHERE status IN ('IN_PROGRESS', 'ACCEPTED')")
    op.execute("""
        ALTER TABLE project_boq ADD COLUMN as_built_deployment_id uuid,
            ADD CONSTRAINT project_boq_as_built_fkey FOREIGN KEY (tenant_id, as_built_deployment_id)
                REFERENCES deployments (tenant_id, id) ON DELETE RESTRICT
    """)
    conn = op.get_bind()
    conn.execute(sa.text("""
        INSERT INTO feature_permissions (feature_key, feature_label, module, description)
        VALUES ('asbuilt.accept', 'Accept as-built', 'deployment',
                'Accept a verified construction package as built: freezes the as-built revision and raises the as-built BOQ')
        ON CONFLICT (feature_key) DO NOTHING
    """))
    conn.execute(sa.text("""
        INSERT INTO role_feature_overrides (tenant_id, role_id, feature_key, is_granted)
        SELECT tenant_id, role_id, 'asbuilt.accept', is_granted FROM role_feature_overrides
        WHERE feature_key = 'deployment.update' AND is_granted
        ON CONFLICT DO NOTHING
    """))
    conn.execute(sa.text("""
        INSERT INTO department_feature_grants (tenant_id, department_id, feature_key, min_role_level)
        SELECT tenant_id, department_id, 'asbuilt.accept', min_role_level FROM department_feature_grants
        WHERE feature_key = 'deployment.update'
        ON CONFLICT DO NOTHING
    """))


def downgrade() -> None:
    op.execute("DELETE FROM role_feature_overrides WHERE feature_key = 'asbuilt.accept'")
    op.execute("DELETE FROM department_feature_grants WHERE feature_key = 'asbuilt.accept'")
    op.execute("DELETE FROM feature_permissions WHERE feature_key = 'asbuilt.accept'")
    op.execute("ALTER TABLE project_boq DROP CONSTRAINT project_boq_as_built_fkey, DROP COLUMN as_built_deployment_id")
    op.execute("DROP INDEX uq_deployments_open")
    op.execute("CREATE UNIQUE INDEX uq_deployments_open ON deployments (design_id) WHERE status = 'IN_PROGRESS'")
    op.execute("UPDATE deployments SET status = 'IN_PROGRESS' WHERE status = 'ACCEPTED'")
    op.execute("""
        ALTER TABLE deployments DROP CONSTRAINT deployments_accepted_check, DROP CONSTRAINT deployments_asbuilt_version_fkey,
            DROP COLUMN accepted_at, DROP COLUMN accepted_by, DROP COLUMN asbuilt_version_id
    """)
    op.execute("ALTER TABLE deployments DROP CONSTRAINT deployments_status_check")
    op.execute("ALTER TABLE deployments ADD CONSTRAINT deployments_status_check CHECK (status IN ('IN_PROGRESS', 'PROMOTED'))")
