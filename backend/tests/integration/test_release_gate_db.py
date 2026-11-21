# ============================================================
# OPSYN — tests/integration/test_release_gate_db.py
# Chunk 2.8 against real PostGIS: release compatibility on approved BOQs.
#   - estimates are allowed before approval (the working-set BOQ prices fine)
#   - with the design version and its BOQ approved, the gate allows release and
#     names the baseline that is released (number, content hash, version)
#   - every mismatch refuses release with a named reason, and deploy() answers
#     409 with it: no frozen baseline; a baseline that isn't approved; a
#     baseline bound to a design version other than the current one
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
from app.modules.catalogue import service as cat
from app.modules.deployment import service as deployment
from app.modules.design import boq_pricing, operations, service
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


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    S["design"] = await ref.new_design(db, eng, "REF release gate")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.002

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    fat = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12, **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
    pid = (await cat.create_product(db, T, admin, {"product_code": "RG-FAT", "product_name": "Gate FAT", "unit": "each",
                                                   "standard_cost": "1000"}))["id"]
    await cat.create_mapping(db, T, admin, {"feature_kind": "asset", "feature_type": "FAT", "product_id": pid})
    return out


async def approve(db, fx, rid):
    for _ in range(2):
        await approval.decide(db, T, fx.people["admin"], str(rid), "APPROVE", None)


async def test_estimates_are_allowed_before_any_approval(db, fx):
    priced = await boq_pricing.priced_working_set(db, T, S["design"])
    assert priced["amount"] == "1000.00"                                         # the working BOQ prices fine
    g = await approval.gate(db, T, await load(db))
    assert not g["can_deploy"] and g["baseline"] is None
    assert g["reasons"] == ["The design version is not approved", "Its BOQ is not approved"]


async def test_the_approved_design_and_its_approved_baseline_release(db, fx):
    d = await approval.submit_design(db, T, fx.people["engineer"], await load(db), None)
    await approve(db, fx, d["id"])
    b = await approval.submit_boq(db, T, fx.people["engineer"], await load(db), None)
    await approve(db, fx, b["id"])
    design = await load(db)
    g = await approval.gate(db, T, design)
    row = (await db.execute(text("SELECT id, boq_number, content_hash FROM project_boq WHERE approval_request_id = :r"),
                            {"r": b["id"]})).one()
    cur = (await db.execute(text("SELECT version_no FROM design_versions WHERE id = :v"), {"v": design.current_version_id})).scalar_one()
    assert g["can_deploy"] and g["reasons"] == []
    assert g["baseline"] == {"id": str(row.id), "boq_number": row.boq_number, "content_hash": row.content_hash, "version_no": cur,
                             "amount": "1000.00", "currency": "NGN"}
    S["boq_request"], S["baseline"] = b["id"], row.id


async def refused(db, fx, reason: str):
    design = await load(db)
    g = await approval.gate(db, T, design)
    assert not g["can_deploy"] and not g["boq_approved"] and reason in g["reasons"], g["reasons"]
    with pytest.raises(HTTPException) as exc:
        await deployment.deploy(db, T, fx.people["admin"], design, "e2e gate check")
    assert exc.value.status_code == 409 and reason in exc.value.detail


async def test_no_frozen_baseline_refuses_release(db, fx):
    sp = await db.begin_nested()
    try:
        await db.execute(text("UPDATE project_boq SET approval_request_id = NULL WHERE id = :b"), {"b": S["baseline"]})
        await refused(db, fx, "Its approved BOQ has no frozen baseline")
    finally:
        await sp.rollback()


async def test_a_baseline_that_is_not_approved_refuses_release(db, fx):
    sp = await db.begin_nested()
    try:
        await db.execute(text("UPDATE project_boq SET boq_status = 'submitted' WHERE id = :b"), {"b": S["baseline"]})
        number = (await db.execute(text("SELECT boq_number FROM project_boq WHERE id = :b"), {"b": S["baseline"]})).scalar_one()
        await refused(db, fx, f"Its BOQ baseline {number} is submitted, not approved")
    finally:
        await sp.rollback()


async def test_a_baseline_for_another_version_refuses_release(db, fx):
    design = await load(db)
    cur = (await db.execute(text("SELECT version_no FROM design_versions WHERE id = :v"), {"v": design.current_version_id})).scalar_one()
    sp = await db.begin_nested()
    try:
        other = (await db.execute(text("""
            INSERT INTO design_versions (id, tenant_id, design_id, version_no, creation_method, label)
            VALUES (gen_random_uuid(), :t, :d, :n, 'MANUAL', 'another version') RETURNING id
        """), {"t": T, "d": design.id, "n": cur + 50})).scalar_one()
        await db.execute(text("UPDATE project_boq SET design_version_id = :o WHERE id = :b"), {"o": other, "b": S["baseline"]})
        number = (await db.execute(text("SELECT boq_number FROM project_boq WHERE id = :b"), {"b": S["baseline"]})).scalar_one()
        await refused(db, fx, f"Its approved BOQ {number} is for version {cur + 50}, not the current version {cur}")
    finally:
        await sp.rollback()
    g = await approval.gate(db, T, await load(db))                              # restored: releasable again
    assert g["can_deploy"]
