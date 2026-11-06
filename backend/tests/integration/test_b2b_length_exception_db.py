# ============================================================
# OPSYN — tests/integration/test_b2b_length_exception_db.py
# Decision DC-15 (docs/reports/module-restructuring/chunk-0.8.md) against
# real PostGIS: an over-length box-to-box cable
#   - undocumented                               → ERROR B2B_TOO_LONG, submission refused
#   - documented by the engine (length_exception)→ WARNING B2B_LENGTH_EXCEPTION, submittable
#   - documented, then redrawn longer by hand    → ERROR again (the exception covers only
#                                                  the documented length)
# The documented attributes are written as the engine adapter writes them
# (tests/unit/test_adapter_b2b_length_exception.py proves that mapping).
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import json
import os

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.design import operations, service, validation_service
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


async def b2b_findings(db, design_id):
    d = await service.load_design(db, T, str(design_id))
    result = await validation_service.validate(db, T, d)
    rows = (await db.execute(text("""
        SELECT severity, code, metadata FROM design_validation_issues
        WHERE design_id = :d AND code IN ('B2B_TOO_LONG', 'B2B_LENGTH_EXCEPTION')
    """), {"d": design_id})).all()
    return result["summary"], [(r.severity, r.code, r.metadata) for r in rows]


async def length_m(db):
    return float((await db.execute(text("SELECT length_m FROM net_cables WHERE id = :c"), {"c": S["cable"]})).scalar_one())


async def test_an_undocumented_over_length_hop_is_an_error(db, fx):
    eng = fx.people["engineer"]
    d = await service.load_design(db, T, str(await ref.new_design(db, eng, "REF B2B exception")))
    op = lambda **b: operations.apply_operation(db, T, eng, d, b)  # noqa: E731
    fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=ref.X0 + 0.0001, lat=ref.Y0 + ref.D + 0.00004))["operation"]["asset_id"]
    fat = (await op(op="ADD_ASSET", asset_type="FAT", lng=ref.X0 + 0.0029, lat=ref.Y0 + ref.D + 0.00004))["operation"]["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
    S["design"] = d.id
    S["cable"] = (await db.execute(text("SELECT id FROM net_cables WHERE design_id = :d AND cable_category = 'BOX_TO_BOX'"),
                                   {"d": d.id})).scalar_one()
    assert await length_m(db) > 251                                   # ~310 m along Ref Street 1
    _summary, findings = await b2b_findings(db, d.id)
    assert [(s, c) for s, c, _ in findings] == [("ERROR", "B2B_TOO_LONG")]
    with pytest.raises(HTTPException) as exc:
        await approval.submit_design(db, T, eng, await service.load_design(db, T, str(d.id)), None)
    assert exc.value.status_code == 422


async def test_a_documented_engine_exception_is_a_reviewable_warning(db, fx):
    length = await length_m(db)
    documented = {"length_exception": True, "length_limit_m": 250.0, "length_excess_m": round(length - 250.0, 2),
                  "exception_cost_estimate": 1234.5}
    await db.execute(text("UPDATE net_cables SET attributes = attributes || CAST(:a AS jsonb) WHERE id = :c"),
                     {"a": json.dumps(documented), "c": S["cable"]})
    summary, findings = await b2b_findings(db, S["design"])
    assert [(s, c) for s, c, _ in findings] == [("WARNING", "B2B_LENGTH_EXCEPTION")]
    meta = findings[0][2]
    assert meta["limit_m"] == 250.0 and meta["excess_m"] == documented["length_excess_m"] and meta["cost_estimate"] == 1234.5
    assert summary["errors"] == 0, summary


async def test_redrawing_a_documented_hop_longer_is_an_error_again(db, fx):
    d = await service.load_design(db, T, str(S["design"]))
    before = await length_m(db)
    detour = [[ref.X0 + 0.0001, ref.Y0 + ref.D + 0.00004], [ref.X0 + 0.0015, ref.Y0 + ref.D + 0.0008],
              [ref.X0 + 0.0029, ref.Y0 + ref.D + 0.00004]]
    await operations.apply_operation(db, T, fx.people["engineer"], d,
                                     {"op": "EDIT_CABLE_GEOM", "id": str(S["cable"]), "coordinates": detour})
    after = await length_m(db)
    assert after > before + 20, (before, after)                        # well past documented length + tolerance
    attrs = (await db.execute(text("SELECT attributes FROM net_cables WHERE id = :c"), {"c": S["cable"]})).scalar_one()
    assert attrs["length_exception"] is True                           # the edit kept the documented exception
    _summary, findings = await b2b_findings(db, S["design"])
    assert [(s, c) for s, c, _ in findings] == [("ERROR", "B2B_TOO_LONG")]
    await operations.undo(db, T, fx.people["engineer"], d)
    _summary, findings = await b2b_findings(db, S["design"])
    assert [(s, c) for s, c, _ in findings] == [("WARNING", "B2B_LENGTH_EXCEPTION")]


async def test_the_documented_design_can_be_submitted_for_sign_off(db, fx):
    d = await service.load_design(db, T, str(S["design"]))
    r = await approval.submit_design(db, T, fx.people["engineer"], d, "Exception for sign-off")
    assert r["status"] == "PENDING" and r["payload"]["validation"]["warnings"] >= 1
    assert (await service.load_design(db, T, str(S["design"]))).status == "UNDER_REVIEW"
