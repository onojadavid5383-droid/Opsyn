# ============================================================
# OPSYN — tests/integration/test_reference_fixture_db.py
# The FTTx reference fixture (scripts/seed_fttx_reference.py) against real
# PostGIS: what it builds, that a second build changes nothing, that its
# lengths match an independent WGS84 geodesic (geographiclib, not PostGIS),
# that the live topology traces, and where the tenant boundary holds.
#
# Harness as the other *_db.py suites: NETWORK_GIS_DB_URL (a database at
# head, seeded by scripts/seed.py), one transaction rolled back at the end.
# ============================================================

import os
import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from geographiclib.geodesic import Geodesic
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.design import operations, service
from app.modules.network import topology_service
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]


def geodesic_m(coords: list[list[float]]) -> float:
    """Length on the WGS84 ellipsoid, segment by segment, independent of PostGIS."""
    return sum(Geodesic.WGS84.Inverse(a[1], a[0], b[1], b[0])["s12"] for a, b in zip(coords, coords[1:]))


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


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fixture(db):
    return await ref.build(db)


async def snapshot(db) -> dict:
    q = lambda sql: db.execute(text(sql), {"a": ref.TENANT_A, "b": ref.TENANT_B, "p": ref.PROJECT_A})  # noqa: E731
    return {
        "assets": sorted(map(tuple, (await q("""SELECT tenant_id::text, asset_type, asset_code, id::text FROM net_assets
                 WHERE asset_code LIKE 'REF-%' AND design_id IS NULL AND deleted_at IS NULL""")).all())),
        "cables": sorted(map(tuple, (await q("""SELECT asset_code, id::text, length_m FROM net_cables
                 WHERE tenant_id = :a AND asset_code LIKE 'REF-%' AND deleted_at IS NULL""")).all())),
        "ports": tuple((await q("""SELECT count(*), count(*) FILTER (WHERE status = 'USED') FROM net_ports p
                 JOIN net_assets a ON a.id = p.asset_id WHERE a.asset_code = 'REF-OLT-01' AND a.tenant_id = :a""")).one()),
        "designs": (await q("SELECT count(*) FROM designs WHERE project_id = :p AND deleted_at IS NULL")).scalar_one(),
        "inputs": sorted(map(tuple, (await q("""SELECT i.layer_key, count(*) FROM design_inputs i JOIN designs d ON d.id = i.design_id
                 WHERE d.project_id = :p GROUP BY 1""")).all())),
        "tenants": (await q("SELECT count(*) FROM tenants WHERE id IN (:a, :b)")).scalar_one(),
    }


async def test_builds_the_reference_network(db, fixture):
    s = await snapshot(db)
    a = {(t, code) for tid, t, code, _ in s["assets"] if tid == str(ref.TENANT_A)}
    assert a == {("OLT", "REF-OLT-01"), ("CLOSURE", "REF-CLO-01"), ("POLE", "REF-POLE-EX1")}
    assert s["ports"] == (ref.PON_PORTS, 1)
    assert [c[0] for c in s["cables"]] == ["REF-FDR-01"]
    assert s["designs"] == 1 and s["tenants"] == 2
    assert dict(s["inputs"]) == {"road": len(ref.ROAD_LINES), "homepass": len(ref.PREMISES)}
    d = await service.load_design(db, ref.TENANT_A, str(fixture.design))
    assert d.boundary is not None and d.project_id == ref.PROJECT_A and d.status == "DRAFT"
    customers = (await db.execute(text("""
        SELECT sum((properties->>'customers')::int) FROM design_inputs WHERE design_id = :d AND layer_key = 'homepass'
    """), {"d": fixture.design})).scalar_one()
    assert customers == ref.CUSTOMERS == 120 and len(ref.PREMISES) == 96


async def test_feeder_length_matches_an_independent_geodesic(db, fixture):
    stored = (await db.execute(text("SELECT length_m FROM net_cables WHERE id = :i"), {"i": fixture.feeder})).scalar_one()
    expected = geodesic_m(ref.FEEDER_LINE)
    assert 300 < expected < 320                                   # 0.0028 degrees of longitude at 6.44 N
    assert abs(float(stored) - expected) <= 0.006, (stored, expected)  # stored to 2 dp


async def test_the_feeder_is_an_explicit_connection_traced_to_the_olt(db, fixture):
    conn = (await db.execute(text("""
        SELECT connection_type, via_cable_id, lifecycle_status FROM net_connections
        WHERE source_asset_id = :o AND dest_asset_id = :c AND deleted_at IS NULL
    """), {"o": fixture.olt, "c": fixture.closure})).one()
    assert conn.via_cable_id == fixture.feeder and conn.lifecycle_status == "ACTIVE"
    up = await topology_service.trace(db, ref.TENANT_A, str(fixture.closure), "upstream")
    assert up.reached_root and up.root.asset_code == "REF-OLT-01"
    assert abs(up.path_length_m - geodesic_m(ref.FEEDER_LINE)) <= 0.1
    # The pole stands beside the route but is not connected: crossing or nearness is not a connection
    pole_links = (await db.execute(text("""
        SELECT count(*) FROM net_connections WHERE (source_asset_id = :p OR dest_asset_id = :p) AND deleted_at IS NULL
    """), {"p": fixture.pole})).scalar_one()
    assert pole_links == 0


async def test_a_second_build_changes_nothing(db, fixture):
    before = await snapshot(db)
    again = await ref.build(db)
    assert await snapshot(db) == before
    assert (again.olt, again.closure, again.pole, again.feeder, again.pole_b, again.design) == \
           (fixture.olt, fixture.closure, fixture.pole, fixture.feeder, fixture.pole_b, fixture.design)


async def test_tenant_b_has_its_own_pole_with_the_same_code(db, fixture):
    assert fixture.pole_b != fixture.pole
    rows = (await db.execute(text("SELECT tenant_id FROM net_assets WHERE id IN (:a, :b) ORDER BY tenant_id"),
                             {"a": fixture.pole, "b": fixture.pole_b})).scalars().all()
    assert set(rows) == {ref.TENANT_A, ref.TENANT_B}


async def test_a_design_cannot_reach_another_tenants_asset(db, fixture):
    """Service level: a cable end in tenant A may not name tenant B's pole."""
    d = await service.load_design(db, ref.TENANT_A, str(fixture.design))
    with pytest.raises(HTTPException) as exc:
        await operations.apply_operation(db, ref.TENANT_A, fixture.people["engineer"], d, {
            "op": "DRAW_CABLE", "cable_category": "DISTRIBUTION", "route": "straight",
            "from": {"asset_id": str(fixture.closure)}, "to": {"asset_id": str(fixture.pole_b)}})
    assert exc.value.status_code == 404


async def _as_app_role(db, tenant: uuid.UUID) -> bool:
    if not (await db.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'opsyn_app'"))).first():
        return False
    await db.execute(text("SET LOCAL ROLE opsyn_app"))
    await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
    return True


async def test_app_role_sees_only_its_own_tenants_plant(db, fixture):
    """Database level (RLS, migration 0107) through the restricted application role."""
    sp = await db.begin_nested()
    try:
        if not await _as_app_role(db, ref.TENANT_A):
            pytest.skip("opsyn_app role not present (migration 0108 without OPSYN_APP_DB_PASSWORD)")
        seen = (await db.execute(text("SELECT id FROM net_assets WHERE asset_code = 'REF-POLE-EX1'"))).scalars().all()
        assert seen == [fixture.pole]
    finally:
        await sp.rollback()
        await db.execute(text("RESET ROLE"))


async def test_database_refuses_a_cross_tenant_reference(db, fixture):
    sp = await db.begin_nested()
    try:
        if not await _as_app_role(db, ref.TENANT_A):
            pytest.skip("opsyn_app role not present")
        with pytest.raises(DBAPIError):
            await db.execute(text("""
                INSERT INTO net_connections (tenant_id, source_asset_id, dest_asset_id, connection_type, lifecycle_status, attributes)
                VALUES (:t, :src, :dst, 'FEED', 'PLANNED', '{}')
            """), {"t": ref.TENANT_A, "src": fixture.closure, "dst": fixture.pole_b})
    finally:
        await sp.rollback()
        await db.execute(text("RESET ROLE"))
