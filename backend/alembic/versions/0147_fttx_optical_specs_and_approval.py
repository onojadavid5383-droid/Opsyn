"""Optical equipment specs per tenant, and final approval of FTTx design runs (underground plan §13.5; Phase 7).

- `fttx_optical_specs`: the tenant's confirmed optical equipment figures (OLT launch power, budget class, fibre
  attenuation, splice / connector loss, engineering margin, splitter losses). At most one active row per tenant.
  A run traced with them is final; without them, preliminary (test plan P7-E03). Typed columns with CHECK limits;
  RLS enabled and FORCED (0107 policy).
- `fttx_design_runs` gains its approval: status (none | approved | rejected), who and when, the note, the hash of
  the validation summary the decision was made on, and a version that every decision bumps (a stale version is
  refused, P7-S01).
- Permission `fttx_designer.approve`.

Revision ID: 0147
Revises: 0146
"""
from alembic import op

revision = "0147"
down_revision = "0146"
branch_labels = None
depends_on = None

# Frozen at this revision (engine/config.py OPTICAL_BUDGET_DB keys)
BUDGET_CLASSES = ("B+", "C+", "D")

TENANT_POLICY = """
    CREATE POLICY tenant_isolation ON {t}
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
"""


def upgrade():
    classes = ", ".join(f"'{c}'" for c in BUDGET_CLASSES)
    op.execute(f"""
        CREATE TABLE fttx_optical_specs (
            id                        uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id                 uuid          NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            code                      varchar(40)   NOT NULL,
            name                      varchar(200)  NOT NULL,
            olt_launch_power_dbm      numeric(5, 2) NOT NULL CHECK (olt_launch_power_dbm BETWEEN -10 AND 15),
            optical_budget_class      varchar(4)    NOT NULL CHECK (optical_budget_class IN ({classes})),
            atten_1310_db_per_km      numeric(5, 3) NOT NULL CHECK (atten_1310_db_per_km BETWEEN 0.1 AND 1.5),
            atten_1490_db_per_km      numeric(5, 3) NOT NULL CHECK (atten_1490_db_per_km BETWEEN 0.1 AND 1.5),
            splice_loss_db            numeric(4, 3) NOT NULL CHECK (splice_loss_db BETWEEN 0 AND 1),
            connector_loss_db         numeric(4, 3) NOT NULL CHECK (connector_loss_db BETWEEN 0 AND 2),
            engineering_margin_db     numeric(4, 2) NOT NULL CHECK (engineering_margin_db BETWEEN 0 AND 10),
            splitter_1x2_db           numeric(4, 2) NOT NULL CHECK (splitter_1x2_db BETWEEN 0 AND 10),
            splitter_1x8_db           numeric(4, 2) NOT NULL CHECK (splitter_1x8_db BETWEEN 0 AND 25),
            splitter_1x9_cascade_db   numeric(4, 2) NOT NULL CHECK (splitter_1x9_cascade_db BETWEEN 0 AND 10),
            splitter_1x9_local_db     numeric(4, 2) NOT NULL CHECK (splitter_1x9_local_db BETWEEN 0 AND 25),
            is_active                 boolean       NOT NULL DEFAULT true,
            created_by                uuid          REFERENCES users(id) ON DELETE SET NULL,
            created_at                timestamptz   NOT NULL DEFAULT now(),
            updated_at                timestamptz   NOT NULL DEFAULT now(),
            CONSTRAINT uq_fttx_optical_specs_code UNIQUE (tenant_id, code)
        )
    """)
    op.execute("CREATE UNIQUE INDEX uq_fttx_optical_specs_one_active ON fttx_optical_specs (tenant_id) WHERE is_active")
    op.execute("ALTER TABLE fttx_optical_specs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE fttx_optical_specs FORCE ROW LEVEL SECURITY")
    op.execute(TENANT_POLICY.format(t="fttx_optical_specs"))

    op.execute("""
        ALTER TABLE fttx_design_runs
            ADD COLUMN approval_status  varchar(10) NOT NULL DEFAULT 'none'
                CHECK (approval_status IN ('none', 'approved', 'rejected')),
            ADD COLUMN approved_by      uuid REFERENCES users(id) ON DELETE SET NULL,
            ADD COLUMN approved_at      timestamptz,
            ADD COLUMN approval_note    text,
            ADD COLUMN approval_hash    varchar(64),
            ADD COLUMN approval_version integer NOT NULL DEFAULT 1
    """)
    op.execute("""
        INSERT INTO feature_permissions (feature_key, feature_label, module, description) VALUES
        ('fttx_designer.approve', 'Approve FTTx Designer Runs', 'fttx_designer',
         'Approve or reject completed FTTx design runs after final validation (not your own runs)')
        ON CONFLICT (feature_key) DO NOTHING
    """)


def downgrade():
    op.execute("DELETE FROM feature_permissions WHERE feature_key = 'fttx_designer.approve'")
    op.execute("""
        ALTER TABLE fttx_design_runs
            DROP COLUMN approval_version, DROP COLUMN approval_hash, DROP COLUMN approval_note,
            DROP COLUMN approved_at, DROP COLUMN approved_by, DROP COLUMN approval_status
    """)
    op.execute("DROP TABLE IF EXISTS fttx_optical_specs")
