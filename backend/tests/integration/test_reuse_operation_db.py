# ============================================================
# OPSYN — tests/integration/test_reuse_operation_db.py
# Chunk 1.5b against real PostGIS: an engineer reuses a live pole in a
# design by hand (operation REUSE_ASSET) and can stop (RELEASE_ASSET).
# The reference is a design_asset_refs row (MANUAL); it is tracked by the
# operation log, so undo/redo restore it exactly; the BOQ lists the pole as
# existing and not purchased. Refusals: duplicate, retired, not a pole,
# another tenant's asset.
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

from app.modules.design import boq_service, operations, service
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


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    S["design"] = await ref.new_design(db, out.people["engineer"], "REF manual reuse")
    return out


async def op(db, fx, **body):
    d = await service.load_design(db, T, str(S["design"]))
    return await operations.apply_operation(db, T, fx.people["engineer"], d, body)


async def reused(db) -> list[str]:
    d = await service.load_design(db, T, str(S["design"]))
    return [r["asset_code"] for r in await service.reuses(db, T, d)]


async def reused_lines(db) -> list[dict]:
    return [q for q in await boq_service.quantities(db, T, S["design"]) if q["item"] == "Pole (reused from the network)"]


async def test_reusing_a_live_pole_references_it_and_is_not_bought(db, fx):
    out = await op(db, fx, op="REUSE_ASSET", asset_id=str(fx.pole))
    assert out["operation"]["label"] == "Reuse REF-POLE-EX1"
    row = (await db.execute(text("SELECT asset_id, change_kind, match_method FROM design_asset_refs WHERE design_id = :d"),
                            {"d": S["design"]})).one()
    assert (row.asset_id, row.change_kind, row.match_method) == (fx.pole, "REUSE", "MANUAL")
    assert await reused(db) == ["REF-POLE-EX1"]
    [line] = await reused_lines(db)
    assert line["quantity"] == 1 and line["purchase"] is False
    # nothing was created for it: no design pole
    assert (await db.execute(text("SELECT count(*) FROM net_assets WHERE design_id = :d AND asset_type = 'POLE'"),
                             {"d": S["design"]})).scalar_one() == 0


async def test_undo_and_redo_restore_the_reference_exactly(db, fx):
    d = await service.load_design(db, T, str(S["design"]))
    await operations.undo(db, T, fx.people["engineer"], d)
    assert await reused(db) == [] and await reused_lines(db) == []
    await operations.redo(db, T, fx.people["engineer"], await service.load_design(db, T, str(S["design"])))
    assert await reused(db) == ["REF-POLE-EX1"]


@pytest.mark.parametrize("case", ["duplicate", "retired", "not a pole", "other tenant", "not live"])
async def test_reuse_refusals(db, fx, case):
    asset, expected = {"duplicate": (fx.pole, 409), "retired": (fx.pole, 409), "not a pole": (fx.closure, 422),
                       "other tenant": (fx.pole_b, 404), "not live": (None, 404)}[case]
    sp = await db.begin_nested()
    try:
        if case == "retired":
            await db.execute(text("DELETE FROM design_asset_refs WHERE design_id = :d"), {"d": S["design"]})
            await db.execute(text("UPDATE net_assets SET lifecycle_status = 'RETIRED' WHERE id = :p"), {"p": fx.pole})
        if case == "not live":
            asset = (await db.execute(text("""
                INSERT INTO net_assets (tenant_id, design_id, asset_code, asset_type, geom, lifecycle_status, creation_method, attributes)
                VALUES (:t, :d, 'REF-DESIGN-POLE', 'POLE', ST_SetSRID(ST_MakePoint(3.43, 6.45), 4326), 'DESIGNED', 'MANUAL', '{}')
                RETURNING id
            """), {"t": T, "d": S["design"]})).scalar_one()                  # a design row, not the live network
        with pytest.raises(HTTPException) as exc:
            await op(db, fx, op="REUSE_ASSET", asset_id=str(asset))
        assert exc.value.status_code == expected, exc.value.detail
    finally:
        await sp.rollback()


async def test_stop_reusing_removes_the_reference(db, fx):
    out = await op(db, fx, op="RELEASE_ASSET", asset_id=str(fx.pole))
    assert out["operation"]["label"] == "Stop reusing REF-POLE-EX1"
    assert await reused(db) == [] and await reused_lines(db) == []
    with pytest.raises(HTTPException) as exc:
        await op(db, fx, op="RELEASE_ASSET", asset_id=str(fx.pole))
    assert exc.value.status_code == 404
