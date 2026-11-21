# ============================================================
# OPSYN — tests/integration/test_inspections_defects_db.py
# Chunk 4.3 against real PostGIS (migration 0129, DC-38, DC-39).
#   - acceptance needs a passed FINAL inspection with COMPLETE evidence, recorded by someone other than the acceptor; a
#     failed inspection, a missing or pending upload, or the acceptor's own inspection doesn't count; recording one needs
#     deployment.verify; a tenant can require more kinds (settings.required_inspections)
#   - a BLOCKING defect blocks acceptance while OPEN or FIXED; a fix needs a note and complete evidence; verification by
#     someone other than the fixer; a waiver needs asbuilt.accept and a reason; MINOR defects never block
#   - progress (the drawer) reports the same; field work closes on acceptance; tenant B sees nothing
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
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import selectinload

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.core.context import tenant_id_ctx
from app.modules.all_modules import Role
from app.modules.approval import service as approval
from app.modules.deployment import inspections, quality
from app.modules.deployment import service as deployment
from app.modules.design import operations, service
from app.modules.staff.models import User
from scripts import seed_fttx_reference as ref
from tests.integration.field_helpers import inspector, install_and_verify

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


async def refused(db, coro, code: int, needle: str = "") -> str:
    sp = await db.begin_nested()
    token = tenant_id_ctx.set(str(T))
    try:
        with pytest.raises(HTTPException) as exc:
            await coro
        assert exc.value.status_code == code and needle in str(exc.value.detail), exc.value.detail
        return str(exc.value.detail)
    finally:
        tenant_id_ctx.reset(token)
        await sp.rollback()


async def accept_refused(db, fx, needle: str) -> None:
    await refused(db, deployment.accept_asbuilt(db, T, fx.people["admin"], await load(db)), 409, needle)


async def evidence(db, who, *, inspection=None, defect=None, upload=True) -> str:
    data = f"evidence {uuid.uuid4()}".encode()
    e = await inspections.declare_evidence(db, T, who, await load(db), "photo.txt", "text/plain", len(data),
                                           hashlib.sha256(data).hexdigest(), inspection_id=inspection, defect_id=defect)
    if upload:
        await quality.upload_evidence(db, T, await load(db), e["id"], data)
    return e["id"]


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    S["design"] = await ref.new_design(db, eng, "REF inspections and defects")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.002

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    S["fdt"] = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    S["fat"] = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
             **{"from": {"asset_id": S["fdt"]}, "to": {"asset_id": S["fat"]}})
    cable = (await db.execute(text("SELECT id FROM net_cables WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    await deployment.deploy(db, T, admin, await load(db), None)
    items = [{"kind": "asset", "id": str(S["fdt"])}, {"kind": "asset", "id": str(S["fat"])}, {"kind": "cable", "id": str(cable)}]
    assert not (await install_and_verify(db, T, admin, await load(db), items, accept=False))["refused"]
    out.people["inspector"] = await inspector(db, T, admin)
    role = Role(tenant_id=T, name=f"C43 viewer {uuid.uuid4().hex[:6]}", level=1, is_system_role=False)
    db.add(role)
    await db.flush()
    u = User(tenant_id=T, username=f"c43-{uuid.uuid4().hex[:6]}", email=f"c43-{uuid.uuid4().hex[:6]}@ref.test",
             password_hash="x", role_id=role.id, is_active=True)
    db.add(u)
    await db.flush()
    out.people["viewer"] = (await db.execute(select(User).options(selectinload(User.role)).where(User.id == u.id))).scalar_one()
    return out


# ── Inspections (DC-38) ──────────────────────────────────────

async def test_acceptance_needs_a_final_inspection(db, fx):
    await accept_refused(db, fx, "no FINAL inspection")
    p = await deployment.progress(db, T, await load(db))
    assert p["inspections"]["required"] == ["FINAL"] and p["inspections"]["missing"] == ["no FINAL inspection"]
    assert p["ready_to_accept"] is False


async def test_recording_an_inspection_needs_verify_rights_and_a_failure_says_why(db, fx):
    insp = fx.people["inspector"]
    await refused(db, inspections.record_inspection(db, T, fx.people["viewer"], await load(db), "FINAL", "PASS"), 403,
                  "deployment.verify")
    await refused(db, inspections.record_inspection(db, T, insp, await load(db), "FINAL", "FAIL"), 422, "Say what failed")
    await refused(db, inspections.record_inspection(db, T, insp, await load(db), "final inspection", "PASS"), 422, "short code")
    await inspections.record_inspection(db, T, insp, await load(db), "FINAL", "FAIL", "Cabinet door won't lock")
    await accept_refused(db, fx, "the last FINAL inspection failed")


async def test_a_pass_counts_only_with_complete_evidence(db, fx):
    insp = fx.people["inspector"]
    i = await inspections.record_inspection(db, T, insp, await load(db), "FINAL", "PASS", "Door fixed, all labelled")
    await accept_refused(db, fx, "the FINAL inspection has no complete evidence")
    await evidence(db, insp, inspection=i["id"], upload=False)                     # declared, never uploaded
    await accept_refused(db, fx, "the FINAL inspection has no complete evidence")
    await evidence(db, insp, inspection=i["id"])
    p = await deployment.progress(db, T, await load(db))
    assert p["inspections"]["missing"] == [] and p["ready_to_accept"] is True
    assert p["inspections"]["inspections"][0]["evidence"] == 1 and p["inspections"]["inspections"][0]["result"] == "PASS"
    S["inspection"] = i["id"]


async def test_the_acceptors_own_inspection_does_not_count(db, fx):
    sp = await db.begin_nested()
    try:
        admin = fx.people["admin"]
        i = await inspections.record_inspection(db, T, admin, await load(db), "FINAL", "PASS")
        await evidence(db, admin, inspection=i["id"])
        await accept_refused(db, fx, "recorded by the person accepting; someone else must inspect")
    finally:
        await sp.rollback()


async def test_a_tenant_can_require_more_inspections(db, fx):
    sp = await db.begin_nested()
    try:
        await db.execute(text("""
            UPDATE tenants SET settings = jsonb_set(coalesce(settings, '{}'), '{required_inspections}', CAST(:k AS jsonb))
            WHERE id = :t
        """), {"k": json.dumps(["SAFETY", "not a code"]), "t": T})
        assert await inspections.required_inspections(db, T) == ["FINAL", "SAFETY"]
        await accept_refused(db, fx, "no SAFETY inspection")
    finally:
        await sp.rollback()


# ── Defects (DC-39) ──────────────────────────────────────────

async def test_a_blocking_defect_blocks_until_its_fix_is_verified_by_someone_else(db, fx):
    admin, insp = fx.people["admin"], fx.people["inspector"]
    await refused(db, inspections.raise_defect(db, T, admin, await load(db), "SEVERE", "x"), 422, "BLOCKING or MINOR")
    await refused(db, inspections.raise_defect(db, T, admin, await load(db), "BLOCKING", "  "), 422, "Describe")
    await refused(db, inspections.raise_defect(db, T, admin, await load(db), "BLOCKING", "x", "asset", str(uuid.uuid4())),
                  404, "not part of this deployment")
    minor = await inspections.raise_defect(db, T, admin, await load(db), "MINOR", "Label faded on the FDT door")
    d = await inspections.raise_defect(db, T, admin, await load(db), "BLOCKING", "FAT lid cracked", "asset", S["fat"])
    await accept_refused(db, fx, "1 blocking defects are open or not verified")
    await refused(db, inspections.fix_defect(db, T, admin, await load(db), d["id"], ""), 422, "how it was fixed")
    await refused(db, inspections.fix_defect(db, T, admin, await load(db), d["id"], "Lid replaced"), 409, "Attach evidence")
    await evidence(db, admin, defect=d["id"], upload=False)
    await refused(db, inspections.fix_defect(db, T, admin, await load(db), d["id"], "Lid replaced"), 409, "Attach evidence")
    await evidence(db, admin, defect=d["id"])
    assert (await inspections.fix_defect(db, T, admin, await load(db), d["id"], "Lid replaced"))["status"] == "FIXED"
    await accept_refused(db, fx, "1 blocking defects are open or not verified")             # fixed is not verified
    await refused(db, inspections.verify_defect(db, T, admin, await load(db), d["id"]), 403, "someone else")
    await refused(db, inspections.verify_defect(db, T, fx.people["viewer"], await load(db), d["id"]), 403, "deployment.verify")
    assert (await inspections.verify_defect(db, T, insp, await load(db), d["id"]))["status"] == "VERIFIED"
    await refused(db, inspections.verify_defect(db, T, insp, await load(db), d["id"]), 409, "Only a fixed defect")
    row = (await db.execute(text("SELECT * FROM field_defects WHERE id = :i"), {"i": uuid.UUID(d["id"])})).one()
    assert (row.fixed_by, row.verified_by, row.target_kind, row.status) == (admin.id, insp.id, "asset", "VERIFIED")
    p = await deployment.progress(db, T, await load(db))
    assert p["inspections"]["open_blocking"] == 0 and p["ready_to_accept"] is True              # the MINOR one doesn't block
    assert {x["id"]: x["status"] for x in p["inspections"]["defects"]} == {minor["id"]: "OPEN", d["id"]: "VERIFIED"}


async def test_a_waiver_needs_the_acceptance_right_and_a_reason(db, fx):
    admin = fx.people["admin"]
    d = await inspections.raise_defect(db, T, admin, await load(db), "BLOCKING", "Duct not sealed at the pole")
    await refused(db, inspections.waive_defect(db, T, fx.people["viewer"], await load(db), d["id"], "fine"), 403, "asbuilt.accept")
    await refused(db, inspections.waive_defect(db, T, admin, await load(db), d["id"], " "), 422, "reason")
    assert (await inspections.waive_defect(db, T, admin, await load(db), d["id"], "Sealed by the duct owner next week"))["status"] == "WAIVED"
    await refused(db, inspections.waive_defect(db, T, admin, await load(db), d["id"], "again"), 409, "waived")
    await refused(db, inspections.fix_defect(db, T, admin, await load(db), d["id"], "late"), 409, "waived")
    audit_rows = (await db.execute(text("""
        SELECT count(*) FROM network_audit_log WHERE design_id = :d AND action IN ('defect_raised', 'defect_waived')
    """), {"d": S["design"]})).scalar_one()
    assert audit_rows >= 2


async def test_accepted_then_field_work_is_closed(db, fx):
    p = await deployment.accept_asbuilt(db, T, fx.people["admin"], await load(db))
    assert p["deployment"]["status"] == "ACCEPTED"
    await refused(db, inspections.raise_defect(db, T, fx.people["admin"], await load(db), "MINOR", "late"), 409, "accepted as built")
    await refused(db, inspections.record_inspection(db, T, fx.people["inspector"], await load(db), "FINAL", "PASS"), 409,
                  "accepted as built")


async def test_tenant_b_sees_nothing_and_cannot_link_evidence_across(db, fx):
    sp = await db.begin_nested()
    try:
        await db.execute(text("SET LOCAL ROLE opsyn_app"))
        await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(ref.TENANT_B)})
        for t in ("field_inspections", "field_defects"):
            assert (await db.execute(text(f"SELECT count(*) FROM {t}"))).scalar_one() == 0, t
    finally:
        await sp.rollback()
        await db.execute(text("RESET ROLE"))
    sp = await db.begin_nested()
    try:
        dep = (await db.execute(text("SELECT id FROM deployments WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
        with pytest.raises(DBAPIError, match="field_evidence_(deployment|design|inspection)_fkey"):
            await db.execute(text("""
                INSERT INTO field_evidence (tenant_id, deployment_id, design_id, target_kind, target_id, inspection_id,
                                            filename, content_type, size_bytes, sha256)
                VALUES (:t, :dep, :d, 'package', :dep, CAST(:i AS uuid), 'x', 'text/plain', 1, repeat('a', 64))
            """), {"t": ref.TENANT_B, "dep": dep, "d": S["design"], "i": S["inspection"]})
    finally:
        await sp.rollback()
