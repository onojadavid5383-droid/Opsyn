# ============================================================
# OPSYN — tests/integration/test_tests_evidence_duties_db.py
# Chunk 3.4 (DC-10) against real PostGIS (migration 0124): tests, evidence and separation of duties.
#   - verifying needs deployment.verify (a separate permission)
#   - whoever installed an item can't verify it; an administrator may, only with a reason, which is recorded (row +
#     audit) -- a non-administrator can't override at all
#   - every required test of the item's type must have passed, and the passing test must carry COMPLETE evidence:
#     no test / a failed last test / a PASS without evidence / evidence still PENDING are each refused by name
#   - evidence is COMPLETE only when the uploaded bytes match the declared size and SHA-256
#   - a tenant's own required tests apply
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import hashlib
import json
import os
import uuid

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
from app.modules.deployment import quality
from app.modules.deployment import service as deployment
from app.modules.design import operations, service
from app.modules.staff.models import User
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


async def orm(db, uid):
    return (await db.execute(select(User).options(selectinload(User.role), selectinload(User.staff_profile))
                             .where(User.id == uid))).scalar_one()


async def person(db, level: int, grants: tuple[str, ...]):
    role = Role(tenant_id=T, name=f"C34 {uuid.uuid4().hex[:6]}", level=level, is_system_role=False)
    db.add(role)
    await db.flush()
    for g in grants:
        await db.execute(text("INSERT INTO role_feature_overrides (tenant_id, role_id, feature_key, is_granted) VALUES (:t, :r, :f, true)"),
                         {"t": T, "r": role.id, "f": g})
    u = User(tenant_id=T, username=f"c34-{uuid.uuid4().hex[:6]}", email=f"c34-{uuid.uuid4().hex[:6]}@ref.test",
             password_hash="x", role_id=role.id, is_active=True)
    db.add(u)
    await db.flush()
    return await orm(db, u.id)


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    eng = out.people["engineer"]
    S["admin"] = await orm(db, out.people["admin"].id)
    S["installer"] = await person(db, 2, ("deployment.update", "deployment.verify"))
    S["inspector"] = await person(db, 3, ("deployment.verify",))
    S["viewer"] = await person(db, 1, ())
    S["design"] = await ref.new_design(db, eng, "REF tests and evidence")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.002

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    S["fdt"] = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    S["fat"] = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
             **{"from": {"asset_id": S["fdt"]}, "to": {"asset_id": S["fat"]}})
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, out.people["admin"], str(r["id"]), "APPROVE", None)
    await deployment.deploy(db, T, out.people["admin"], await load(db), None)
    S["fat_item"] = [{"kind": "asset", "id": str(S["fat"])}]
    await deployment.advance(db, T, S["installer"], await load(db), S["fat_item"], "install", None)
    return out


async def verify(db, who, items=None, override=None):
    token = tenant_id_ctx.set(str(T))                  # permission checks read the request's tenant, as the API sets it
    try:
        return await deployment.advance(db, T, who, await load(db), items or S["fat_item"], "verify", None, override)
    finally:
        tenant_id_ctx.reset(token)


def reasons(r) -> list[str]:
    return [x["reason"] for x in r["refused"]]


async def test_install_records_who_installed(db, fx):
    row = (await db.execute(text("SELECT installed_by, installed_at FROM net_assets WHERE id = :i"), {"i": S["fat"]})).one()
    assert row.installed_by == S["installer"].id and row.installed_at is not None


async def test_verifying_needs_its_own_permission(db, fx):
    with pytest.raises(HTTPException) as exc:
        await verify(db, S["viewer"])
    assert exc.value.status_code == 403 and "deployment.verify" in exc.value.detail


async def test_the_installer_cannot_verify_their_own_work(db, fx):
    r = await verify(db, S["installer"])
    assert reasons(r) == ["You installed it, so someone else has to verify it"]
    with pytest.raises(HTTPException) as exc:                                    # and can't override it
        await verify(db, S["installer"], override="I am sure")
    assert exc.value.status_code == 403


async def test_required_tests_and_complete_evidence_are_needed(db, fx):
    insp, d = S["inspector"], await load(db)
    assert reasons(await verify(db, insp)) == ["Not ready to verify: no OPTICAL_POWER test"]
    await quality.record_test(db, T, S["installer"], d, "asset", S["fat"], "OPTICAL_POWER", "FAIL", {"dbm": -31.2}, "Too low")
    assert reasons(await verify(db, insp)) == ["Not ready to verify: its last OPTICAL_POWER test failed"]
    t = await quality.record_test(db, T, S["installer"], d, "asset", S["fat"], "OPTICAL_POWER", "PASS", {"dbm": -18.4})
    assert reasons(await verify(db, insp)) == ["Not ready to verify: the OPTICAL_POWER test has no complete evidence"]
    photo = b"\x89PNG fake reading photo"
    e = await quality.declare_evidence(db, T, S["installer"], d, "asset", S["fat"], "meter.png", "image/png",
                                       len(photo), hashlib.sha256(photo).hexdigest(), t["id"])
    assert e["status"] == "PENDING"
    assert reasons(await verify(db, insp)) == ["Not ready to verify: the OPTICAL_POWER test has no complete evidence"]
    with pytest.raises(HTTPException) as exc:                                    # truncated upload
        await quality.upload_evidence(db, T, d, e["id"], photo[:-3])
    assert "were declared" in exc.value.detail
    with pytest.raises(HTTPException) as exc:                                    # damaged upload, same size
        await quality.upload_evidence(db, T, d, e["id"], photo[:-1] + b"X")
    assert "doesn't match its SHA-256" in exc.value.detail
    st = (await db.execute(text("SELECT status FROM field_evidence WHERE id = :e"), {"e": e["id"]})).scalar_one()
    assert st == "PENDING"
    assert (await quality.upload_evidence(db, T, d, e["id"], photo))["status"] == "COMPLETE"
    stored = (await db.execute(text("SELECT data FROM field_evidence_content WHERE evidence_id = :e"), {"e": e["id"]})).scalar_one()
    assert bytes(stored) == photo
    r = await verify(db, insp)
    assert r["refused"] == [] and r["changed"][0]["to"] == "VERIFIED"
    row = (await db.execute(text("SELECT verified_by, verify_override_reason FROM net_assets WHERE id = :i"), {"i": S["fat"]})).one()
    assert row.verified_by == insp.id and row.verify_override_reason is None


async def test_an_administrator_overrides_only_with_a_recorded_reason(db, fx):
    admin, d = S["admin"], await load(db)
    item = [{"kind": "asset", "id": str(S["fdt"])}]
    await deployment.advance(db, T, admin, d, item, "install", None)
    t = await quality.record_test(db, T, admin, d, "asset", S["fdt"], "OPTICAL_POWER", "PASS", {"dbm": -12.0})
    data = b"otdr trace"
    e = await quality.declare_evidence(db, T, admin, d, "asset", S["fdt"], "trace.txt", "text/plain", len(data),
                                       hashlib.sha256(data).hexdigest(), t["id"])
    await quality.upload_evidence(db, T, d, e["id"], data)
    r = await verify(db, admin, item)
    assert reasons(r) == ["You installed it, so someone else has to verify it (or give an override reason)"]
    r = await verify(db, admin, item, override="Sole technician on site; supervisor reviewed photos")
    assert r["refused"] == []
    row = (await db.execute(text("SELECT verified_by, verify_override_reason FROM net_assets WHERE id = :i"), {"i": S["fdt"]})).one()
    assert row.verified_by == admin.id and row.verify_override_reason == "Sole technician on site; supervisor reviewed photos"
    logged = (await db.execute(text("""
        SELECT new_data FROM network_audit_log WHERE design_id = :d AND action = 'verification_override' ORDER BY occurred_at DESC LIMIT 1
    """), {"d": S["design"]})).scalar_one()
    assert logged["reason"] == "Sole technician on site; supervisor reviewed photos"


async def test_a_tenants_own_required_tests_apply(db, fx):
    await db.execute(text("""
        UPDATE tenants SET settings = jsonb_set(coalesce(settings, '{}'), '{required_tests}', CAST(:t AS jsonb)) WHERE id = :id
    """), {"t": json.dumps({"cable": {"BOX_TO_BOX": []}}), "id": T})
    cable = (await db.execute(text("SELECT id FROM net_cables WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    item = [{"kind": "cable", "id": str(cable)}]
    await deployment.advance(db, T, S["installer"], await load(db), item, "install", None)
    r = await verify(db, S["inspector"], item)
    assert r["refused"] == []                                                     # no OTDR required by this tenant
