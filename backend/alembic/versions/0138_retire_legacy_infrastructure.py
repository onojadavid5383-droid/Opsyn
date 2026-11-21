"""Retire the legacy infrastructure_* records (chunk 6.2, DC-3: retire, user 2026-11-18).

The live network (net_assets / net_cables / net_ports) is the one record of the network. The legacy registry becomes
read-only history:

- `infra_legacy_provenance`: one row per legacy record (site, node, route, port, subscriber, monitoring config, alert
  rule) saying what became of it. A site or node whose name is exactly the asset code of ONE live asset of the same
  tenant is recorded as `code` with that asset; otherwise `none` (no match) or `ambiguous` (several). Nothing is
  guessed and no live record is created or changed. Forced RLS with the tenant policy.
- `infra_legacy_read_only()`: a trigger refusing INSERT / UPDATE / DELETE on those seven tables, and INSERT on
  infra_capacity_alerts (open alerts may still be resolved). Referential actions (tenant deletion cascading, a user
  or region SET NULL) run at trigger depth > 1 and still go through.

Monitoring on the live network belongs to the virtual cabinet plan, section 5 (user, 2026-11-19).
Downgrade drops the guard and the provenance record; the legacy rows themselves are never touched.
"""
from alembic import op

revision = "0138"
down_revision = "0137"
branch_labels = None
depends_on = None

GUARDED = ("infrastructure_sites", "infrastructure_nodes", "infrastructure_routes", "infra_ports",
           "infra_subscribers", "infra_monitoring_config", "infra_alert_rules")
POLICY = "tenant_id = (NULLIF(current_setting('app.tenant_id', true), ''))::uuid"

# legacy table -> (label expression, matchable by name)
SOURCES = {
    "infrastructure_sites":    ("l.name", True),
    "infrastructure_nodes":    ("l.name", True),
    "infrastructure_routes":   ("coalesce(l.cable_type, 'route')", False),
    "infra_ports":             ("l.port_number", False),
    "infra_subscribers":       ("l.customer_id", False),
    "infra_monitoring_config": ("l.entity_type || ' ' || l.entity_id::text", False),
    "infra_alert_rules":       ("l.name", False),
}


def provenance_sql(table: str) -> str:
    """INSERT the provenance rows of one legacy table (idempotent). Also used by the integration test."""
    label, matchable = SOURCES[table]
    if not matchable:
        return f"""
            INSERT INTO infra_legacy_provenance (tenant_id, legacy_table, legacy_id, legacy_label, match)
            SELECT l.tenant_id, '{table}', l.id, {label}, 'none' FROM {table} l
            ON CONFLICT (legacy_table, legacy_id) DO NOTHING
        """
    return f"""
        INSERT INTO infra_legacy_provenance (tenant_id, legacy_table, legacy_id, legacy_label, match, live_asset_id)
        SELECT l.tenant_id, '{table}', l.id, {label},
               CASE count(a.id) WHEN 0 THEN 'none' WHEN 1 THEN 'code' ELSE 'ambiguous' END,
               CASE WHEN count(a.id) = 1 THEN (array_agg(a.id))[1] END
        FROM {table} l
        LEFT JOIN net_assets a ON a.tenant_id = l.tenant_id AND a.asset_code = l.name
                              AND a.design_id IS NULL AND a.deleted_at IS NULL
        GROUP BY l.tenant_id, l.id, l.name
        ON CONFLICT (legacy_table, legacy_id) DO NOTHING
    """


def upgrade():
    op.execute(f"""
        CREATE TABLE infra_legacy_provenance (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            legacy_table varchar(40) NOT NULL CHECK (legacy_table IN ({", ".join(f"'{t}'" for t in GUARDED)})),
            legacy_id uuid NOT NULL,
            legacy_label text,
            match varchar(10) NOT NULL CHECK (match IN ('code', 'none', 'ambiguous')),
            live_asset_id uuid REFERENCES net_assets(id) ON DELETE SET NULL,
            recorded_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (legacy_table, legacy_id),
            CHECK (match = 'code' OR live_asset_id IS NULL)
        )
    """)
    op.execute("CREATE INDEX ix_infra_legacy_provenance_tenant ON infra_legacy_provenance (tenant_id, legacy_table)")
    op.execute("ALTER TABLE infra_legacy_provenance ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE infra_legacy_provenance FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY tenant_isolation ON infra_legacy_provenance USING ({POLICY}) WITH CHECK ({POLICY})")
    for table in GUARDED:
        op.execute(provenance_sql(table))

    op.execute("""
        CREATE FUNCTION infra_legacy_read_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF pg_trigger_depth() > 1 THEN          -- a referential action: tenant deletion, a user / region SET NULL
                RETURN CASE TG_OP WHEN 'DELETE' THEN OLD ELSE NEW END;
            END IF;
            RAISE EXCEPTION 'The legacy infrastructure records are retired: % on % is refused. Use the live network.',
                TG_OP, TG_TABLE_NAME USING ERRCODE = 'P0410';
        END $$
    """)
    for table in GUARDED:
        op.execute(f"CREATE TRIGGER infra_legacy_read_only BEFORE INSERT OR UPDATE OR DELETE ON {table} "
                   f"FOR EACH ROW EXECUTE FUNCTION infra_legacy_read_only()")
    op.execute("CREATE TRIGGER infra_legacy_read_only BEFORE INSERT ON infra_capacity_alerts "
               "FOR EACH ROW EXECUTE FUNCTION infra_legacy_read_only()")


def downgrade():
    for table in (*GUARDED, "infra_capacity_alerts"):
        op.execute(f"DROP TRIGGER IF EXISTS infra_legacy_read_only ON {table}")
    op.execute("DROP FUNCTION IF EXISTS infra_legacy_read_only()")
    op.execute("DROP TABLE IF EXISTS infra_legacy_provenance")
