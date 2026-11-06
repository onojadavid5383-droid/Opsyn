"""
Route, installed and engineering cable lengths kept apart; BOQ allowances per design.

Revision: 0116

Until now net_cables.length_m was the only length: the geodesic length of the
CURRENT geometry. As-built capture replaces geom, so after it length_m silently
became the installed length and the designed route length was lost (chunk 2.2
of docs/reports/module-restructuring; review plan §7: route length, engineering
requirement and installed measurement are distinct).

net_cables, maintained by the existing BEFORE trigger net_cables_length (now
also on design_geom / asbuilt_geom changes), all geodesic metres (geography):
  - length_m            unchanged: length of the current geometry (validation
                        keeps using it)
  - route_length_m      the designed route: design_geom once released (deploy
                        copies geom there), else geom
  - installed_length_m  the as-built geometry's length, once captured; NULL before

designs.boq_allowances (jsonb, default '{}' = no allowances): the per-design
allowance rules the BOQ adds to route length (boq_lines.py: slack per cable end
at a device type, drop service loop, aerial sag %). Default zero by decision of
the user (2026-11-06): quantities don't change until a design sets values.
project_boq.rule_params: the allowance rules a baseline was computed with.

Backfill: every cable's two new lengths, with the row audit trigger muted for
the backfill (app.audit_bulk), as bulk changes elsewhere do.
"""

from __future__ import annotations

from alembic import op

revision = "0116"
down_revision = "0115"
branch_labels = None
depends_on = None

OLD_FUNCTION = """
    CREATE OR REPLACE FUNCTION net_cables_set_length() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.length_m := round(ST_Length(NEW.geom::geography)::numeric, 2);
            RETURN NEW;
        END
        $$
"""


def upgrade() -> None:
    op.execute("ALTER TABLE net_cables ADD COLUMN route_length_m numeric(12, 2), ADD COLUMN installed_length_m numeric(12, 2)")
    op.execute("""
        CREATE OR REPLACE FUNCTION net_cables_set_length() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.length_m := round(ST_Length(NEW.geom::geography)::numeric, 2);
            NEW.route_length_m := round(ST_Length(coalesce(NEW.design_geom, NEW.geom)::geography)::numeric, 2);
            NEW.installed_length_m := CASE WHEN NEW.asbuilt_geom IS NULL THEN NULL
                                           ELSE round(ST_Length(NEW.asbuilt_geom::geography)::numeric, 2) END;
            RETURN NEW;
        END
        $$
    """)
    op.execute("DROP TRIGGER net_cables_length ON net_cables")
    op.execute("""
        CREATE TRIGGER net_cables_length BEFORE INSERT OR UPDATE OF geom, design_geom, asbuilt_geom ON net_cables
        FOR EACH ROW EXECUTE FUNCTION net_cables_set_length()
    """)
    op.execute("SELECT set_config('app.audit_bulk', 'off', true)")
    op.execute("""
        UPDATE net_cables SET
            route_length_m = round(ST_Length(coalesce(design_geom, geom)::geography)::numeric, 2),
            installed_length_m = CASE WHEN asbuilt_geom IS NULL THEN NULL
                                      ELSE round(ST_Length(asbuilt_geom::geography)::numeric, 2) END
    """)
    op.execute("SELECT set_config('app.audit_bulk', '', true)")
    op.execute("ALTER TABLE designs ADD COLUMN boq_allowances jsonb NOT NULL DEFAULT '{}'")
    op.execute("ALTER TABLE project_boq ADD COLUMN rule_params jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE project_boq DROP COLUMN rule_params")
    op.execute("ALTER TABLE designs DROP COLUMN boq_allowances")
    op.execute("DROP TRIGGER net_cables_length ON net_cables")
    op.execute(OLD_FUNCTION)
    op.execute("""
        CREATE TRIGGER net_cables_length BEFORE INSERT OR UPDATE OF geom ON net_cables
        FOR EACH ROW EXECUTE FUNCTION net_cables_set_length()
    """)
    op.execute("ALTER TABLE net_cables DROP COLUMN installed_length_m, DROP COLUMN route_length_m")
