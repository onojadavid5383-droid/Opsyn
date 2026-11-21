# ============================================================
# OPSYN — tests/integration/test_variations_db.py
# Chunk 3.3 against real PostGIS (migration 0123): variation approval.
#   - each submission is measured against the released design: a device moved within / beyond 2 m, a cable whose length
#     changes within / beyond max(5 m, 5 %); substitutions and connection changes are scope changes (always a variation)
#   - within tolerance: accepted directly. Outside: acceptance is refused until a variation is APPROVED
#   - a variation is an approval request (VARIATION) carrying scope, reason, cost and schedule impact, decided in two
#     steps (engineering review, variation approval); a rejected variation keeps the submission blocked and can be
#     replaced by the next revision; a pending or approved one can't be duplicated
#   - a tenant's own tolerances (settings.field_tolerances) apply
#   - variations don't disturb the release gate (design / BOQ requests)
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
from app.modules.deployment import service as deployment
from app.modules.deployment import submissions as sub
from app.modules.design import operations, service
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
    S["design"] = await ref.new_design(db, eng, "REF variations")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.002
    S["xy"] = (x, y)

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    S["fdt"] = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    S["fat"] = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
             **{"from": {"asset_id": S["fdt"]}, "to": {"asset_id": S["fat"]}})
    S["cable"] = (await db.execute(text("SELECT id FROM net_cables WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    await deployment.deploy(db, T, admin, await load(db), None)
    items = [{"kind": "asset", "id": str(S["fdt"])}, {"kind": "asset", "id": str(S["fat"])}, {"kind": "cable", "id": str(S["cable"])}]
    await deployment.advance(db, T, admin, await load(db), items, "install", None)
    return out


def at(dx: float, dy: float = 0.0800 / 100):
    x, y = S["xy"]
    return {"type": "Point", "coordinates": [x + dx, y + dy]}


async def submit(db, fx, kind, target, payload):
    return await sub.submit(db, T, fx.people["engineer"], await load(db), kind, target, payload)


async def test_within_tolerance_is_accepted_directly(db, fx):
    s = await submit(db, fx, "ASSET_POSITION", S["fat"], {"geometry": at(0.000015)})            # ~1.7 m
    assert s["measure"]["measure"] == "moved_m" and s["measure"]["value"] < 2 and s["measure"]["limit"] == 2.0
    assert not s["needs_variation"]
    assert (await sub.accept(db, T, fx.people["admin"], await load(db), s["id"]))["status"] == "ACCEPTED"


async def test_beyond_tolerance_needs_an_approved_variation(db, fx):
    admin = fx.people["admin"]
    s = await submit(db, fx, "ASSET_POSITION", S["fat"], {"geometry": at(0.0001)})               # ~11 m
    assert s["needs_variation"] and s["measure"]["value"] > 10
    with pytest.raises(HTTPException) as exc:
        await sub.accept(db, T, admin, await load(db), s["id"])
    assert exc.value.status_code == 409 and "needs an approved variation" in exc.value.detail
    with pytest.raises(HTTPException) as exc:                                                    # a reason is required
        await sub.raise_variation(db, T, fx.people["engineer"], await load(db), s["id"], " ")
    assert exc.value.status_code == 422
    v = await sub.raise_variation(db, T, fx.people["engineer"], await load(db), s["id"], "Pole moved for a driveway",
                                  "12500.50", 2)
    req = (await db.execute(text("SELECT subject_type, subject_id, status, payload FROM approval_requests WHERE id = :v"),
                            {"v": v["variation"]["id"]})).one()
    assert (req.subject_type, str(req.subject_id), req.status) == ("VARIATION", s["id"], "PENDING")
    assert (req.payload["reason"], req.payload["cost_impact"], req.payload["schedule_impact_days"]) == \
        ("Pole moved for a driveway", "12500.50", 2)
    assert req.payload["measure"]["measure"] == "moved_m" and req.payload["kind"] == "ASSET_POSITION"
    with pytest.raises(HTTPException) as exc:                                                    # one at a time
        await sub.raise_variation(db, T, fx.people["engineer"], await load(db), s["id"], "again")
    assert exc.value.status_code == 409
    with pytest.raises(HTTPException) as exc:                                                    # pending isn't enough
        await sub.accept(db, T, admin, await load(db), s["id"])
    assert "(its variation is pending)" in exc.value.detail
    await approval.decide(db, T, admin, v["variation"]["id"], "APPROVE", None)                   # engineering review
    with pytest.raises(HTTPException):                                                           # still one step to go
        await sub.accept(db, T, admin, await load(db), s["id"])
    await approval.decide(db, T, admin, v["variation"]["id"], "APPROVE", "Agreed")                # variation approval
    assert (await sub.accept(db, T, admin, await load(db), s["id"]))["status"] == "ACCEPTED"


async def test_a_rejected_variation_keeps_it_blocked_and_can_be_replaced(db, fx):
    admin = fx.people["admin"]
    s = await submit(db, fx, "SUBSTITUTION", S["fat"], {"capacity": 16, "reason": "1:8 out of stock"})
    assert s["needs_variation"] and s["measure"] == {"measure": "scope"}
    v1 = await sub.raise_variation(db, T, fx.people["engineer"], await load(db), s["id"], "Use 1:16")
    await approval.decide(db, T, admin, v1["variation"]["id"], "REJECT", "Order the 1:8")
    with pytest.raises(HTTPException) as exc:
        await sub.accept(db, T, admin, await load(db), s["id"])
    assert "(its variation is rejected)" in exc.value.detail
    v2 = await sub.raise_variation(db, T, fx.people["engineer"], await load(db), s["id"], "1:8 unavailable for 6 weeks")
    assert v2["variation"]["revision"] == 2 and v2["variation"]["id"] != v1["variation"]["id"]
    for _ in range(2):
        await approval.decide(db, T, admin, v2["variation"]["id"], "APPROVE", None)
    assert (await sub.accept(db, T, admin, await load(db), s["id"]))["status"] == "ACCEPTED"


async def test_cable_length_tolerance_is_max_of_5_m_and_5_percent(db, fx):
    x, y = S["xy"]
    near = await submit(db, fx, "CABLE_ROUTE", S["cable"],
                        {"geometry": {"type": "LineString", "coordinates": [[x, y], [x + 0.00002, y + 0.0004], [x, y + 0.0008]]}})
    far = await submit(db, fx, "CABLE_ROUTE", S["cable"],
                       {"geometry": {"type": "LineString", "coordinates": [[x, y], [x + 0.0003, y + 0.0004], [x, y + 0.0008]]}})
    for s in (near, far):
        m = s["measure"]
        assert m["measure"] == "length_change_m" and m["limit"] == pytest.approx(max(5.0, m["designed_m"] * 0.05), abs=0.01)
    assert not near["needs_variation"] and far["needs_variation"] and far["measure"]["value"] > far["measure"]["limit"]
    await sub.reject(db, T, fx.people["admin"], await load(db), near["id"], "superseded")
    await sub.reject(db, T, fx.people["admin"], await load(db), far["id"], "superseded")


async def test_within_tolerance_needs_no_variation(db, fx):
    s = await submit(db, fx, "ASSET_POSITION", S["fdt"], {"geometry": at(0.00001, 0.0)})
    with pytest.raises(HTTPException) as exc:
        await sub.raise_variation(db, T, fx.people["engineer"], await load(db), s["id"], "just in case")
    assert exc.value.status_code == 409 and "needs no variation" in exc.value.detail
    await sub.reject(db, T, fx.people["admin"], await load(db), s["id"], "not needed")


async def test_a_tenants_own_tolerance_applies(db, fx):
    await db.execute(text("""
        UPDATE tenants SET settings = jsonb_set(coalesce(settings, '{}'), '{field_tolerances}', CAST(:t AS jsonb)) WHERE id = :id
    """), {"t": json.dumps({"position_m": 20}), "id": T})
    s = await submit(db, fx, "ASSET_POSITION", S["fat"], {"geometry": at(0.0001)})               # ~11 m: within 20 m
    assert s["measure"]["limit"] == 20.0 and not s["needs_variation"]
    await sub.reject(db, T, fx.people["admin"], await load(db), s["id"], "test only")


async def test_variations_do_not_disturb_the_release_gate(db, fx):
    g = await approval.gate(db, T, await load(db))
    assert g["design"] == "APPROVED" and g["boq"] == "APPROVED"


async def test_two_submissions_can_each_have_a_variation_in_review(db, fx):
    # Chunk 3.7 (migration 0127): one pending variation per submission, not per design
    admin, eng = fx.people["admin"], fx.people["engineer"]
    moved = await submit(db, fx, "ASSET_POSITION", S["fdt"], {"geometry": at(0.0003, 0.0)})          # ~33 m
    swapped = await submit(db, fx, "SUBSTITUTION", S["fat"], {"capacity": 32, "reason": "only 1:32 in stock"})
    v1 = await sub.raise_variation(db, T, eng, await load(db), moved["id"], "Moved off a driveway")
    v2 = await sub.raise_variation(db, T, eng, await load(db), swapped["id"], "Fit the 1:32")
    pending = (await db.execute(text("""
        SELECT count(*) FROM approval_requests WHERE design_id = :d AND subject_type = 'VARIATION' AND status = 'PENDING'
    """), {"d": S["design"]})).scalar_one()
    assert pending == 2 and v1["variation"]["id"] != v2["variation"]["id"]
    with pytest.raises(HTTPException) as exc:                                    # still one at a time per submission
        await sub.raise_variation(db, T, eng, await load(db), moved["id"], "again")
    assert exc.value.status_code == 409
    for v, s in ((v1, moved), (v2, swapped)):
        await approval.decide(db, T, admin, v["variation"]["id"], "REJECT", "test only")
        await sub.reject(db, T, admin, await load(db), s["id"], "test only")
