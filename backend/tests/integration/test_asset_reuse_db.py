# ============================================================
# OPSYN — tests/integration/test_asset_reuse_db.py
# Chunk 1.4 against real PostGIS: a design REUSES an existing live pole
# through design_asset_refs (migration 0112) instead of copying it.
#   - the reference survives version save / restore
#   - a reused pole that is retired is a validation ERROR, and release and
#     handover are refused (re-checked at both)
#   - references stay in-tenant (key + RLS) and pin the live pole (no hard delete)
# The engine path (auto design writes the reference) is proven by
# test_reference_journey_db.py; here the reference is written as that writer
# writes it, on a small hand-built design.
# ============================================================

import os

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.deployment import service as deployment
from app.modules.design import operations, service, validation_service, versions
from tests.integration.field_helpers import install_and_verify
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
    return await ref.build(db)


async def load(db, design_id):
    return await service.load_design(db, T, str(design_id))


async def refs(db, design_id) -> list:
    return list((await db.execute(text("SELECT asset_id FROM design_asset_refs WHERE design_id = :d"),
                                  {"d": design_id})).scalars())


async def set_pole(db, fx, status_):
    await db.execute(text("UPDATE net_assets SET lifecycle_status = :s WHERE id = :p"), {"s": status_, "p": fx.pole})


async def test_a_design_reuses_the_live_pole_and_versions_keep_it(db, fx):
    eng = fx.people["engineer"]
    d = await load(db, await ref.new_design(db, eng, "REF reuse rules"))
    op = lambda **b: operations.apply_operation(db, T, eng, d, b)  # noqa: E731
    fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=ref.X0 + 0.0003, lat=ref.Y0 + ref.D + 0.00004))["operation"]["asset_id"]
    fat = (await op(op="ADD_ASSET", asset_type="FAT", lng=ref.X0 + 0.0009, lat=ref.Y0 + ref.D + 0.00004))["operation"]["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
    await db.execute(text("""
        INSERT INTO design_asset_refs (tenant_id, design_id, asset_id, change_kind, match_method, match_distance_m)
        VALUES (:t, :d, :p, 'REUSE', 'MANUAL', 0)
    """), {"t": T, "d": d.id, "p": fx.pole})
    S["design"] = d.id
    saved = await versions.save(db, T, eng, await load(db, d.id), "with the reused pole")
    await db.execute(text("DELETE FROM design_asset_refs WHERE design_id = :d"), {"d": d.id})
    assert await refs(db, d.id) == []
    await versions.restore(db, T, eng, await load(db, d.id), saved["saved"]["version_no"])
    assert await refs(db, d.id) == [fx.pole]


async def test_a_retired_reused_pole_is_an_error_and_blocks_release(db, fx):
    eng, admin = fx.people["engineer"], fx.people["admin"]
    d = await load(db, S["design"])
    assert (await validation_service.validate(db, T, d))["summary"]["errors"] == 0
    r = await approval.submit_design(db, T, eng, d, None)
    for _ in range(2):
        await approval.decide(db, T, admin, r["id"], "APPROVE", None)
    b = await approval.submit_boq(db, T, eng, await load(db, d.id), None)
    for _ in range(2):
        await approval.decide(db, T, admin, b["id"], "APPROVE", None)
    reused_lines = [q for q in b["payload"]["quantities"] if q["item"] == "Pole (reused from the network)"]
    assert reused_lines and reused_lines[0]["purchase"] is False

    await set_pole(db, fx, "RETIRED")
    found = await validation_service.run_checks(db, T, await load(db, d.id))
    assert any(i["code"] == "REUSED_ASSET_GONE" and "retired" in i["message"] for i in found), found
    with pytest.raises(HTTPException) as exc:
        await deployment.deploy(db, T, admin, await load(db, d.id), None)
    assert exc.value.status_code == 409 and "REF-POLE-EX1 is retired" in exc.value.detail
    await set_pole(db, fx, "ACTIVE")


async def test_handover_rechecks_the_reused_pole(db, fx):
    admin = fx.people["admin"]
    d = await load(db, S["design"])
    await deployment.deploy(db, T, admin, d, None)
    items = [{"kind": r.kind, "id": r.id} for r in (await db.execute(text("""
        SELECT 'asset' AS kind, id::text AS id FROM net_assets WHERE design_id = :d AND deleted_at IS NULL
        UNION ALL SELECT 'cable', id::text FROM net_cables WHERE design_id = :d AND deleted_at IS NULL
    """), {"d": d.id})).all()]
    await install_and_verify(db, T, admin, await load(db, d.id), items)          # 3.4: tests + evidence, then verify
    await set_pole(db, fx, "RETIRED")
    with pytest.raises(HTTPException) as exc:
        await deployment.promote(db, T, admin, await load(db, d.id))
    assert exc.value.status_code == 409 and "hand over" in exc.value.detail
    await set_pole(db, fx, "ACTIVE")
    out = await deployment.promote(db, T, admin, await load(db, d.id))
    assert out["promoted"]["reused"] == 1
    live = (await db.execute(text("""
        SELECT id FROM net_assets WHERE tenant_id = :t AND asset_type = 'POLE' AND design_id IS NULL AND deleted_at IS NULL
          AND ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(:x, :y), 4326)::geography, 1.0)
    """), {"t": T, "x": ref.POLE_AT[0], "y": ref.POLE_AT[1]})).scalars().all()
    assert live == [fx.pole]                                                     # nothing was created for the reuse


async def test_references_stay_in_tenant_and_pin_the_live_pole(db, fx):
    sp = await db.begin_nested()
    try:
        with pytest.raises(DBAPIError) as exc:
            await db.execute(text("""
                INSERT INTO design_asset_refs (tenant_id, design_id, asset_id, change_kind, match_method)
                VALUES (:t, :d, :p, 'REUSE', 'MANUAL')
            """), {"t": T, "d": S["design"], "p": fx.pole_b})
        assert "fk_design_asset_refs_asset" in str(exc.value.orig)
    finally:
        await sp.rollback()
    sp = await db.begin_nested()
    try:
        with pytest.raises(DBAPIError) as exc:
            await db.execute(text("DELETE FROM net_assets WHERE id = :p"), {"p": fx.pole})
        assert "fk_design_asset_refs_asset" in str(exc.value.orig)
    finally:
        await sp.rollback()
    if (await db.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'opsyn_app'"))).first():
        sp = await db.begin_nested()
        try:
            await db.execute(text("SET LOCAL ROLE opsyn_app"))
            for tenant, expected in ((ref.TENANT_B, 0), (T, 1)):
                await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
                n = (await db.execute(text("SELECT count(*) FROM design_asset_refs WHERE asset_id = :p"),
                                      {"p": fx.pole})).scalar_one()
                assert n == expected, (tenant, n)
        finally:
            await sp.rollback()
            await db.execute(text("RESET ROLE"))
