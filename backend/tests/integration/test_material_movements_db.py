# ============================================================
# OPSYN — tests/integration/test_material_movements_db.py
# Chunk 4.2 against real PostGIS (migration 0128, DC-36, DC-37): material issued to and returned from a construction
# package, reconciled per released BOQ line as issued − returned − installed.
#   - issue/return only against a purchased line of the package's released baseline; never for reused live plant;
#     whole numbers for items counted each; a retried submission (same client op id) returns the first record
#   - a return can't exceed what is issued and not yet returned
#   - DC-37: a bulk-priced cable's baseline carries the length class's minimum spare; the spare is issued, not installed:
#     installed (and the as-built BOQ) count installed metres only, and unreturned material shows as unaccounted
#   - after acceptance nothing more is issued, but leftovers can still be returned
#   - tenant B sees none of it (opsyn_app + RLS); a cross-tenant line reference is refused by the composite FK
# Lengths are checked against WGS84 geodesic lengths computed in the test (tests/integration/geodesy.py).
# ============================================================

import os
from decimal import Decimal

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.catalogue import service as cat
from app.modules.deployment import materials, quantities
from app.modules.deployment import service as deployment
from app.modules.design import operations, service
from scripts import seed_fttx_reference as ref
from tests.integration.field_helpers import OVERRIDE, inspector, pass_final_inspection, pass_required_tests
from tests.integration.geodesy import CM, geodesic_m

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
S: dict = {}
SPARE = Decimal("20")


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


async def move(db, fx, line: str, kind: str, q, op_id=None, who=None):
    return await materials.record(db, T, who or fx.people["admin"], await load(db), S["ids"][line], kind, q,
                                  f"{kind.lower()} {q}", op_id)


async def refused(db, coro, code: int, needle: str = "") -> None:
    sp = await db.begin_nested()
    try:
        with pytest.raises(HTTPException) as exc:
            await coro
        assert exc.value.status_code == code and needle in exc.value.detail, exc.value.detail
    finally:
        await sp.rollback()


async def mat(db, line: str) -> dict:
    out = await quantities.reconcile(db, T, await load(db))
    row = next(ln for ln in out["lines"] if ln["id"] == S["ids"][line])
    return row


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    await db.execute(text("UPDATE projects SET ticket_number = 'PRJ-2026-0042' WHERE id = :p"), {"p": ref.PROJECT_A})
    S["design"] = await ref.new_design(db, eng, "REF materials")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.002

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    S["fdt"] = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    S["fat"] = (await op(op="ADD_ASSET", asset_type="FAT", lng=x + 0.0006, lat=y + 0.0006))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
             **{"from": {"asset_id": S["fdt"]}, "to": {"asset_id": S["fat"]}})
    await op(op="REUSE_ASSET", asset_id=str(out.pole))
    S["cable"] = (await db.execute(text("SELECT id FROM net_cables WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    S["route_m"] = geodesic_m((await db.execute(text("SELECT ST_AsGeoJSON(geom)::json FROM net_cables WHERE id = :c"),
                                                {"c": S["cable"]})).scalar_one()["coordinates"])
    bulk = (await cat.create_product(db, T, admin, {"product_code": "PM-B2B-BULK", "product_name": "B2B 12f drum",
                                                    "unit": "m", "standard_cost": "100"}))["id"]
    await cat.create_length_class(db, T, admin, {"cable_category": "BOX_TO_BOX", "fiber_count": 12, "max_length_m": None,
                                                 "min_spare_m": str(SPARE), "product_id": bulk})
    fat_p = (await cat.create_product(db, T, admin, {"product_code": "PM-FAT", "product_name": "FAT 1:8", "unit": "each",
                                                     "standard_cost": "25000"}))["id"]
    await cat.create_mapping(db, T, admin, {"feature_kind": "asset", "feature_type": "FAT", "product_id": fat_p})
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    await deployment.deploy(db, T, admin, await load(db), None)
    all_lines = (await quantities.reconcile(db, T, await load(db)))["lines"]
    lines = {ln["code"]: ln for ln in all_lines if ln["kind"] == "priced"}
    lines.update({ln["line_key"]: ln for ln in all_lines if ln["kind"] == "engineering"})
    S["ids"] = {"bulk": lines["PM-B2B-BULK"]["id"], "fat": lines["PM-FAT"]["id"], "pole": lines["ref|REUSE|POLE"]["id"]}
    S["lines"] = lines
    return out


async def test_the_bulk_line_carries_the_spare_and_nothing_is_issued_yet(db, fx):
    bulk = S["lines"]["PM-B2B-BULK"]
    assert bulk["rule"] == "length_class:bulk"
    assert abs(float(bulk["baseline"]) - (S["route_m"] + float(SPARE))) <= CM            # route + minimum spare
    assert bulk["materials"] == {"issued": "0.000", "returned": "0.000", "installed": "0.000", "unaccounted": "0.000"}
    assert S["lines"]["ref|REUSE|POLE"]["materials"] is None                                  # standing plant


async def test_issue_is_checked_and_a_retry_returns_the_first_record(db, fx):
    first = await move(db, fx, "bulk", "ISSUE", "120", op_id="pm-issue-1")
    again = await move(db, fx, "bulk", "ISSUE", "120", op_id="pm-issue-1")
    assert again == first
    assert (await db.execute(text("SELECT count(*) FROM material_movements WHERE client_op_id = 'pm-issue-1'"))).scalar_one() == 1
    await move(db, fx, "fat", "ISSUE", "1")
    await refused(db, move(db, fx, "fat", "ISSUE", "1.5"), 422, "whole numbers")
    await refused(db, move(db, fx, "fat", "ISSUE", "0"), 422, "more than 0")
    await refused(db, move(db, fx, "fat", "ISSUE", "abc"), 422, "must be a number")
    await refused(db, move(db, fx, "pole", "ISSUE", "1"), 422, "existing plant")
    await refused(db, materials.record(db, T, fx.people["admin"], await load(db), "00000000-0000-4000-8000-000000000000",
                                       "ISSUE", "1"), 404, "not in")
    b = (await mat(db, "bulk"))["materials"]
    assert (b["issued"], b["returned"], b["installed"], b["unaccounted"]) == ("120.000", "0.000", "0.000", "120.000")


async def test_a_return_cannot_exceed_what_is_out(db, fx):
    await refused(db, move(db, fx, "fat", "RETURN", "2"), 409, "Only 1 each")
    await move(db, fx, "bulk", "RETURN", "10")
    await refused(db, move(db, fx, "bulk", "RETURN", "110.001"), 409, "Only 110")


async def test_installed_excludes_the_spare_and_unaccounted_reconciles(db, fx):
    admin = fx.people["admin"]
    items = [{"kind": "asset", "id": str(S["fdt"])}, {"kind": "asset", "id": str(S["fat"])}, {"kind": "cable", "id": str(S["cable"])}]
    await deployment.advance(db, T, admin, await load(db), items, "install", None)
    await pass_required_tests(db, T, admin, await load(db), items)
    assert not (await deployment.advance(db, T, admin, await load(db), items, "verify", None, OVERRIDE))["refused"]
    b = await mat(db, "bulk")
    # DC-37: installed metres only -- the designed route here (no field length captured), not route + spare
    assert abs(float(b["reported"]) - S["route_m"]) <= CM and b["reported"] == b["verified"]
    m = b["materials"]
    assert m["installed"] == b["reported"]
    expected = Decimal("110") - Decimal(m["installed"])                                       # issued 120, returned 10
    assert Decimal(m["unaccounted"]) == expected
    f = (await mat(db, "fat"))["materials"]
    assert (f["issued"], f["installed"], f["unaccounted"]) == ("1.000", "1.000", "0.000")
    S["left"] = expected


async def test_after_acceptance_only_returns_and_the_spare_shows_against_the_baseline(db, fx):
    await pass_final_inspection(db, T, await inspector(db, T, fx.people["admin"]), await load(db))
    await deployment.accept_asbuilt(db, T, fx.people["admin"], await load(db))
    b = await mat(db, "bulk")
    assert b["accepted"] == b["verified"]                                     # the as-built BOQ: installed metres only
    assert abs(float(b["difference"]) + float(SPARE)) <= CM                  # the spare wasn't installed
    await refused(db, move(db, fx, "bulk", "ISSUE", "5"), 409, "no longer in construction")
    lost = Decimal("5")
    await move(db, fx, "bulk", "RETURN", str(S["left"] - lost))              # what came back; 5 m is missing
    m = (await mat(db, "bulk"))["materials"]
    assert Decimal(m["unaccounted"]) == lost
    listed = await materials.listing(db, T, await load(db))
    assert [x["kind"] for x in listed] == ["ISSUE", "ISSUE", "RETURN", "RETURN"]


async def test_tenant_b_sees_nothing_and_cannot_reference_a_line(db, fx):
    sp = await db.begin_nested()
    try:
        await db.execute(text("SET LOCAL ROLE opsyn_app"))
        await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(ref.TENANT_B)})
        assert (await db.execute(text("SELECT count(*) FROM material_movements"))).scalar_one() == 0
        dep = (await db.execute(text("SELECT count(*) FROM deployments"))).scalar_one()
        assert dep == 0
    finally:
        await sp.rollback()
        await db.execute(text("RESET ROLE"))
    sp = await db.begin_nested()
    try:
        dep_id = (await db.execute(text("SELECT id FROM deployments WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
        with pytest.raises(DBAPIError, match="material_movement_(package|line)_fkey"):
            await db.execute(text("""
                INSERT INTO material_movements (tenant_id, deployment_id, boq_item_id, kind, quantity, unit)
                VALUES (:t, :dep, CAST(:i AS uuid), 'ISSUE', 1, 'each')
            """), {"t": ref.TENANT_B, "dep": dep_id, "i": S["ids"]["fat"]})
    finally:
        await sp.rollback()
