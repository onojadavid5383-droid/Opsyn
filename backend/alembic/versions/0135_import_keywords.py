"""Import keywords per tenant, and handhole / manhole import layers (chunk C.7, DC-32).

- `design_import_keywords`: one row per tenant and structure layer (pole, handhole, manhole). It names the attribute
  to read, the keywords meaning NEW (to be built and bought) and EXISTING (already in the live network: reused, not
  bought), and the attribute holding an existing structure's asset code. Each tenant manages its own rows from the
  frontend, like the product catalogue (DC-20). No keywords for homepasses (user, 2026-11-18).
- `design_inputs` and `design_input_uploads` accept the layers 'handhole' and 'manhole'.
Forced RLS with the tenant policy. Follows if_collection_0003 (slot agreed with the field-collection workstream).
Downgrade refuses while any keyword row or handhole / manhole input exists.
"""
from alembic import op

revision = "0135"
down_revision = "if_collection_0003"
branch_labels = None
depends_on = None

RLS = (
    "ALTER TABLE {t} ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE {t} FORCE ROW LEVEL SECURITY",
    """CREATE POLICY tenant_isolation ON {t}
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)""",
)
OLD_LAYERS = ("road", "homepass", "pole", "building", "pickup", "existing_structure")
NEW_LAYERS = OLD_LAYERS + ("handhole", "manhole")
KEYWORD_LAYERS = ("pole", "handhole", "manhole")


def _in(values) -> str:
    return "(" + ", ".join(f"'{v}'" for v in values) + ")"


def _layer_checks(layers) -> None:
    for table in ("design_inputs", "design_input_uploads"):
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {table}_layer_key_check")
        op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {table}_layer_key_check CHECK (layer_key IN {_in(layers)})")


def upgrade() -> None:
    _layer_checks(NEW_LAYERS)
    op.execute(f"""
        CREATE TABLE design_import_keywords (
            id                 uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id          uuid          NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            layer_key          varchar(20)   NOT NULL CHECK (layer_key IN {_in(KEYWORD_LAYERS)}),
            attribute          varchar(80)   NOT NULL CHECK (length(btrim(attribute)) > 0),
            new_keywords       text[]        NOT NULL DEFAULT '{{}}',
            existing_keywords  text[]        NOT NULL DEFAULT '{{}}',
            code_attribute     varchar(80)   NOT NULL CHECK (length(btrim(code_attribute)) > 0),
            updated_by         uuid          REFERENCES users(id) ON DELETE SET NULL,
            updated_at         timestamptz   NOT NULL DEFAULT clock_timestamp(),
            CONSTRAINT uq_design_import_keywords_layer UNIQUE (tenant_id, layer_key),
            CONSTRAINT design_import_keywords_some CHECK (cardinality(new_keywords) + cardinality(existing_keywords) > 0)
        )
    """)
    for stmt in RLS:
        op.execute(stmt.format(t="design_import_keywords"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.exec_driver_sql("SELECT count(*) FROM design_import_keywords").scalar()
    inputs = bind.exec_driver_sql(
        "SELECT (SELECT count(*) FROM design_inputs WHERE layer_key IN ('handhole', 'manhole'))"
        " + (SELECT count(*) FROM design_input_uploads WHERE layer_key IN ('handhole', 'manhole'))").scalar()
    if rows or inputs:
        raise RuntimeError(f"{rows} import keyword settings and {inputs} handhole/manhole inputs or uploads exist; "
                           "below 0135 they can't be kept. Nothing is deleted to make that fit")
    op.execute("DROP TABLE design_import_keywords")
    _layer_checks(OLD_LAYERS)
