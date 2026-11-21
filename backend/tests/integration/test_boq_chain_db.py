# ============================================================
# OPSYN — tests/integration/test_boq_chain_db.py
# Chunk 2.6 against real PostGIS (migration 0119): the master / child chain.
#   - the project's first BOQ is the master {project}-MBOQ-0001; once one is
#     approved, each later BOQ is a complete child of the latest approved one
#     ({project}-BOQ-000k), with a parent link; numbers never reused
#   - children are priced at today's catalogue rates (DC-22, extended)
#   - the changes against the parent: priced (quantity, rate, total) and
#     engineering lines, and the amount
#   - approval = release: released_at/by set, and holders of boq.receive are
#     notified; a rejected BOQ keeps its number and is never the parent
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.catalogue import service as cat
from app.modules.design import boq_baseline, operations, service
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
S: dict = {}
PRJ = "PRJ-2026-0042"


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
    admin, eng = out.people["admin"], out.people["engineer"]
    await db.execute(text("UPDATE projects SET ticket_number = :n WHERE id = :p"), {"n": PRJ, "p": ref.PROJECT_A})
    S["design"] = await ref.new_design(db, eng, "REF BOQ chain")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.002
    fdt = (await op(db, out, op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    fats = [(await op(db, out, op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + d))["asset_id"] for d in (0.0008, 0.0015)]
    S["fat2"] = fats[1]
    for a, b in ((fdt, fats[0]), (fats[0], fats[1])):
        await op(db, out, op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
                 **{"from": {"asset_id": a}, "to": {"asset_id": b}})
    S["fat"] = (await cat.create_product(db, T, admin, {"product_code": "CH-FAT", "product_name": "Chain FAT", "unit": "each",
                                                        "standard_cost": "29547"}))["id"]
    await cat.create_mapping(db, T, admin, {"feature_kind": "asset", "feature_type": "FAT", "product_id": S["fat"]})
    # the engineer's role receives released BOQs (granted by the admin)
    await db.execute(text("""
        INSERT INTO role_feature_overrides (tenant_id, role_id, feature_key, is_granted) VALUES (:t, :r, 'boq.receive', true)
    """), {"t": T, "r": eng.role_id})
    return out


async def approve(db, fx, request_id):
    for _ in range(2):
        await approval.decide(db, T, fx.people["admin"], str(request_id), "APPROVE", None)


async def approve_design(db, fx):
    r = await approval.submit_design(db, T, fx.people["engineer"], await load(db), None)
    await approve(db, fx, r["id"])


async def submit_boq(db, fx) -> dict:
    b = await approval.submit_boq(db, T, fx.people["engineer"], await load(db), None)
    return await boq_baseline.baseline(db, T, b["id"])


async def test_the_first_boq_is_the_master_and_approval_releases_it(db, fx):
    await approve_design(db, fx)
    master = await submit_boq(db, fx)
    assert (master["boq_number"], master["role"], master["sequence"]) == (f"{PRJ}-MBOQ-0001", "master", 1)
    await approve(db, fx, master["approval_request_id"])
    row = (await db.execute(text("SELECT released_at, released_by FROM project_boq WHERE id = :b"), {"b": master["id"]})).one()
    assert row.released_at is not None and row.released_by == fx.people["admin"].id
    note = (await db.execute(text("""
        SELECT title FROM notifications WHERE recipient_id = :u AND title LIKE 'BOQ released:%'
    """), {"u": fx.people["engineer"].id})).scalars().all()
    assert note == [f"BOQ released: {PRJ}-MBOQ-0001"]
    S["master"] = master


async def test_an_adjusted_design_gives_a_complete_child_at_todays_rates(db, fx):
    await cat.update_product(db, T, fx.people["admin"], S["fat"], {"standard_cost": "31000"})
    await approval.reopen(db, T, fx.people["engineer"], await load(db))
    fat3 = (await op(db, fx, op="ADD_ASSET", asset_type="FAT", lng=ref.X0 - 0.003, lat=ref.Y0 - 0.0003))["asset_id"]
    await op(db, fx, op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
             **{"from": {"asset_id": S["fat2"]}, "to": {"asset_id": fat3}})
    await approve_design(db, fx)
    child = await submit_boq(db, fx)
    assert (child["boq_number"], child["role"]) == (f"{PRJ}-BOQ-0002", "child")
    fat = next(ln for ln in child["lines"] if ln["code"] == "CH-FAT")
    assert (fat["quantity"], fat["rate"], fat["total"]) == ("3.000", "31000.00", "93000.00")   # complete, today's rate
    ch = await boq_baseline.chain(db, T, child["id"])
    assert ch["parent"]["boq_number"] == f"{PRJ}-MBOQ-0001"
    [p] = ch["changes"]["priced"]
    assert (p["kind"], Decimal(p["before"]), Decimal(p["after"]), p["rate_before"], p["rate_after"]) == (
        "changed", 2, 3, "29547.00", "31000.00")
    assert (Decimal(p["total_before"]), Decimal(p["total_after"])) == (Decimal("59094.00"), Decimal("93000.00"))
    assert Decimal(ch["changes"]["amount_change"]) == Decimal("33906.00")
    eng = {e["item"]: e for e in ch["changes"]["engineering"]}
    assert Decimal(eng["FAT"]["before"]) == 2 and Decimal(eng["FAT"]["after"]) == 3
    assert any("cable" in k.lower() for k in eng)                                          # the new cable shows too
    S["child"] = child


async def test_a_rejected_child_keeps_its_number_and_is_never_a_parent(db, fx):
    await approval.decide(db, T, fx.people["admin"], S["child"]["approval_request_id"], "REJECT", "rate check")
    again = await submit_boq(db, fx)
    assert again["boq_number"] == f"{PRJ}-BOQ-0003"                                          # 0002 is not reused
    ch = await boq_baseline.chain(db, T, again["id"])
    assert ch["parent"]["boq_number"] == f"{PRJ}-MBOQ-0001"                                  # the rejected one is skipped
    await approve(db, fx, again["approval_request_id"])
    members = [(m["boq_number"], m["status"]) for m in ch["members"]]
    assert members[:2] == [(f"{PRJ}-MBOQ-0001", "approved"), (f"{PRJ}-BOQ-0002", "rejected")]
    rows = await boq_baseline.list_baselines(db, T, q="REF BOQ chain")
    assert {(r["boq_number"], r["role"], r["parent_number"]) for r in rows} == {
        (f"{PRJ}-MBOQ-0001", "master", None), (f"{PRJ}-BOQ-0002", "child", f"{PRJ}-MBOQ-0001"),
        (f"{PRJ}-BOQ-0003", "child", f"{PRJ}-MBOQ-0001")}


async def test_numbers_and_parents_are_kept_by_the_database(db, fx):
    sp = await db.begin_nested()
    try:
        with pytest.raises(DBAPIError) as exc:
            await db.execute(text("UPDATE project_boq SET sequence = 1 WHERE id = :b"), {"b": S["child"]["id"]})
        assert "uq_project_boq_sequence" in str(exc.value.orig)
    finally:
        await sp.rollback()
    sp = await db.begin_nested()
    try:
        with pytest.raises(DBAPIError) as exc:
            await db.execute(text("UPDATE project_boq SET parent_boq_id = NULL WHERE id = :b"), {"b": S["child"]["id"]})
        assert "ck_project_boq_parent" in str(exc.value.orig)
    finally:
        await sp.rollback()
