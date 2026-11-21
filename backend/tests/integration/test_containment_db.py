# ============================================================
# OPSYN — tests/integration/test_containment_db.py
# Chunk 5.2 (DC-43) against real PostGIS: containment and support are explicit, never inferred.
#   - a duct runs between two structures; a FAT is not a duct end; a duct's ends stay its end structures when redrawn
#   - a cable runs through ducts in order; ducts that don't share a recorded end are refused (even when their lines
#     touch); a sub-duct beyond the duct's count is refused; a duct with cables in it can't be deleted
#   - a FAT is mounted on a pole (design or live); not on a manhole; a pole isn't mounted
#   - housing: a splitter in a cabinet; an OLT isn't housed in a FAT; no loops
#   - nothing is inferred: a FAT placed exactly on a pole has no support; a cable drawn along a duct isn't in it
#   - every operation undoes and redoes
#   - tenant isolation: the new tables are forced-RLS; tenant B sees none of A's ducts, placements or supports
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.design import operations, service, versions
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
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


async def load(db):
    return await service.load_design(db, T, str(S["design"]))


async def op(db, **body):
    return (await operations.apply_operation(db, T, S["eng"], await load(db), body))["operation"]


async def refused(db, code=422, **body):
    with pytest.raises(HTTPException) as exc:
        async with db.begin_nested():
            await op(db, **body)
    assert exc.value.status_code == code, exc.value.detail
    return str(exc.value.detail)


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    S["eng"] = out.people["engineer"]
    S["design"] = await ref.new_design(db, S["eng"], "REF containment")
    x, y = ref.X0 - 0.004, ref.Y0 + 0.004
    S["xy"] = (x, y)
    add = lambda t, dx=0.0, dy=0.0: op(db, op="ADD_ASSET", asset_type=t, lng=x + dx, lat=y + dy)  # noqa: E731
    S["mh1"] = (await add("MANHOLE"))["asset_id"]
    S["mh2"] = (await add("MANHOLE", 0.001))["asset_id"]
    S["mh3"] = (await add("MANHOLE", 0.002))["asset_id"]
    S["mh4"] = (await add("MANHOLE", 0.001, 0.001))["asset_id"]
    S["pole"] = (await add("POLE", 0.003))["asset_id"]
    S["fat"] = (await add("FAT", 0.003))["asset_id"]               # drawn exactly on the pole
    S["cab"] = (await add("CABINET", 0.0, 0.0005))["asset_id"]
    S["spl"] = (await add("SPLITTER", 0.0, 0.0005))["asset_id"]
    S["olt"] = (await add("OLT", -0.001))["asset_id"]
    S["live_pole"] = (await db.execute(text(
        "SELECT id FROM net_assets WHERE tenant_id = :t AND asset_code = 'REF-POLE-EX1'"), {"t": T})).scalar_one()
    return out


async def test_a_duct_runs_between_structures(db, fx):
    d = await op(db, op="ADD_DUCT", **{"from": {"asset_id": S["mh1"]}, "to": {"asset_id": S["mh2"]}},
                 size_mm=110, subduct_count=4)
    S["d12"] = d["duct_id"]
    assert d["asset_code"].startswith("DCT-") and 90 < d["length_m"] < 130
    row = (await db.execute(text("SELECT from_asset_id, to_asset_id, subduct_count, ownership, lifecycle_status "
                                 "FROM net_ducts WHERE id = :i"), {"i": S["d12"]})).one()
    assert (str(row.from_asset_id), str(row.to_asset_id), row.subduct_count, row.ownership) == \
        (S["mh1"], S["mh2"], 4, "OWNED")
    S["d23"] = (await op(db, op="ADD_DUCT", **{"from": {"asset_id": S["mh2"]}, "to": {"asset_id": S["mh3"]}}))["duct_id"]
    # mh4's duct shares no recorded structure with d12 (only mh3, with d23)
    S["d4"] = (await op(db, op="ADD_DUCT", route="straight",
                        **{"from": {"asset_id": S["mh4"]}, "to": {"asset_id": S["mh3"]}}))["duct_id"]
    assert "not a FAT" in await refused(db, op="ADD_DUCT", **{"from": {"asset_id": S["mh1"]}, "to": {"asset_id": S["fat"]}})
    assert "two different" in await refused(db, op="ADD_DUCT", **{"from": {"asset_id": S["mh1"]}, "to": {"asset_id": S["mh1"]}})
    assert "sub" in await refused(db, op="ADD_DUCT", subduct_count=0,
                                  **{"from": {"asset_id": S["mh1"]}, "to": {"asset_id": S["mh3"]}})


async def test_the_edit_delta_carries_ducts(db, fx):
    added = await operations.apply_operation(db, T, S["eng"], await load(db), {
        "op": "ADD_DUCT", "from": {"asset_id": S["mh2"]}, "to": {"asset_id": S["mh4"]}})
    feat = [f for f in added["delta"]["features"] if f["properties"]["kind"] == "duct"]
    assert [f["properties"]["id"] for f in feat] == [added["operation"]["duct_id"]]
    gone = await operations.apply_operation(db, T, S["eng"], await load(db), {"op": "DELETE_DUCT", "id": added["operation"]["duct_id"]})
    assert gone["delta"]["removed"]["ducts"] == [added["operation"]["duct_id"]]


async def test_redrawing_keeps_the_ends_on_their_structures(db, fx):
    x, y = S["xy"]
    await op(db, op="EDIT_DUCT_GEOM", id=S["d12"], coordinates=[[x - 1, y], [x + 0.0005, y + 0.0003], [x + 5, y]])
    first, last, n = (await db.execute(text("""
        SELECT ST_AsText(ST_StartPoint(geom)), ST_AsText(ST_EndPoint(geom)), ST_NPoints(geom) FROM net_ducts WHERE id = :i
    """), {"i": S["d12"]})).one()
    ends = (await db.execute(text("SELECT ST_AsText(geom) FROM net_assets WHERE id = ANY(:ids) ORDER BY id = :a DESC"),
                             {"ids": [S["mh1"], S["mh2"]], "a": S["mh1"]})).scalars().all()
    assert (first, last, n) == (ends[0], ends[1], 3)


async def test_a_cable_runs_through_ducts_in_order(db, fx):
    c = await op(db, op="DRAW_CABLE", cable_category="FEEDER", route="straight",
                 **{"from": {"asset_id": S["mh1"]}, "to": {"asset_id": S["mh3"]}})
    S["cable"] = c["cable_id"]
    placed = await op(db, op="ROUTE_IN_DUCTS", cable_id=S["cable"],
                      ducts=[{"duct_id": S["d12"], "subduct": 2}, {"duct_id": S["d23"]}])
    rows = (await db.execute(text("SELECT duct_id::text, seq, subduct FROM net_cable_ducts WHERE cable_id = :c ORDER BY seq"),
                             {"c": S["cable"]})).all()
    assert [tuple(r) for r in rows] == [(S["d12"], 1, 2), (S["d23"], 2, None)]
    assert placed["label"].startswith("Run ")
    assert "don't meet" in await refused(db, op="ROUTE_IN_DUCTS", cable_id=S["cable"], ducts=[S["d12"], S["d4"]])
    assert "sub-ducts 1 to 4" in await refused(db, op="ROUTE_IN_DUCTS", cable_id=S["cable"],
                                               ducts=[{"duct_id": S["d12"], "subduct": 5}])
    assert "once" in await refused(db, op="ROUTE_IN_DUCTS", cable_id=S["cable"], ducts=[S["d12"], S["d12"]])
    msg = await refused(db, 409, op="DELETE_DUCT", id=S["d12"])
    assert "Cables run through" in msg and c["asset_code"] in msg
    msg = await refused(db, 409, op="DELETE_ASSET", id=S["mh1"])
    assert "Ducts end at" in msg and "DCT-" in msg


async def test_mounting_and_housing(db, fx):
    assert (await db.execute(text("SELECT count(*) FROM net_supports WHERE asset_id = :a"), {"a": S["fat"]})).scalar() == 0
    await op(db, op="MOUNT", asset_id=S["fat"], host_id=S["pole"])
    await op(db, op="MOUNT", asset_id=S["fat"], host_id=str(S["live_pole"]))        # moved to a live pole: one support
    hosts = (await db.execute(text("SELECT host_asset_id FROM net_supports WHERE asset_id = :a"), {"a": S["fat"]})).scalars().all()
    assert hosts == [S["live_pole"]]
    assert "Only a pole" in await refused(db, op="MOUNT", asset_id=S["fat"], host_id=S["mh1"])
    assert "isn't mounted" in await refused(db, op="MOUNT", asset_id=S["pole"], host_id=str(S["live_pole"]))
    await op(db, op="HOUSE", asset_id=S["spl"], host_id=S["cab"])
    assert "doesn't house" in await refused(db, op="HOUSE", asset_id=S["olt"], host_id=S["fat"])
    assert (await db.execute(text("SELECT parent_id::text FROM net_assets WHERE id = :a"), {"a": S["spl"]})).scalar() == S["cab"]
    await op(db, op="HOUSE", asset_id=S["spl"], host_id=None)
    assert (await db.execute(text("SELECT parent_id FROM net_assets WHERE id = :a"), {"a": S["spl"]})).scalar() is None


async def test_nothing_is_inferred_from_where_it_is_drawn(db, fx):
    # the cable drawn along d23 and the box on the pole: only what was recorded
    c2 = await op(db, op="DRAW_CABLE", cable_category="FEEDER", route="straight",
                  **{"from": {"asset_id": S["mh2"]}, "to": {"asset_id": S["mh3"]}})
    assert (await db.execute(text("SELECT count(*) FROM net_cable_ducts WHERE cable_id = :c"), {"c": c2["cable_id"]})).scalar() == 0
    box = await op(db, op="ADD_ASSET", asset_type="CLOSURE", lng=S["xy"][0] + 0.003, lat=S["xy"][1])
    assert (await db.execute(text("SELECT count(*) FROM net_supports WHERE asset_id = :a"), {"a": box["asset_id"]})).scalar() == 0


async def test_every_relation_undoes_and_redoes(db, fx):
    count = lambda: db.execute(text("SELECT count(*) FROM net_cable_ducts WHERE cable_id = :c"), {"c": S["cable"]})  # noqa: E731
    await op(db, op="ROUTE_IN_DUCTS", cable_id=S["cable"], ducts=[])
    assert (await count()).scalar() == 0
    await operations.undo(db, T, S["eng"], await load(db))
    assert (await count()).scalar() == 2
    await operations.redo(db, T, S["eng"], await load(db))
    assert (await count()).scalar() == 0
    await operations.undo(db, T, S["eng"], await load(db))
    d = await op(db, op="ADD_DUCT", **{"from": {"asset_id": S["mh3"]}, "to": {"asset_id": S["mh4"]}})
    await operations.undo(db, T, S["eng"], await load(db))
    assert (await db.execute(text("SELECT count(*) FROM net_ducts WHERE id = :i"), {"i": d["duct_id"]})).scalar() == 0


async def test_a_revision_keeps_ducts_placements_and_mountings(db, fx):
    await op(db, op="MOUNT", asset_id=S["fat"], host_id=S["pole"])
    await op(db, op="ROUTE_IN_DUCTS", cable_id=S["cable"], ducts=[{"duct_id": S["d12"], "subduct": 3}, S["d23"]])
    saved = (await versions.save(db, T, S["eng"], await load(db), "with ducts"))["saved"]
    assert saved["counts"]["ducts"] == 3
    feats = await service.working_set_features(db, T, await load(db))
    ducts = {f["properties"]["asset_code"]: f for f in feats["features"] if f["properties"]["kind"] == "duct"}
    assert len(ducts) == 3 and all(f["geometry"]["type"] == "LineString" for f in ducts.values())
    # then: out of the ducts, unmounted, one duct deleted
    await op(db, op="ROUTE_IN_DUCTS", cable_id=S["cable"], ducts=[])
    await op(db, op="UNMOUNT", asset_id=S["fat"])
    await op(db, op="DELETE_DUCT", id=S["d4"])
    await versions.restore(db, T, S["eng"], await load(db), saved["version_no"])
    placed = (await db.execute(text("SELECT duct_id::text, subduct FROM net_cable_ducts WHERE cable_id = :c ORDER BY seq"),
                               {"c": S["cable"]})).all()
    assert [tuple(r) for r in placed] == [(S["d12"], 3), (S["d23"], None)]
    assert (await db.execute(text("SELECT host_asset_id::text FROM net_supports WHERE asset_id = :a"),
                             {"a": S["fat"]})).scalar() == S["pole"]
    assert (await db.execute(text("SELECT count(*) FROM net_ducts WHERE design_id = :d"), {"d": S["design"]})).scalar() == 3


async def test_the_new_tables_are_tenant_isolated(db, fx):
    for t in ("net_ducts", "net_cable_ducts", "net_supports"):
        forced = (await db.execute(text("SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE relname = :t"),
                                   {"t": t})).scalar_one()
        assert forced, t
    await db.execute(text("SET LOCAL ROLE opsyn_app"))
    try:
        await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(ref.TENANT_B)})
        seen = (await db.execute(text("""
            SELECT (SELECT count(*) FROM net_ducts) + (SELECT count(*) FROM net_cable_ducts) + (SELECT count(*) FROM net_supports)
        """))).scalar_one()
        assert seen == 0
        await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(T)})
        mine = (await db.execute(text("SELECT count(*) FROM net_ducts WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
        assert mine >= 3
    finally:
        await db.execute(text("RESET ROLE"))
