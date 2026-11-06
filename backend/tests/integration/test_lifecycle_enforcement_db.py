# ============================================================
# OPSYN — tests/integration/test_lifecycle_enforcement_db.py
# Chunk 1.1 against real PostGIS: bulk lifecycle moves of a design's
# working set follow network/lifecycle.TRANSITIONS. An illegal move is
# refused (409) and changes nothing; it used to write the state anyway.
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

from app.modules.approval import service as approval
from app.modules.design import operations, service
from app.modules.network.lifecycle import can_transition
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A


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
async def design(db):
    fx = await ref.build(db)
    eng = fx.people["engineer"]
    d = await service.load_design(db, T, str(await ref.new_design(db, eng, "REF lifecycle enforcement")))
    op = lambda **b: operations.apply_operation(db, T, eng, d, b)  # noqa: E731
    fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=ref.X0 + 0.0003, lat=ref.Y0 + ref.D + 0.00004))["operation"]["asset_id"]
    fat = (await op(op="ADD_ASSET", asset_type="FAT", lng=ref.X0 + 0.0009, lat=ref.Y0 + ref.D + 0.00004))["operation"]["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
    return d


async def states(db, design_id) -> dict:
    rows = (await db.execute(text("""
        SELECT 'asset' AS k, id, lifecycle_status AS s FROM net_assets WHERE design_id = :d AND deleted_at IS NULL
        UNION ALL SELECT 'cable', id, lifecycle_status FROM net_cables WHERE design_id = :d AND deleted_at IS NULL
        UNION ALL SELECT 'connection', id, lifecycle_status FROM net_connections WHERE design_id = :d AND deleted_at IS NULL
    """), {"d": design_id})).all()
    return {(r.k, r.id): r.s for r in rows}


async def test_an_illegal_bulk_move_is_refused_and_changes_nothing(db, design):
    one = (await db.execute(text("SELECT id FROM net_assets WHERE design_id = :d AND asset_type = 'FAT'"),
                            {"d": design.id})).scalar_one()
    await db.execute(text("UPDATE net_assets SET lifecycle_status = 'CONSTRUCTION' WHERE id = :i"), {"i": one})
    before = await states(db, design.id)
    assert not can_transition("CONSTRUCTION", "DESIGNED")
    with pytest.raises(HTTPException) as exc:
        await approval.set_lifecycle(db, design.id, "DESIGNED")
    assert exc.value.status_code == 409 and "CONSTRUCTION" in exc.value.detail
    assert await states(db, design.id) == before
    await db.execute(text("UPDATE net_assets SET lifecycle_status = 'DESIGNED' WHERE id = :i"), {"i": one})


async def test_legal_bulk_moves_reach_every_row(db, design):
    for target in ("UNDER_REVIEW", "DESIGNED", "UNDER_REVIEW", "APPROVED", "DESIGNED"):   # submit, withdraw, submit, approve, reopen
        await approval.set_lifecycle(db, design.id, target)
        assert set((await states(db, design.id)).values()) == {target}, target
