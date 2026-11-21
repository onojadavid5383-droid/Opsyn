# ============================================================
# OPSYN — tests/integration/test_classification_acceptance_db.py
# Chunk C.8 (classification addendum §5) — the negatives the browser journeys
# cannot show, against real PostGIS:
#   - "Completing a task does not approve a design or BOQ, accept
#     installation, or publish infrastructure": a task linked to an
#     engineering project is marked done and its completion approved; the
#     project's designs, versions, BOQs and live inventory are unchanged
#   - permissions hold: a role without the engineering grants is refused
#     design edits, design approval, BOQ approval and FTTx run edits (403,
#     with tenant context set, so not the 400 "no context")
#   - (tenant boundaries of the new lists are covered by C.3 / C.5 suites)
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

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
from app.modules.staff.models import User
from app.modules.tasks.models import Task
from app.modules.tasks.service import task_workflow_service
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A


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


async def orm_user(db, uid) -> User:
    return (await db.execute(select(User).options(selectinload(User.role), selectinload(User.staff_profile))
                             .where(User.id == uid))).scalar_one()


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    await ref.new_design(db, out.people["engineer"], "C8 design")                  # the project owns a design
    return out


async def domain_state(db) -> dict:
    """Everything a lifecycle transition would change, for the reference project."""
    p = {"p": ref.PROJECT_A, "t": T}
    return {
        "designs": (await db.execute(text("""
            SELECT id, status, current_version_id, updated_at FROM designs WHERE project_id = :p ORDER BY id"""), p)).all(),
        "versions": (await db.execute(text("""
            SELECT count(*), max(frozen_at) FROM design_versions v JOIN designs d ON d.id = v.design_id WHERE d.project_id = :p"""), p)).one(),
        "boqs": (await db.execute(text("""
            SELECT id, boq_status, released_at FROM project_boq WHERE project_id = :p ORDER BY id"""), p)).all(),
        "approvals": (await db.execute(text("SELECT id, status FROM approval_requests WHERE tenant_id = :t ORDER BY id"), p)).all(),
        "live": (await db.execute(text("""
            SELECT count(*), max(updated_at) FROM net_assets WHERE tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL"""), p)).one(),
        "deployments": (await db.execute(text("""
            SELECT count(*) FROM deployments x JOIN designs d ON d.id = x.design_id WHERE d.project_id = :p"""), p)).scalar_one(),
    }


async def test_completing_a_linked_task_changes_no_design_boq_or_inventory(db, fx):
    eng = await orm_user(db, fx.people["engineer"].id)
    admin = await orm_user(db, fx.people["admin"].id)
    task = Task(tenant_id=T, title="C8 survey the route", description="linked to the engineering project", priority="medium",
                status="in_progress", pipeline_stage="in_progress", task_scope="internal", project_id=ref.PROJECT_A,
                assignee_user_id=eng.id, created_by=admin.id, ticket_number=f"C8-{uuid.uuid4().hex[:6]}",
                department_id=eng.staff_profile.department_id if eng.staff_profile else None)
    db.add(task)
    await db.flush()
    before = await domain_state(db)

    await task_workflow_service.mark_done(db, task.id, eng)
    await task_workflow_service.approve_done(db, task.id, admin)
    await db.flush()
    done = await db.get(Task, task.id)
    assert done.status in ("done", "closed", "completed") or done.pipeline_stage in ("unit_done", "archive")

    assert await domain_state(db) == before


async def test_a_role_without_engineering_grants_is_refused(db, fx):
    from app.core.context import tenant_id_ctx
    from app.dependencies.permissions import check_permission
    role = Role(tenant_id=T, name=f"C8 viewer {uuid.uuid4().hex[:4]}", level=1, is_system_role=False)
    db.add(role)
    await db.flush()
    viewer = User(tenant_id=T, username=f"c8-viewer-{uuid.uuid4().hex[:6]}", email=f"c8-{uuid.uuid4().hex[:6]}@ref.test",
                  password_hash="x", role_id=role.id, is_active=True)
    db.add(viewer)
    await db.flush()
    viewer = await orm_user(db, viewer.id)
    token = tenant_id_ctx.set(str(T))
    try:
        for key in ("design.edit", "design.approve", "boq.approve", "deployment.update", "fttx_designer.edit", "catalogue.manage"):
            with pytest.raises(HTTPException) as exc:
                await check_permission(key)(db=db, caller=viewer)
            assert exc.value.status_code == 403, key                                  # denied, not "no tenant context"
    finally:
        tenant_id_ctx.reset(token)
