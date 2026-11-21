"""Inspections and defects on construction packages (chunk 4.3, DC-38, DC-39).

- field_inspections: an inspection of the package (kind, e.g. FINAL), PASS or FAIL, by whom and when. DC-38: acceptance
  needs a passed FINAL inspection with complete evidence, recorded by someone other than the person accepting.
- field_defects: a defect on the package or on one of its devices/cables, BLOCKING or MINOR, OPEN -> FIXED -> VERIFIED, or
  WAIVED with a reason; every step keeps who and when. DC-39: a fix carries a note and complete evidence and is verified
  by someone other than the fixer; an open or fixed-but-unverified BLOCKING defect blocks acceptance.
- field_evidence (0124) gains optional links to an inspection or a defect, and may target the package itself
  (target_kind 'package', target_id = the package id), so inspections and fixes use the same hash-verified evidence.

Additive: new tables, two nullable columns and a widened check; no backfill. Downgrade removes package-level evidence
rows first (they can't exist under 0124's check), then the columns and tables.
"""
from alembic import op

revision = "0129"
down_revision = "0128"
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
        CREATE TABLE field_inspections (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            deployment_id uuid NOT NULL,
            design_id uuid NOT NULL,
            kind varchar(40) NOT NULL CHECK (kind ~ '^[A-Z][A-Z0-9_]{1,39}$'),
            result varchar(4) NOT NULL CHECK (result IN ('PASS', 'FAIL')),
            note text,
            inspected_by uuid REFERENCES users(id) ON DELETE SET NULL,
            inspected_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            CONSTRAINT uq_field_inspections_tenant UNIQUE (tenant_id, id),
            CONSTRAINT field_inspection_note_check CHECK (result = 'PASS' OR note IS NOT NULL),
            CONSTRAINT field_inspection_package_fkey FOREIGN KEY (tenant_id, deployment_id)
                REFERENCES deployments(tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT field_inspection_design_fkey FOREIGN KEY (tenant_id, design_id)
                REFERENCES designs(tenant_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_field_inspections_package ON field_inspections (deployment_id, kind, inspected_at DESC)")
    op.execute("""
        CREATE TABLE field_defects (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            deployment_id uuid NOT NULL,
            design_id uuid NOT NULL,
            target_kind varchar(10) NOT NULL DEFAULT 'package' CHECK (target_kind IN ('package', 'asset', 'cable')),
            target_id uuid,
            severity varchar(10) NOT NULL CHECK (severity IN ('BLOCKING', 'MINOR')),
            description text NOT NULL CHECK (length(btrim(description)) > 0),
            status varchar(10) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'FIXED', 'VERIFIED', 'WAIVED')),
            raised_by uuid REFERENCES users(id) ON DELETE SET NULL,
            raised_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            fix_note text, fixed_by uuid REFERENCES users(id) ON DELETE SET NULL, fixed_at timestamptz,
            verified_by uuid REFERENCES users(id) ON DELETE SET NULL, verified_at timestamptz,
            waive_reason text, waived_by uuid REFERENCES users(id) ON DELETE SET NULL, waived_at timestamptz,
            CONSTRAINT uq_field_defects_tenant UNIQUE (tenant_id, id),
            CONSTRAINT field_defect_target_check CHECK ((target_kind = 'package') = (target_id IS NULL)),
            CONSTRAINT field_defect_fixed_check CHECK (status NOT IN ('FIXED', 'VERIFIED') OR (fixed_at IS NOT NULL AND fix_note IS NOT NULL)),
            CONSTRAINT field_defect_verified_check CHECK ((status = 'VERIFIED') = (verified_at IS NOT NULL)),
            CONSTRAINT field_defect_waived_check CHECK ((status = 'WAIVED') = (waived_at IS NOT NULL AND waive_reason IS NOT NULL)),
            CONSTRAINT field_defect_package_fkey FOREIGN KEY (tenant_id, deployment_id)
                REFERENCES deployments(tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT field_defect_design_fkey FOREIGN KEY (tenant_id, design_id)
                REFERENCES designs(tenant_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_field_defects_package ON field_defects (deployment_id, status)")
    for t in ("field_inspections", "field_defects"):
        for statement in RLS:                              # one statement per call (asyncpg prepared statements)
            op.execute(statement.format(t=t))

    op.execute("ALTER TABLE field_evidence ADD COLUMN inspection_id uuid, ADD COLUMN defect_id uuid")
    op.execute("""
        ALTER TABLE field_evidence
            ADD CONSTRAINT field_evidence_inspection_fkey FOREIGN KEY (tenant_id, inspection_id)
                REFERENCES field_inspections(tenant_id, id) ON DELETE SET NULL (inspection_id),
            ADD CONSTRAINT field_evidence_defect_fkey FOREIGN KEY (tenant_id, defect_id)
                REFERENCES field_defects(tenant_id, id) ON DELETE SET NULL (defect_id)
    """)
    op.execute("ALTER TABLE field_evidence DROP CONSTRAINT field_evidence_target_kind_check")
    op.execute("""ALTER TABLE field_evidence ADD CONSTRAINT field_evidence_target_kind_check
        CHECK (target_kind IN ('asset', 'cable', 'package'))""")
    op.execute("CREATE INDEX ix_field_evidence_inspection ON field_evidence (inspection_id) WHERE inspection_id IS NOT NULL")
    op.execute("CREATE INDEX ix_field_evidence_defect ON field_evidence (defect_id) WHERE defect_id IS NOT NULL")


def downgrade() -> None:
    op.execute("DELETE FROM field_evidence WHERE target_kind = 'package'")
    op.execute("DROP INDEX ix_field_evidence_defect")
    op.execute("DROP INDEX ix_field_evidence_inspection")
    op.execute("ALTER TABLE field_evidence DROP CONSTRAINT field_evidence_target_kind_check")
    op.execute("ALTER TABLE field_evidence ADD CONSTRAINT field_evidence_target_kind_check CHECK (target_kind IN ('asset', 'cable'))")
    op.execute("ALTER TABLE field_evidence DROP CONSTRAINT field_evidence_defect_fkey, DROP CONSTRAINT field_evidence_inspection_fkey")
    op.execute("ALTER TABLE field_evidence DROP COLUMN defect_id, DROP COLUMN inspection_id")
    op.execute("DROP TABLE field_defects")
    op.execute("DROP TABLE field_inspections")
