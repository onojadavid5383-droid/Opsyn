# ============================================================
# OPSYN — tests/integration/test_classified_compare_db.py
# Chunk 1.5d against real PostGIS: comparing two versions classifies every
# difference as add / modify / reuse / remove, for the design's own features
# AND for what it does with live assets (design_asset_refs: REUSE -> reuse,
# MODIFY -> modify, RETIRE -> remove). Both paths are covered: a saved
# version against the working set, and two frozen snapshots.
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os

import pytest
import pytest_asyncio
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


async def op(db, fx, **body):
    return (await operations.apply_operation(db, T, fx.people["engineer"], await load(db), body))["operation"]


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    S["design"] = await ref.new_design(db, out.people["engineer"], "REF classified compare")
    # A live manhole with nothing attached: something that can be retired
    S["manhole"] = (await db.execute(text("""
        INSERT INTO net_assets (tenant_id, asset_code, asset_type, geom, lifecycle_status, creation_method, attributes)
        VALUES (:t, 'REF-MH-CMP', 'MANHOLE', ST_SetSRID(ST_MakePoint(:x, :y), 4326), 'ACTIVE', 'MANUAL', '{}') RETURNING id
    """), {"t": T, "x": ref.X0 + 0.002, "y": ref.Y0 + ref.D})).scalar_one()
    return out


async def classified(db, a, b) -> dict:
    return await versions.compare(db, T, await load(db), a, b)


def summary(c: dict) -> list[tuple]:
    return [(i["class"], i["scope"], i["code"]) for i in c["classified"]["items"]]


async def test_a_saved_version_against_the_working_set(db, fx):
    S["fdt"] = (await op(db, fx, op="ADD_ASSET", asset_type="FDT", lng=ref.X0 + 0.0003, lat=ref.Y0 + ref.D + 0.00004))["asset_id"]
    S["fat"] = (await op(db, fx, op="ADD_ASSET", asset_type="FAT", lng=ref.X0 + 0.0009, lat=ref.Y0 + ref.D + 0.00004))["asset_id"]
    saved = await versions.save(db, T, fx.people["engineer"], await load(db), "before the changes")
    S["v1"] = saved["saved"]["version_no"]
    codes = dict((await db.execute(text("SELECT id::text, asset_code FROM net_assets WHERE id IN (:a, :b)"),
                                   {"a": S["fdt"], "b": S["fat"]})).all())

    # one of each: add a FAT, move the FDT, drop the first FAT; reuse, change and retire live assets
    new_fat = (await op(db, fx, op="ADD_ASSET", asset_type="FAT", lng=ref.X0 + 0.0012, lat=ref.Y0 + ref.D + 0.00004))
    await op(db, fx, op="MOVE_ASSET", id=S["fdt"], lng=ref.X0 + 0.0006, lat=ref.Y0 + ref.D + 0.00004)
    await op(db, fx, op="DELETE_ASSET", id=S["fat"])
    await op(db, fx, op="REUSE_ASSET", asset_id=str(fx.pole))
    await op(db, fx, op="MODIFY_ASSET", asset_id=str(fx.olt), changes={"name": "Ref OLT (cmp)"})
    await op(db, fx, op="RETIRE_ASSET", asset_id=str(S["manhole"]), reason="collapsed")

    current = next(v["version_no"] for v in await versions.list_versions(db, T, await load(db)) if v["is_current"])
    S["v2"] = current
    c = await classified(db, S["v1"], current)
    assert summary(c) == [
        ("add", "design", new_fat["asset_code"]),
        ("modify", "design", codes[S["fdt"]]),
        ("modify", "live", "REF-OLT-01"),
        ("reuse", "live", "REF-POLE-EX1"),
        ("remove", "design", codes[S["fat"]]),
        ("remove", "live", "REF-MH-CMP"),
    ], summary(c)
    assert c["classified"]["counts"] == {"add": 1, "modify": 2, "reuse": 1, "remove": 2}
    items = {i["code"]: i for i in c["classified"]["items"]}
    assert items["REF-MH-CMP"]["detail"] == "retire: collapsed" and items["REF-OLT-01"]["detail"] == "change name"
    assert items[codes[S["fdt"]]]["detail"].startswith("moved ")
    # the existing lists are unchanged in meaning (design features only)
    assert c["counts"]["added"] == 1 and c["counts"]["removed"] == 1


async def test_two_frozen_versions_compare_the_same_way_and_list_withdrawals(db, fx):
    saved = await versions.save(db, T, fx.people["engineer"], await load(db), "with the changes")
    v2 = saved["saved"]["version_no"]
    await op(db, fx, op="RELEASE_ASSET", asset_id=str(fx.pole))                       # withdraw the reuse
    await op(db, fx, op="RELEASE_ASSET", asset_id=str(S["manhole"]))
    await op(db, fx, op="RETIRE_ASSET", asset_id=str(S["manhole"]), reason="flooded")   # re-proposed differently
    v3 = (await versions.save(db, T, fx.people["engineer"], await load(db), "after withdrawing"))["saved"]["version_no"]

    frozen = await classified(db, S["v1"], v2)                                         # snapshot vs snapshot
    assert {(i["class"], i["code"]) for i in frozen["classified"]["items"] if i["scope"] == "live"} == {
        ("modify", "REF-OLT-01"), ("reuse", "REF-POLE-EX1"), ("remove", "REF-MH-CMP")}

    later = await classified(db, v2, v3)
    assert later["classified"]["withdrawn"] == [
        {"scope": "live", "code": "REF-POLE-EX1", "type": "POLE", "id": str(fx.pole), "class": "reuse"}]
    assert [(i["class"], i["code"], i["detail"]) for i in later["classified"]["items"]] == [
        ("remove", "REF-MH-CMP", "retire: flooded (revised)")]
