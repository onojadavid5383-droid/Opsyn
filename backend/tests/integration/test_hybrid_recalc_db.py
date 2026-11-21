# ============================================================
# OPSYN — tests/integration/test_hybrid_recalc_db.py
# Chunk C.6 (DC-30, the hybrid) against real PostGIS and the real FTTx engine:
# after an AUTO design, a manual adjustment of an engine cable replaces its
# length everywhere it is used, e.g. "a cable from the design was 2 m; after
# the adjustment it is 3.5 m: the system calculates the new metres and
# replaces the old length".
#   - redraw (EDIT_CABLE_GEOM), extend (EXTEND_CABLE) and move a box
#     (MOVE_ASSET, cables follow): length_m and route_length_m equal an
#     independent WGS84 geodesic length of the new geometry (pyproj.Geod,
#     not PostGIS)
#   - the BOQ cable line (route length rule) changes by exactly the
#     difference; the priced BOQ line and amount follow at the product's rate
#   - validation reads the new length (a drop lengthened past its limit is
#     DROP_TOO_LONG with the new length)
#   - the design stays an Auto (hybrid) design
# Engine harness from test_auto_design_db.py (Celery .delay faked; the task
# body run directly). NETWORK_GIS_DB_URL, rolled back at the end.
# ============================================================

import json
import os
import uuid
from decimal import Decimal

import pytest
import pytest_asyncio
from pyproj import Geod
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.catalogue import service as cat
from app.modules.design import auto_design, boq_lines, boq_pricing, operations, service, validation_service
from app.modules.fttx_designer.config_io import config_from_dict
from app.modules.fttx_designer.models import FttxDesignRun
from tests.integration.test_auto_design_db import CALLER, TENANT, fake_delay, new_design, run_like_the_task

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
WGS84 = Geod(ellps="WGS84")
RATE = Decimal("150")          # NGN per metre of drop cable
S: dict = {}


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
async def hybrid(db):
    """A real AUTO design: the engine run as the Celery task runs it, applied as version 2."""
    design = await new_design(db, "Hybrid recalculation")
    mp = pytest.MonkeyPatch()
    fake_delay(mp)
    try:
        out = await auto_design.queue_generate(db, TENANT, CALLER, design, {"coverage_pct": 100}, False)
    finally:
        mp.undo()
    run = await db.get(FttxDesignRun, uuid.UUID(out["run_id"]))
    output = await run_like_the_task(db, run)
    await auto_design.apply_output(db, TENANT, design.id, output=output, run=run, pole_fc=None, method="AUTO", label="Auto design")
    # drop cable priced per metre
    prod = await cat.create_product(db, TENANT, CALLER, {"product_code": "HY-DROP", "product_name": "Drop cable", "unit": "m",
                                                         "standard_cost": str(RATE)})
    await cat.create_mapping(db, TENANT, CALLER, {"feature_kind": "cable", "feature_type": "DROP", "product_id": prod["id"]})
    S["design"] = design.id
    return design


async def load(db):
    return await service.load_design(db, TENANT, str(S["design"]))


async def op(db, **body):
    return (await operations.apply_operation(db, TENANT, CALLER, await load(db), body))["operation"]


async def cable(db, cid) -> dict:
    r = (await db.execute(text("""
        SELECT id, asset_code, cable_category, fiber_count, length_m, route_length_m, ST_AsGeoJSON(geom, 9) AS g,
               source_asset_id, dest_asset_id
        FROM net_cables WHERE id = :id
    """), {"id": cid})).one()
    return {**r._mapping, "coords": json.loads(r.g)["coordinates"]}


def geodesic(coords) -> Decimal:
    """Independent of PostGIS: the WGS84 ellipsoidal length of the line, to the column's 2 decimals."""
    lons, lats = zip(*coords)
    return Decimal(str(round(WGS84.line_length(lons, lats), 2)))


async def drop_line(db) -> Decimal:
    """The exact (Decimal) route-length quantity of the drop cable lines, by the shared BOQ rules."""
    rows = await boq_lines.load_working_rows(db, TENANT, S["design"])
    return sum((ln.quantity for ln in rows.lines() if ln.key.startswith("cable|DROP|")), Decimal(0))


async def priced(db) -> tuple[Decimal, Decimal, Decimal]:
    p = await boq_pricing.priced_working_set(db, TENANT, S["design"])
    ln = next(x for x in p["lines"] if x["code"] == "HY-DROP")
    return Decimal(ln["quantity"]), Decimal(ln["total"]), Decimal(p["amount"])


async def an_engine_drop(db) -> uuid.UUID:
    return (await db.execute(text("""
        SELECT id FROM net_cables WHERE design_id = :d AND cable_category = 'DROP' AND deleted_at IS NULL
        ORDER BY asset_code LIMIT 1 OFFSET :o
    """), {"d": S["design"], "o": len(S.setdefault("used", []))})).scalar_one()


async def test_the_design_is_an_auto_design_built_by_the_engine(db, hybrid):
    d = await load(db)
    assert (await service.design_out(db, TENANT, d)).method == "auto"
    n = (await db.execute(text("SELECT count(*) FROM net_cables WHERE design_id = :d AND cable_category = 'DROP'"),
                          {"d": S["design"]})).scalar_one()
    assert n > 10


async def test_redrawing_an_engine_cable_replaces_its_length_in_the_boq_and_the_price(db, hybrid):
    cid = await an_engine_drop(db)
    S["used"].append(cid)
    before = await cable(db, cid)
    q0, (pq0, pt0, amt0) = await drop_line(db), await priced(db)

    # The user's example: the engine's short drop is redrawn longer by hand (a dog-leg ~1.5 m longer)
    (x0, y0), (x1, y1) = before["coords"][0], before["coords"][-1]
    bend = [(x0 + x1) / 2 + 0.00008, (y0 + y1) / 2 + 0.00008]        # pulled ~12 m aside at the middle
    await op(db, op="EDIT_CABLE_GEOM", id=str(cid), coordinates=[[x0, y0], bend, [x1, y1]])
    after = await cable(db, cid)
    expected = geodesic([[x0, y0], bend, [x1, y1]])

    assert after["length_m"] == expected and after["route_length_m"] == expected      # the new metres, not the old
    assert expected - before["length_m"] >= Decimal("1")                          # a real, visible change in metres
    delta = expected - before["route_length_m"]
    assert await drop_line(db) == q0 + delta                                           # BOQ route line, exactly
    pq1, pt1, amt1 = await priced(db)
    assert pq1 == pq0 + delta and pt1 == pq1 * RATE and amt1 - amt0 == (pt1 - pt0)    # priced line and amount follow


async def test_extending_a_drop_past_its_limit_is_validated_with_the_new_length(db, hybrid):
    cid = await an_engine_drop(db)
    S["used"].append(cid)
    before = await cable(db, cid)
    cfg = config_from_dict((await load(db)).engine_config or {})                     # as validation reads it
    limit = cfg.max_box_to_customer_distance + cfg.drop_length_tolerance
    tip = before["coords"][-1]
    far = [tip[0] + (limit + 60) / 110_000, tip[1]]                                    # straight, ~60 m past the limit
    await op(db, op="EXTEND_CABLE", id=str(cid), to={"lng": far[0], "lat": far[1]}, end="end", route="straight")
    after = await cable(db, cid)
    expected = geodesic(before["coords"] + [far])
    assert after["length_m"] == expected and after["route_length_m"] == expected
    assert float(expected) > limit

    await validation_service.validate(db, TENANT, await load(db))
    issues = await validation_service.stored_issues(db, TENANT, S["design"])
    mine = [i for i in issues if i["code"] == "DROP_TOO_LONG" and str(i.get("cable_id")) == str(cid)]
    assert len(mine) == 1
    assert f"{float(expected):.0f} m" in mine[0]["message"]


async def test_moving_a_box_recomputes_every_cable_that_follows_it(db, hybrid):
    fat = (await db.execute(text("""
        SELECT a.id, ST_X(a.geom) AS x, ST_Y(a.geom) AS y FROM net_assets a
        WHERE a.design_id = :d AND a.asset_type = 'FAT' AND a.deleted_at IS NULL ORDER BY a.asset_code LIMIT 1
    """), {"d": S["design"]})).one()
    q0 = await drop_line(db)
    res = await op(db, op="MOVE_ASSET", id=str(fat.id), lng=fat.x + 0.00005, lat=fat.y + 0.00003)
    assert res
    moved = (await db.execute(text("""
        SELECT id FROM net_cables WHERE design_id = :d AND deleted_at IS NULL AND (source_asset_id = :a OR dest_asset_id = :a)
    """), {"d": S["design"], "a": fat.id})).scalars().all()
    assert moved
    for cid in moved:
        c = await cable(db, cid)
        assert c["length_m"] == geodesic(c["coords"]) and c["route_length_m"] == c["length_m"]
    # the BOQ is the sum of the cables' current route lengths: nothing stale is left
    total = (await db.execute(text("""
        SELECT coalesce(sum(route_length_m), 0) FROM net_cables WHERE design_id = :d AND cable_category = 'DROP' AND deleted_at IS NULL
    """), {"d": S["design"]})).scalar_one()
    assert await drop_line(db) == total
    assert await drop_line(db) != q0 or not any((await cable(db, c))["cable_category"] == "DROP" for c in moved)
    assert (await service.design_out(db, TENANT, await load(db))).method == "auto"     # still a hybrid design
