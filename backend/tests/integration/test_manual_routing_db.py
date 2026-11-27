# ============================================================
# OPSYN — tests/integration/test_manual_routing_db.py
# How a manual cable runs (operations.py DRAW_CABLE route):
#   "pole"      hung pole to pole like the auto design's pole-to-pole mode,
#               every pole on its way carrying it; a system route
#   "road"      along the roads, also through the points it was laid
#               through (each leg routed); a system route
#   "straight"  the user's own path: hand-drawn, with the reason recorded
#               (own_path, no_roads; redrawn after a redraw)
# A moved box re-routes its cables the way they were drawn.
# Harness as the other DB tests: NETWORK_GIS_DB_URL, rolled back at the end.
# ============================================================

import json
import os
import types
import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.design import operations, service, validation_service
from app.modules.design.inputs import parse_input_file
from app.modules.design.schemas import DesignCreate
from tests.integration.gis_harness import a_project

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]

TENANT = uuid.UUID("00000000-0000-0000-0000-000000000001")
CALLER = types.SimpleNamespace(id=uuid.UUID("00000000-0000-0000-0000-000000000002"), username="t", staff_profile=None)
X0, Y0 = 3.4300, 6.6700
OFF = 0.00004                                   # poles stand ~4 m off the centre-line
POLE_X = [X0 + k * 0.0004 for k in range(6)]    # one every ~44 m


def fc(features):
    return json.dumps({"type": "FeatureCollection", "features": features}).encode()


ROADS = fc([
    {"type": "Feature", "properties": {"name": "Pole Street"},
     "geometry": {"type": "LineString", "coordinates": [[X0 - 0.0005, Y0], [X0 + 0.0025, Y0]]}},
    {"type": "Feature", "properties": {"name": "Cross Road"},
     "geometry": {"type": "LineString", "coordinates": [[X0 + 0.001, Y0 - 0.001], [X0 + 0.001, Y0 + 0.001]]}},
])
POLES = fc([{"type": "Feature", "properties": {"Name": f"P{k}"},
             "geometry": {"type": "Point", "coordinates": [x, Y0 + OFF]}} for k, x in enumerate(POLE_X)])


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


async def new_design(db, name, layers):
    project = await a_project(db, TENANT)
    out = await service.create_design(db, TENANT, CALLER, str(project), DesignCreate(name=name))
    d = await service.load_design(db, TENANT, out.id)
    for layer, data in layers:
        await service.save_inputs(db, TENANT, CALLER, d, layer, f"{layer}.geojson", "replace",
                                  parse_input_file(layer, f"{layer}.geojson", data))
    return await service.load_design(db, TENANT, out.id)


async def op(db, design, **body):
    return await operations.apply_operation(db, TENANT, CALLER, design, body)


async def box(db, design, t, x):
    return (await op(db, design, op="ADD_ASSET", asset_type=t, lng=x, lat=Y0 + OFF + 0.00001))["operation"]["asset_id"]


async def cable(db, cid):
    return (await db.execute(text("""
        SELECT route_method, attributes, ST_AsGeoJSON(geom, 7)::json AS g FROM net_cables WHERE id = :id
    """), {"id": uuid.UUID(cid)})).one()


async def hand_drawn_reasons(db, design):
    v = await validation_service.validate(db, TENANT, design)
    return sorted(i["metadata"].get("reason") for i in v["issues"] if i["code"] == "HAND_DRAWN_ROUTE")


async def test_route_modes(db):
    d = await new_design(db, "Routing block", (("road", ROADS), ("pole", POLES)))
    fdt, fat = await box(db, d, "FDT", POLE_X[0]), await box(db, d, "FAT", POLE_X[4])

    # Pole to pole: every pole between the boxes carries the cable
    r = await op(db, d, op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="pole",
                 **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
    c = await cable(db, r["operation"]["cable_id"])
    assert c.route_method == "ROAD_GRAPH" and c.attributes["route_mode"] == "pole"
    vertices = [(round(x, 6), round(y, 6)) for x, y in c.g["coordinates"]]
    # Every pole between the boxes carries the cable. A box mounted at its pole stands in for that pole's vertex
    # (pole_routing.route_between_supports, changed 2026-11-25 by another session: "a device at its mounting pole
    # supplies that span's endpoint"), so the ends are the boxes themselves and the poles in between are vertices.
    for x in POLE_X[1:4]:
        assert (round(x, 6), round(Y0 + OFF, 6)) in vertices, (x, vertices)
    assert vertices[0] == (round(POLE_X[0], 6), round(Y0 + OFF + 0.00001, 6)), vertices          # the FDT on pole 0
    assert vertices[-1] == (round(POLE_X[4], 6), round(Y0 + OFF + 0.00001, 6)), vertices         # the FAT on pole 4

    # Along the roads through a point of the user's: still a system route, its point kept for re-routing
    fat2 = await box(db, d, "FAT", POLE_X[5])
    r = await op(db, d, op="DRAW_CABLE", cable_category="DISTRIBUTION", route="road",
                 via=[[X0 + 0.001, Y0 + 0.0005]], **{"from": {"asset_id": fdt}, "to": {"asset_id": fat2}})
    c = await cable(db, r["operation"]["cable_id"])
    assert c.route_method == "ROAD_GRAPH" and c.attributes["route_via"] == [[X0 + 0.001, Y0 + 0.0005]]

    # The user's own path is hand-drawn, and says why
    spare = await box(db, d, "FAT", POLE_X[1])
    r = await op(db, d, op="DRAW_CABLE", cable_category="DROP", route="straight",
                 via=[[POLE_X[1], Y0 + 0.0003]], **{"from": {"asset_id": spare}, "to": {"lng": POLE_X[2], "lat": Y0 + 0.0004}})
    own = r["operation"]["cable_id"]
    assert (await cable(db, own)).attributes["hand_drawn"] == "own_path"
    assert await hand_drawn_reasons(db, d) == ["own_path"]
    a, b = (await cable(db, own)).g["coordinates"][0], (await cable(db, own)).g["coordinates"][-1]
    await op(db, d, op="EDIT_CABLE_GEOM", id=own, coordinates=[a, [(a[0] + b[0]) / 2, a[1] + 0.0002], b])
    assert await hand_drawn_reasons(db, d) == ["redrawn"]

    # Moving the far box re-routes the pole cable pole to pole again
    await op(db, d, op="MOVE_ASSET", id=fat, lng=POLE_X[3], lat=Y0 + OFF + 0.00001)
    rows = (await db.execute(text("""
        SELECT route_method, attributes->>'route_mode' AS m FROM net_cables
        WHERE design_id = :d AND cable_category = 'BOX_TO_BOX' AND deleted_at IS NULL
    """), {"d": d.id})).all()
    assert [(x.route_method, x.m) for x in rows] == [("ROAD_GRAPH", "pole")]


async def test_a_box_far_from_every_pole_is_refused_in_pole_mode(db):
    d = await new_design(db, "Far block", (("road", ROADS), ("pole", POLES)))
    fdt = await box(db, d, "FDT", POLE_X[0])
    far = (await op(db, d, op="ADD_ASSET", asset_type="FAT", lng=X0 + 0.001, lat=Y0 - 0.0009))["operation"]["asset_id"]
    sp = await db.begin_nested()
    try:
        with pytest.raises(HTTPException) as e:
            await op(db, d, op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="pole",
                     **{"from": {"asset_id": fdt}, "to": {"asset_id": far}})
        assert "from the nearest pole" in e.value.detail
    finally:
        await sp.rollback()


async def test_no_roads_is_the_reason(db):
    d = await new_design(db, "Roadless block", ())
    a, b = await box(db, d, "FDT", POLE_X[0]), await box(db, d, "FAT", POLE_X[2])
    await op(db, d, op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight",
             **{"from": {"asset_id": a}, "to": {"asset_id": b}})
    assert await hand_drawn_reasons(db, d) == ["no_roads"]
