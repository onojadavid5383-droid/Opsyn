# ============================================================
# OPSYN — tests/integration/test_evidence_download_db.py
# U14 against real PostGIS: an uploaded evidence file can be downloaded by the project's assigned department and
# people -- and by nobody else.
#   allowed   a member of the project's department; the project owner; a person assigned a task on the project; a
#             member of a department a project task is assigned to; whoever uploaded the file; an administrator
#   refused   anyone else in the tenant (403); a file that was declared but never uploaded (409); an unknown file or
#             another design's file (404)
#   the bytes come back exactly as uploaded, with the declared name and type; every download is audited; the lists the
#   screen reads (tests, inspections, defects) name each complete file -- also after acceptance and handover, when
#   the items are live; tenant B can't read the content (RLS)
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import hashlib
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

from app.modules.all_modules import Role
from app.modules.approval import service as approval
from app.modules.deployment import inspections, quality
from app.modules.deployment import service as deployment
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
PHOTO = b"\x89PNG power meter reading -18.4 dBm \x00\x01\x02"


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


async def person(db, role_id, department=None) -> User:
    tag = uuid.uuid4().hex[:8]
    u = User(tenant_id=T, username=f"u14-{tag}", email=f"u14-{tag}@ref.test", password_hash="x", role_id=role_id, is_active=True)
    db.add(u)
    await db.flush()
    if department is not None:
        await db.execute(text("""
            INSERT INTO staff_profiles (id, tenant_id, user_id, department_id, staff_code, first_name, last_name)
            VALUES (gen_random_uuid(), :t, :u, :d, :code, 'U14', :tag)
        """), {"t": T, "u": u.id, "d": department, "code": f"U14-{tag}", "tag": tag})
    return (await db.execute(select(User).options(selectinload(User.role)).where(User.id == u.id))).scalar_one()


async def department(db, name: str) -> uuid.UUID:
    return (await db.execute(text("INSERT INTO departments (id, tenant_id, name) VALUES (gen_random_uuid(), :t, :n) RETURNING id"),
                             {"t": T, "n": f"{name} {uuid.uuid4().hex[:6]}"})).scalar_one()


async def read(db, who, evidence_id=None):
    return await quality.read_evidence(db, T, who, await load(db), evidence_id or S["evidence"])


async def refused(db, coro, code: int, needle: str = "") -> None:
    sp = await db.begin_nested()
    try:
        with pytest.raises(HTTPException) as exc:
            await coro
        assert exc.value.status_code == code and needle in str(exc.value.detail), exc.value.detail
    finally:
        await sp.rollback()


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    role = Role(tenant_id=T, name=f"U14 staff {uuid.uuid4().hex[:6]}", level=1, is_system_role=False)
    db.add(role)
    await db.flush()
    project_dept = await department(db, "U14 project")
    task_dept = await department(db, "U14 task")
    other_dept = await department(db, "U14 other")
    P = out.people
    P["member"] = await person(db, role.id, project_dept)
    P["owner"] = await person(db, role.id, other_dept)
    P["assignee"] = await person(db, role.id, other_dept)
    P["task_dept_member"] = await person(db, role.id, task_dept)
    P["outsider"] = await person(db, role.id, other_dept)
    P["no_profile"] = await person(db, role.id)
    P["uploader"] = await person(db, role.id, other_dept)
    # its own project, so the reference project's department and owner are left alone
    S["project"] = (await db.execute(text("""
        INSERT INTO projects (id, tenant_id, name, project_type, pipeline_status, auto_generated, updated_at, created_by,
                              department_id, owner_id)
        VALUES (gen_random_uuid(), :t, :n, 'infrastructure', 'not_started', false, now(), :by, :dept, :owner) RETURNING id
    """), {"t": T, "n": f"U14 evidence {uuid.uuid4().hex[:6]}", "by": eng.id, "dept": project_dept, "owner": P["owner"].id})).scalar_one()
    for title, assignee, dept in (("Splice the closure", P["assignee"].id, None), ("Pull the feeder", None, task_dept)):
        await db.execute(text("""
            INSERT INTO tasks (id, tenant_id, title, project_id, assignee_user_id, department_id)
            VALUES (gen_random_uuid(), :t, :title, :p, :a, :d)
        """), {"t": T, "title": title, "p": S["project"], "a": assignee, "d": dept})
    from app.modules.design.schemas import DesignCreate
    made = await service.create_design(db, T, eng, str(S["project"]), DesignCreate(name="U14 design"))
    S["design"] = uuid.UUID(str(made.id))
    x, y = ref.X0 - 0.004, ref.Y0 - 0.003

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    S["fat"] = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
             **{"from": {"asset_id": fdt}, "to": {"asset_id": S["fat"]}})
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    await deployment.deploy(db, T, admin, await load(db), None)
    item = [{"kind": "asset", "id": str(S["fat"])}]
    await deployment.advance(db, T, admin, await load(db), item, "install", None)
    t = await quality.record_test(db, T, admin, await load(db), "asset", S["fat"], "OPTICAL_POWER", "PASS", {"dbm": -18.4})
    e = await quality.declare_evidence(db, T, P["uploader"], await load(db), "asset", S["fat"], "méter reading.png", "image/png",
                                       len(PHOTO), hashlib.sha256(PHOTO).hexdigest(), t["id"])
    await quality.upload_evidence(db, T, await load(db), e["id"], PHOTO)
    S["evidence"], S["test"] = e["id"], t["id"]
    pending = await quality.declare_evidence(db, T, admin, await load(db), "asset", S["fat"], "never.png", "image/png",
                                             10, "0" * 64, t["id"])
    S["pending"] = pending["id"]
    return out


@pytest.mark.parametrize("who", ["member", "owner", "assignee", "task_dept_member", "uploader", "admin"])
async def test_the_assigned_department_and_people_can_download(db, fx, who):
    f = await read(db, fx.people[who])
    assert f["data"] == PHOTO and f["filename"] == "méter reading.png" and f["content_type"] == "image/png"
    assert await quality.may_read_evidence(db, T, fx.people[who], S["project"],
                                           fx.people["uploader"].id if who == "uploader" else None) is True


@pytest.mark.parametrize("who", ["outsider", "no_profile"])
async def test_anyone_else_is_refused(db, fx, who):
    await refused(db, read(db, fx.people[who]), 403, "assigned department and people only")
    assert await quality.may_read_evidence(db, T, fx.people[who], S["project"]) is False


async def test_only_complete_files_of_this_design(db, fx):
    admin = fx.people["admin"]
    await refused(db, read(db, admin, S["pending"]), 409, "never uploaded completely")
    await refused(db, read(db, admin, str(uuid.uuid4())), 404, "not found")
    await refused(db, read(db, admin, "not-an-id"), 422)
    other = await service.load_design(db, T, str(fx.design))                    # another design: not its file
    await refused(db, quality.read_evidence(db, T, admin, other, S["evidence"]), 404, "not found")


async def test_every_download_is_audited(db, fx):
    before = (await db.execute(text("""
        SELECT count(*) FROM network_audit_log WHERE design_id = :d AND action = 'evidence_downloaded'
    """), {"d": S["design"]})).scalar_one()
    await read(db, fx.people["member"])
    rows = (await db.execute(text("""
        SELECT actor_id FROM network_audit_log WHERE design_id = :d AND action = 'evidence_downloaded' ORDER BY occurred_at
    """), {"d": S["design"]})).scalars().all()
    assert len(rows) == before + 1 and rows[-1] == fx.people["member"].id


async def test_the_screen_lists_each_complete_file(db, fx):
    admin = fx.people["admin"]
    q = await quality.item_quality(db, T, await load(db))
    files = next(t for it in q for t in it["tests"] if t["id"] == S["test"])["files"]
    assert files == [{"id": S["evidence"], "filename": "méter reading.png", "size_bytes": len(PHOTO)}]     # not the pending one
    i = await inspections.record_inspection(db, T, admin, await load(db), "FINAL", "PASS")
    data = b"final report"
    e = await inspections.declare_evidence(db, T, admin, await load(db), "final.pdf", "application/pdf", len(data),
                                           hashlib.sha256(data).hexdigest(), inspection_id=i["id"])
    await quality.upload_evidence(db, T, await load(db), e["id"], data)
    dep = (await db.execute(text("SELECT id FROM deployments WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    seen = (await inspections.overview(db, T, dep))["inspections"][0]["files"]
    assert seen == [{"id": e["id"], "filename": "final.pdf", "size_bytes": len(data)}]
    assert (await read(db, fx.people["member"], e["id"]))["data"] == data


async def test_tenant_b_cannot_read_the_content(db, fx):
    sp = await db.begin_nested()
    try:
        await db.execute(text("SET LOCAL ROLE opsyn_app"))
        await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(ref.TENANT_B)})
        for table in ("field_evidence", "field_evidence_content"):
            assert (await db.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one() == 0, table
    finally:
        await sp.rollback()
        await db.execute(text("RESET ROLE"))


async def test_files_stay_listed_and_downloadable_after_handover(db, fx):
    admin = fx.people["admin"]
    items = [{"kind": r.kind, "id": r.id} for r in (await db.execute(text("""
        SELECT 'asset' AS kind, id::text AS id FROM net_assets WHERE design_id = :d
        UNION ALL SELECT 'cable', id::text FROM net_cables WHERE design_id = :d
    """), {"d": S["design"]})).all()]
    await deployment.advance(db, T, admin, await load(db), [i for i in items if i["id"] != str(S["fat"])], "install", None)
    await pass_required_tests(db, T, admin, await load(db), items)
    assert not (await deployment.advance(db, T, admin, await load(db), items, "verify", None, OVERRIDE))["refused"]
    await pass_final_inspection(db, T, await inspector(db, T, admin), await load(db))
    await deployment.accept_asbuilt(db, T, admin, await load(db))
    await deployment.promote(db, T, admin, await load(db))
    assert (await db.execute(text("SELECT design_id FROM net_assets WHERE id = :f"), {"f": S["fat"]})).scalar_one() is None   # live
    q = await quality.item_quality(db, T, await load(db))
    listed = [f["id"] for it in q for t in it["tests"] for f in t["files"]]
    assert S["evidence"] in listed
    assert (await read(db, fx.people["member"]))["data"] == PHOTO
