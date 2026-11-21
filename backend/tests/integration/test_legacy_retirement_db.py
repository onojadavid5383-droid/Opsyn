# ============================================================
# OPSYN — tests/integration/test_legacy_retirement_db.py   (chunk 6.2, DC-3: retire, user 2026-11-18)
# The legacy infrastructure registry is read-only history; the live network is the one record:
#   - the database refuses INSERT / UPDATE / DELETE on the seven legacy tables, whoever connects (even the owner),
#     and INSERT on infra_capacity_alerts; an open legacy alert can still be resolved
#   - referential actions still go through: deleting a tenant removes its legacy rows; a user's deletion clears
#     created_by
#   - provenance (migration 0138): a site / node whose name is exactly ONE live asset code of the same tenant is
#     recorded as `code` with that asset; a design copy, another tenant's asset, or no asset is `none`
#   - the live figures (network/live_metrics.py) count live devices, not places, chambers, design copies, deleted or
#     planned assets; port utilisation is allocated serving ports / serving ports; per tenant
#   - the retired Celery tasks do nothing
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
import pathlib
import types
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.network import fibre_paths as fp
from app.modules.network import live_metrics as lm
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T, TB = ref.TENANT_A, ref.TENANT_B
TX = uuid.UUID("00000000-0000-0000-0000-0000000006e2")          # a tenant created and deleted here
TAG = uuid.uuid4().hex[:5].upper()
S: dict = {}

# the migration's own SQL (the local alembic/ folder shadows the package, so it is run without its `op` import)
_M = pathlib.Path(__file__).parents[2] / "alembic" / "versions" / "0138_retire_legacy_infrastructure.py"
m0138 = types.SimpleNamespace()
exec(compile(_M.read_text(encoding="utf-8").replace("from alembic import op", ""), str(_M), "exec"), m0138.__dict__)
GUARDED = m0138.GUARDED


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def db():
    engine = create_async_engine(DB_URL)
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        try:
            yield session
        finally:
            await session.close()
            await trans.rollback()
    await engine.dispose()


async def refused(sql: str, params: dict | None = None) -> str:
    with pytest.raises(DBAPIError) as exc:
        async with S["db"].begin_nested():
            await S["db"].execute(text(sql), params or {})
    assert "legacy infrastructure records are retired" in str(exc.value), exc.value
    return str(exc.value)


async def asset(db, tid, code, ty, status="ACTIVE", design_id=None):
    return (await db.execute(text("""
        INSERT INTO net_assets (tenant_id, asset_code, asset_type, geom, lifecycle_status, creation_method, design_id)
        VALUES (:t, :c, :ty, ST_SetSRID(ST_MakePoint(:x, :y), 4326), :s, 'MANUAL', :d) RETURNING id
    """), {"t": tid, "c": code, "ty": ty, "s": status, "d": design_id,
           "x": ref.X0 + 0.03 + len(S.get("made", [])) * 0.0002, "y": ref.Y0 + 0.03})).scalar_one()


async def seed_legacy(db, tid, site_name, node_name):
    """Legacy rows as they stood before 0138 (the guard is lifted inside this rolled-back transaction only)."""
    for t in (*GUARDED, "infra_capacity_alerts"):
        await db.execute(text(f"ALTER TABLE {t} DISABLE TRIGGER infra_legacy_read_only"))
    ids = {}
    ids["site"] = (await db.execute(text("INSERT INTO infrastructure_sites (tenant_id, name, site_type, created_by) "
                                         "VALUES (:t, :n, 'POP', :u) RETURNING id"),
                                    {"t": tid, "n": site_name, "u": S.get("user")})).scalar_one()
    ids["node"] = (await db.execute(text("INSERT INTO infrastructure_nodes (tenant_id, site_id, name, node_type) "
                                         "VALUES (:t, :s, :n, 'OLT') RETURNING id"),
                                    {"t": tid, "s": ids["site"], "n": node_name})).scalar_one()
    ids["node2"] = (await db.execute(text("INSERT INTO infrastructure_nodes (tenant_id, name, node_type) "
                                          "VALUES (:t, :n, 'SWITCH') RETURNING id"),
                                     {"t": tid, "n": f"SW-{TAG}"})).scalar_one()
    ids["route"] = (await db.execute(text("INSERT INTO infrastructure_routes (tenant_id, from_node_id, to_node_id) "
                                          "VALUES (:t, :a, :b) RETURNING id"),
                                     {"t": tid, "a": ids["node"], "b": ids["node2"]})).scalar_one()
    ids["port"] = (await db.execute(text("INSERT INTO infra_ports (tenant_id, node_id, port_number) "
                                         "VALUES (:t, :n, '0/1') RETURNING id"), {"t": tid, "n": ids["node"]})).scalar_one()
    ids["sub"] = (await db.execute(text("INSERT INTO infra_subscribers (tenant_id, customer_id, node_id, service_type) "
                                        "VALUES (:t, :c, :n, 'FTTH') RETURNING id"),
                                   {"t": tid, "c": f"C-{TAG}", "n": ids["node"]})).scalar_one()
    ids["mon"] = (await db.execute(text("INSERT INTO infra_monitoring_config (tenant_id, entity_type, entity_id) "
                                        "VALUES (:t, 'node', :n) RETURNING id"), {"t": tid, "n": ids["node"]})).scalar_one()
    ids["rule"] = (await db.execute(text("INSERT INTO infra_alert_rules (tenant_id, name, condition_field, threshold_value) "
                                         "VALUES (:t, :n, 'utilisation_pct', 90) RETURNING id"),
                                    {"t": tid, "n": f"R-{TAG}"})).scalar_one()
    ids["alert"] = (await db.execute(text("INSERT INTO infra_capacity_alerts (tenant_id, node_id, threshold_pct, current_pct) "
                                          "VALUES (:t, :n, 90, 95) RETURNING id"), {"t": tid, "n": ids["node"]})).scalar_one()
    for t in (*GUARDED, "infra_capacity_alerts"):
        await db.execute(text(f"ALTER TABLE {t} ENABLE TRIGGER infra_legacy_read_only"))
    return ids


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    S["db"] = db
    S["user"] = (await db.execute(text("""
        INSERT INTO users (tenant_id, username, email, password_hash, role_id)
        SELECT :t, :u, :e, 'x', role_id FROM users WHERE tenant_id = :t LIMIT 1 RETURNING id"""), {"t": T, "u": f"legacy{TAG.lower()}", "e": f"legacy{TAG.lower()}@x.test"})).scalar_one()
    S["live_olt"] = await asset(db, T, f"OLT-{TAG}", "OLT")
    # near misses, made before any provenance is recorded (it is recorded once per legacy row): a design copy whose
    # code is a legacy node's name, and tenant B's asset whose code is a legacy site's name
    design_id = (await db.execute(text("SELECT id FROM designs WHERE tenant_id = :t LIMIT 1"), {"t": T})).scalar()
    assert design_id, "the reference world has a design"
    await asset(db, T, f"SW-{TAG}", "SWITCH", design_id=design_id)
    await asset(db, TB, f"NO-SUCH-{TAG}", "POP")
    S["legacy"] = await seed_legacy(db, T, f"NO-SUCH-{TAG}", f"OLT-{TAG}")
    return out


async def test_the_database_refuses_every_write_to_the_legacy_tables(db, fx):
    L = S["legacy"]
    await refused("INSERT INTO infrastructure_sites (tenant_id, name, site_type) VALUES (:t, 'X', 'POP')", {"t": T})
    await refused("INSERT INTO infrastructure_nodes (tenant_id, name, node_type) VALUES (:t, 'X', 'OLT')", {"t": T})
    await refused("INSERT INTO infra_ports (tenant_id, node_id, port_number) VALUES (:t, :n, '9')", {"t": T, "n": L["node"]})
    await refused("INSERT INTO infra_capacity_alerts (tenant_id, threshold_pct, current_pct) VALUES (:t, 1, 2)", {"t": T})
    for table, key in (("infrastructure_sites", "site"), ("infrastructure_nodes", "node"), ("infrastructure_routes", "route"),
                       ("infra_ports", "port"), ("infra_subscribers", "sub"), ("infra_monitoring_config", "mon"),
                       ("infra_alert_rules", "rule")):
        msg = await refused(f"UPDATE {table} SET created_at = now() WHERE id = :i", {"i": L[key]})
        assert f"UPDATE on {table}" in msg
        await refused(f"DELETE FROM {table} WHERE id = :i", {"i": L[key]})
    assert (await db.execute(text("SELECT count(*) FROM infrastructure_nodes WHERE id = :i"), {"i": L["node"]})).scalar() == 1
    # an open legacy alert can still be resolved
    await db.execute(text("UPDATE infra_capacity_alerts SET is_resolved = true, resolved_at = now() WHERE id = :i"),
                     {"i": L["alert"]})
    assert (await db.execute(text("SELECT is_resolved FROM infra_capacity_alerts WHERE id = :i"), {"i": L["alert"]})).scalar()


async def test_referential_actions_still_go_through(db, fx):
    # a user's deletion clears created_by on a legacy site (ON DELETE SET NULL runs at trigger depth 2)
    await db.execute(text("DELETE FROM users WHERE id = :u"), {"u": S["user"]})
    assert (await db.execute(text("SELECT created_by FROM infrastructure_sites WHERE id = :i"),
                             {"i": S["legacy"]["site"]})).scalar() is None
    # deleting a tenant removes its legacy rows (CASCADE through sites -> nodes -> ports / routes)
    await db.execute(text("INSERT INTO tenants (id, name, slug) VALUES (:x, 'Legacy X', :s)"), {"x": TX, "s": f"legacy-x-{TAG.lower()}"})
    S.pop("user")
    x = await seed_legacy(db, TX, f"X-SITE-{TAG}", f"X-NODE-{TAG}")
    await db.execute(text(m0138.provenance_sql("infrastructure_nodes")))
    await db.execute(text("DELETE FROM tenants WHERE id = :x"), {"x": TX})
    for table in GUARDED:
        assert (await db.execute(text(f"SELECT count(*) FROM {table} WHERE tenant_id = :x"), {"x": TX})).scalar() == 0, table
    assert (await db.execute(text("SELECT count(*) FROM infra_legacy_provenance WHERE tenant_id = :x"), {"x": TX})).scalar() == 0
    assert x["node"]


async def test_provenance_records_an_exact_code_match_and_never_guesses(db, fx):
    # node named like a live asset of the same tenant -> code; site named like nothing -> none;
    # a node whose name is only a design copy's code, or another tenant's asset code -> none
    for table in GUARDED:
        await db.execute(text(m0138.provenance_sql(table)))
        await db.execute(text(m0138.provenance_sql(table)))                 # idempotent
    rows = {(r.legacy_table, r.legacy_id): r for r in (await db.execute(text(
        "SELECT legacy_table, legacy_id, legacy_label, match, live_asset_id FROM infra_legacy_provenance WHERE tenant_id = :t"),
        {"t": T})).all()}
    L = S["legacy"]
    node = rows[("infrastructure_nodes", L["node"])]
    assert (node.match, node.live_asset_id, node.legacy_label) == ("code", S["live_olt"], f"OLT-{TAG}")
    assert rows[("infrastructure_nodes", L["node2"])].match == "none"
    assert rows[("infrastructure_sites", L["site"])].match == "none"                 # tenant B's asset doesn't count
    for table, key in (("infrastructure_routes", "route"), ("infra_ports", "port"), ("infra_subscribers", "sub"),
                       ("infra_monitoring_config", "mon"), ("infra_alert_rules", "rule")):
        assert rows[(table, L[key])].match == "none" and rows[(table, L[key])].live_asset_id is None
    assert (await db.execute(text("SELECT count(*) FROM infra_legacy_provenance WHERE legacy_id = :i"),
                             {"i": L["node"]})).scalar() == 1


async def test_the_live_figures_count_live_devices_and_allocated_ports(db, fx):
    before, before_b = await lm.node_counts(db, T), await lm.node_counts(db, TB)
    fat = await asset(db, T, f"FAT-{TAG}", "FAT")
    await asset(db, T, f"FATF-{TAG}", "FAT", status="FAULTY")
    await asset(db, T, f"POP-{TAG}", "POP")
    for code, ty, status in ((f"POLE-{TAG}", "POLE", "ACTIVE"), (f"PLN-{TAG}", "FAT", "PLANNED"),
                             (f"RACK-{TAG}", "RACK", "ACTIVE")):
        await asset(db, T, code, ty, status=status)
    gone = await asset(db, T, f"DEL-{TAG}", "FDT")
    await db.execute(text("UPDATE net_assets SET deleted_at = now() WHERE id = :i"), {"i": gone})
    after = await lm.node_counts(db, T)
    # +1 OLT from the fixture is already in `before`; here: the active FAT and the faulty FAT are devices
    assert after["total_nodes"] - before["total_nodes"] == 2
    assert after["active_nodes"] - before["active_nodes"] == 1
    assert after["active_sites"] - before["active_sites"] == 1                         # the POP
    assert await lm.node_counts(db, TB) == before_b                                     # tenant B unchanged

    await db.execute(text("UPDATE net_assets SET capacity = 8 WHERE id = :i"), {"i": fat})
    ports = {p["label"]: p["id"] for p in (await fp.ports(db, T, fat))["ports"]}        # 8 outputs + the input
    for label in ("OUT 1", "OUT 2"):
        await db.execute(text("INSERT INTO net_capacity_claims (tenant_id, port_id, kind, owner) "
                              "VALUES (:t, :p, 'ALLOCATED', 'Customer')"), {"t": T, "p": ports[label]})
    await db.execute(text("INSERT INTO net_capacity_claims (tenant_id, port_id, kind, owner, expires_at) "
                          "VALUES (:t, :p, 'RESERVED', 'Customer', now() + interval '1 day')"), {"t": T, "p": ports["OUT 3"]})
    got = {d["asset_code"]: d for d in await lm.device_utilisation(db, T)}
    assert (got[f"FAT-{TAG}"]["used"], got[f"FAT-{TAG}"]["total"], got[f"FAT-{TAG}"]["utilisation_pct"]) == (2, 8, 25)
    assert f"FAT-{TAG}" not in {d["asset_code"] for d in await lm.device_utilisation(db, TB)}

    snap = {r.tenant_id: (r.num, r.den) for r in
            (await db.execute(text(lm.PORT_UTILISATION_SQL), lm.SNAPSHOT_PARAMS)).all()}
    mine = sum(d["used"] for d in got.values()), sum(d["total"] for d in got.values())
    assert snap[T] == mine
    avail = {r.tenant_id: (r.num, r.den) for r in
             (await db.execute(text(lm.NODE_AVAILABILITY_SQL), lm.SNAPSHOT_PARAMS)).all()}
    assert avail[T] == (after["active_nodes"], after["total_nodes"])


async def test_the_retired_tasks_do_nothing():
    from app.core.celery_app import celery_app
    from app.tasks.capacity_monitor import check_capacity_thresholds
    from app.tasks.infrastructure_sync import sync_smartolt_ports
    assert check_capacity_thresholds.run() == {"retired": True}
    assert sync_smartolt_ports.run() == {"retired": True}
    scheduled = {e["task"] for e in celery_app.conf.beat_schedule.values()}
    assert not scheduled & {"infrastructure.check_capacity", "infrastructure.sync_smartolt_ports"}
