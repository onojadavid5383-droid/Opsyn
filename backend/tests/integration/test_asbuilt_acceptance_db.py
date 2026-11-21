# ============================================================
# OPSYN — tests/integration/test_asbuilt_acceptance_db.py
# Chunk 3.5 against real PostGIS (migration 0125): as-built acceptance creates revision B.
#   - acceptance is refused while anything is unverified, a field submission awaits review, or a variation is pending;
#     it needs asbuilt.accept; handover is refused until it is accepted
#   - accepting freezes revision B ("As built"), leaves the approved revision A as it was, marks the package ACCEPTED
#   - it raises the as-built child BOQ: a child of the project's approved BOQ, naming the package, cables at their
#     INSTALLED length (not the designed route), every line at TODAY's catalogue price, pending approval
#   - after acceptance field work on the package is closed; handover then uses revision B (no extra version)
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
import uuid
from decimal import Decimal

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import selectinload

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.core.context import tenant_id_ctx
from app.modules.all_modules import Role
from app.modules.approval import service as approval
from app.modules.catalogue import service as cat
from app.modules.deployment import service as deployment
from app.modules.deployment import submissions as sub
from app.modules.design import operations, service
from app.modules.staff.models import User
from scripts import seed_fttx_reference as ref
from tests.integration.field_helpers import OVERRIDE, inspector, pass_final_inspection, pass_required_tests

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
    await db.execute(text("UPDATE projects SET ticket_number = 'PRJ-2026-0035' WHERE id = :p"), {"p": ref.PROJECT_A})
    S["design"] = await ref.new_design(db, eng, "REF as-built acceptance")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.002
    S["xy"] = (x, y)

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    S["fdt"] = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    S["fat"] = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
             **{"from": {"asset_id": S["fdt"]}, "to": {"asset_id": S["fat"]}})
    S["cable"] = (await db.execute(text("SELECT id FROM net_cables WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    S["b2b"] = (await cat.create_product(db, T, admin, {"product_code": "AB-B2B", "product_name": "B2B cable", "unit": "m",
                                                        "standard_cost": "100"}))["id"]
    await cat.create_mapping(db, T, admin, {"feature_kind": "cable", "feature_type": "BOX_TO_BOX", "product_id": S["b2b"]})
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    await deployment.deploy(db, T, admin, await load(db), None)
    S["items"] = [{"kind": "asset", "id": str(S["fdt"])}, {"kind": "asset", "id": str(S["fat"])},
                  {"kind": "cable", "id": str(S["cable"])}]
    S["approved_version"] = (await load(db)).current_version_id
    S["approved_snapshot"] = (await db.execute(text("SELECT snapshot FROM design_versions WHERE id = :v"),
                                             {"v": S["approved_version"]})).scalar_one()
    await deployment.advance(db, T, admin, await load(db), S["items"], "install", None)
    role = Role(tenant_id=T, name=f"C35 {uuid.uuid4().hex[:6]}", level=1, is_system_role=False)
    db.add(role)
    await db.flush()
    u = User(tenant_id=T, username=f"c35-{uuid.uuid4().hex[:6]}", email=f"c35-{uuid.uuid4().hex[:6]}@ref.test",
             password_hash="x", role_id=role.id, is_active=True)
    db.add(u)
    await db.flush()
    S["viewer"] = (await db.execute(select(User).options(selectinload(User.role)).where(User.id == u.id))).scalar_one()
    return out


async def accept(db, fx, who=None):
    return await deployment.accept_asbuilt(db, T, who or fx.people["admin"], await load(db))


async def refused(db, fx, msg):
    with pytest.raises(HTTPException) as exc:
        await accept(db, fx)
    assert exc.value.status_code == 409 and msg in exc.value.detail, exc.value.detail


async def test_acceptance_needs_its_permission(db, fx):
    token = tenant_id_ctx.set(str(T))
    try:
        with pytest.raises(HTTPException) as exc:
            await accept(db, fx, S["viewer"])
        assert exc.value.status_code == 403
    finally:
        tenant_id_ctx.reset(token)


async def test_acceptance_is_blocked_until_everything_is_clear(db, fx):
    admin = fx.people["admin"]
    await refused(db, fx, "3 devices and cables are not verified yet")
    # the cable was installed 30 m longer than designed: a submission outside tolerance, with its variation in review
    x, y = S["xy"]
    s = await sub.submit(db, T, admin, await load(db), "CABLE_ROUTE", S["cable"],
                         {"geometry": {"type": "LineString", "coordinates": [[x, y], [x + 0.00015, y + 0.0004], [x, y + 0.0008]]}})
    await refused(db, fx, "1 field submissions await review")
    v = await sub.raise_variation(db, T, admin, await load(db), s["id"], "Detour round a culvert", "3000", 1)
    await refused(db, fx, "1 variations are still in review")
    for _ in range(2):
        await approval.decide(db, T, admin, v["variation"]["id"], "APPROVE", None)
    await sub.accept(db, T, admin, await load(db), s["id"])
    await pass_required_tests(db, T, admin, await load(db), S["items"])
    await deployment.advance(db, T, admin, await load(db), S["items"], "verify", None, OVERRIDE)
    await refused(db, fx, "no FINAL inspection")                                 # chunk 4.3 (DC-38)
    await pass_final_inspection(db, T, await inspector(db, T, admin), await load(db))
    with pytest.raises(HTTPException) as exc:                                    # handover waits for acceptance
        await deployment.promote(db, T, admin, await load(db))
    assert exc.value.status_code == 409 and "Accept the as-built first" in exc.value.detail
    S["installed_m"] = (await db.execute(text("SELECT installed_length_m, route_length_m FROM net_cables WHERE id = :c"),
                                         {"c": S["cable"]})).one()
    assert S["installed_m"].installed_length_m > S["installed_m"].route_length_m


async def test_accepting_freezes_revision_b_and_keeps_revision_a(db, fx):
    from app.modules.deployment import quality
    # A later failed test invalidates readiness even when the lifecycle still says VERIFIED.
    savepoint = await db.begin_nested()
    try:
        await quality.record_test(db, T, fx.people["admin"], await load(db), "asset", S["fat"],
                                  "OPTICAL_POWER", "FAIL", note="Retest is below specification")
        await refused(db, fx, "last OPTICAL_POWER test failed")
    finally:
        await savepoint.rollback()
    await cat.update_product(db, T, fx.people["admin"], S["b2b"], {"standard_cost": "120"})   # today's price differs
    p = await accept(db, fx)
    dep = (await db.execute(text("SELECT * FROM deployments WHERE design_id = :d"), {"d": S["design"]})).one()
    assert dep.status == "ACCEPTED" and dep.accepted_by == fx.people["admin"].id and dep.accepted_at is not None
    b = (await db.execute(text("SELECT id, version_no, label, frozen_at, parent_version_id FROM design_versions WHERE id = :v"),
                          {"v": dep.asbuilt_version_id})).one()
    a = (await db.execute(text("SELECT id, version_no, frozen_at FROM design_versions WHERE id = :v"),
                          {"v": S["approved_version"]})).one()
    assert b.frozen_at is not None and b.label == f"As built: {dep.package_number} accepted"
    assert b.parent_version_id == a.id and b.version_no == a.version_no + 1 and a.frozen_at is not None
    assert (await db.execute(text("SELECT snapshot FROM design_versions WHERE id = :v"),
                            {"v": a.id})).scalar_one() == S["approved_snapshot"]
    assert (await load(db)).current_version_id == b.id
    assert p["deployment"]["asbuilt_version_no"] == b.version_no and p["ready_to_promote"]
    S["dep"], S["b"] = dep, b


async def test_it_raises_the_as_built_child_boq_at_installed_lengths_and_todays_price(db, fx):
    boq = (await db.execute(text("""
        SELECT b.*, r.status AS req_status, r.payload AS req_payload,
               (SELECT boq_number FROM project_boq pb WHERE pb.id = b.parent_boq_id) AS parent_number
        FROM project_boq b JOIN approval_requests r ON r.id = b.approval_request_id
        WHERE b.as_built_deployment_id = :dep
    """), {"dep": S["dep"].id})).one()
    assert boq.design_version_id == S["b"].id and boq.boq_status == "submitted" and boq.req_status == "PENDING"
    assert boq.role == "child" and boq.parent_number == "PRJ-2026-0035-MBOQ-0001" and boq.boq_number.startswith("PRJ-2026-0035-BOQ-")
    assert boq.req_payload["as_built"] is True and boq.req_payload["package_number"] == S["dep"].package_number
    line = (await db.execute(text("""
        SELECT quantity, rule FROM boq_items WHERE boq_id = :b AND item_source <> 'product' AND line_key LIKE 'cable|BOX_TO_BOX|%'
    """), {"b": boq.id})).one()
    assert line.rule == "installed_length" and Decimal(line.quantity) == S["installed_m"].installed_length_m
    priced = (await db.execute(text("""
        SELECT quantity, unit_cost FROM boq_items WHERE boq_id = :b AND item_source = 'product' AND product_id = :p
    """), {"b": boq.id, "p": S["b2b"]})).one()
    assert Decimal(priced.unit_cost) == Decimal("120.00") and Decimal(priced.quantity) == S["installed_m"].installed_length_m
    payload_line = next(ln for ln in boq.req_payload["priced"] if str(ln["product_id"]) == str(S["b2b"]))
    assert Decimal(payload_line["quantity"]) == Decimal(priced.quantity)
    # approval required: it releases like any BOQ once both steps approve it
    for _ in range(2):
        await approval.decide(db, T, fx.people["admin"], str(boq.approval_request_id), "APPROVE", None)
    st = (await db.execute(text("SELECT boq_status FROM project_boq WHERE id = :b"), {"b": boq.id})).scalar_one()
    assert st == "approved"


async def test_field_work_is_closed_after_acceptance(db, fx):
    savepoint = await db.begin_nested()
    try:
        with pytest.raises(HTTPException) as exc:
            await approval.reopen(db, T, fx.people["admin"], await load(db))
        assert exc.value.status_code == 409 and "can't be reopened" in exc.value.detail
    finally:
        await savepoint.rollback()
    x, y = S["xy"]
    with pytest.raises(HTTPException) as exc:
        await sub.submit(db, T, fx.people["admin"], await load(db), "ASSET_POSITION", S["fat"],
                         {"geometry": {"type": "Point", "coordinates": [x, y + 0.0008]}})
    assert exc.value.status_code == 409 and "accepted as built" in exc.value.detail
    with pytest.raises(HTTPException):                                           # nor a second acceptance
        await accept(db, fx)


async def test_failed_handover_leaves_no_partial_network_update(db, fx, monkeypatch):
    from app.modules.network import topology

    async def fail(*args, **kwargs):
        raise RuntimeError("injected mid-publication failure")

    with monkeypatch.context() as patch:
        patch.setattr(topology, "sync_derived_connections", fail)
        with pytest.raises(RuntimeError, match="injected mid-publication"):
            await deployment.promote(db, T, fx.people["admin"], await load(db))
    rows = (await db.execute(text("SELECT design_id, lifecycle_status FROM net_assets WHERE id = :id"),
                             {"id": S["fat"]})).one()
    assert rows.design_id == S["design"] and rows.lifecycle_status == "VERIFIED"
    assert (await db.execute(text("SELECT status FROM deployments WHERE id = :id"), {"id": S["dep"].id})).scalar_one() == "ACCEPTED"
    assert (await db.execute(text("SELECT count(*) FROM handover_batches WHERE deployment_id=:id"), {"id": S["dep"].id})).scalar_one() == 0


async def test_handover_requires_permission_even_for_a_retry(db, fx):
    with pytest.raises(HTTPException) as exc:
        await deployment.promote(db, T, S["viewer"], await load(db))
    assert exc.value.status_code == 403


async def test_handover_uses_revision_b(db, fx):
    before = (await db.execute(text("SELECT count(*) FROM design_versions WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    out = await deployment.promote(db, T, fx.people["admin"], await load(db))
    after = (await db.execute(text("SELECT count(*) FROM design_versions WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    assert out["promoted"]["version_no"] == S["b"].version_no and after == before
    again = await deployment.promote(db, T, fx.people["admin"], await load(db))
    assert again == out
    mapped = out["handover"]["id_map"]
    assert {r["proposed_id"] for r in mapped if r["kind"] in ("asset", "cable")} == {str(S[k]) for k in ("fdt", "fat", "cable")}
    assert all(r["proposed_id"] == r["operational_id"] for r in mapped)
