# ============================================================
# OPSYN — tests/integration/test_integration_contracts.py
# Chunk 6.4: the in-process event bus's contract (app/events/contracts.py).
#   - every event the app emits is catalogued, sends at least the catalogued payload keys, and is emitted with the
#     request's session (so it waits for commit); every registered handler listens to a catalogued event, and the
#     catalogue's consumers match what is registered
#   - an event waits for its transaction: nothing before commit, once after it, nothing at all after a rollback; the
#     handler runs in the emitting request's context (its tenant)
#   - a pipeline start tells its first stage's department, and an advance tells the next one exactly once (the
#     duplicate bus handler is gone; the start was announced to no one before)
# The durable channel (the handover outbox) is tested against PostGIS in test_integration_contracts_db.py.
# ============================================================

import ast
import asyncio
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app.core.context import tenant_id_ctx
from app.events.bus import event_bus, register_handlers
from app.events.contracts import BUS_EVENTS

APP = Path(__file__).resolve().parents[2] / "app"


def emitted() -> list[tuple[str, str, set[str], bool]]:
    """(file, event, payload keys, has db=) for every event_bus.emit(...) in the app."""
    out = []
    for f in APP.rglob("*.py"):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "emit"
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "event_bus"):
                name = node.args[0].value if node.args and isinstance(node.args[0], ast.Constant) else None
                keys = {k.value for k in node.args[1].keys if isinstance(k, ast.Constant)} \
                    if len(node.args) > 1 and isinstance(node.args[1], ast.Dict) else set()
                out.append((str(f.relative_to(APP)), name, keys, any(kw.arg == "db" for kw in node.keywords)))
    return out


def test_every_emitted_event_is_catalogued_and_waits_for_commit():
    found = emitted()
    assert len(found) >= 9
    for where, name, keys, has_db in found:
        assert name in BUS_EVENTS, f"{where}: {name!r} is not in app/events/contracts.py"
        missing = set(BUS_EVENTS[name]["payload"]) - keys
        assert not missing, f"{where}: {name} doesn't send {sorted(missing)}"
        assert has_db, f"{where}: {name} is emitted without db=, so it wouldn't wait for commit"
    # every catalogued producer really produces it
    for name, c in BUS_EVENTS.items():
        assert bool(c["producers"]) == any(n == name for _, n, _, _ in found), name


def test_registered_handlers_match_the_catalogue():
    register_handlers()
    registered = {e for e, hs in event_bus._handlers.items() if hs}
    assert registered <= set(BUS_EVENTS), registered - set(BUS_EVENTS)
    for name, c in BUS_EVENTS.items():
        assert bool(c["consumers"]) == (name in registered), name
    # the duplicate advance notification and the start that notified no one (6.4)
    assert not event_bus._handlers.get("project.stage_advanced")
    assert not event_bus._handlers.get("project.pipeline_started")


@pytest.fixture
async def own_session(db_engine):
    """A session whose commits are real (nothing is written: the transactions only SELECT)."""
    factory = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s


async def test_an_event_waits_for_commit_and_a_rollback_drops_it(own_session):
    seen: list[tuple[dict, object]] = []

    async def handler(payload):
        seen.append((payload, tenant_id_ctx.get()))

    name = f"contract.test.{uuid.uuid4().hex[:8]}"
    event_bus.on(name, handler)
    tenant = uuid.uuid4()
    try:
        token = tenant_id_ctx.set(tenant)
        await own_session.execute(text("SELECT 1"))
        await event_bus.emit(name, {"n": 1}, db=own_session)
        tenant_id_ctx.reset(token)                     # the request's context moves on before the commit
        await asyncio.sleep(0.05)
        assert seen == []                              # nothing before commit
        await own_session.commit()
        await asyncio.sleep(0.05)
        assert seen == [({"n": 1}, tenant)]            # once, in the emitting request's context
        await own_session.execute(text("SELECT 1"))
        await event_bus.emit(name, {"n": 2}, db=own_session)
        await own_session.rollback()
        await own_session.execute(text("SELECT 1"))
        await own_session.commit()                     # a later commit doesn't revive a rolled-back event
        await asyncio.sleep(0.05)
        assert seen == [({"n": 1}, tenant)]
    finally:
        event_bus._handlers.pop(name, None)


async def test_pipeline_start_and_advance_notify_the_receiving_department_once(db_session, _seeded_database):
    from app.modules.projects import pipeline_service
    from app.modules.projects.models import PipelineTemplate, PipelineTemplateStage, Project
    from app.modules.staff.models import StaffProfile, User

    async def user(email):
        return (await db_session.execute(select(User).options(selectinload(User.staff_profile), selectinload(User.role))
                                         .where(User.email == email))).scalar_one()
    admin, manager = await user("admin@opsyn.ng"), await user("manager@opsyn.ng")
    noc = (await db_session.execute(select(StaffProfile.department_id).where(StaffProfile.user_id == manager.id))).scalar_one()
    tmpl = PipelineTemplate(tenant_id=admin.tenant_id, name=f"6.4 contract {uuid.uuid4().hex[:6]}", created_by=admin.id)
    db_session.add(tmpl)
    await db_session.flush()
    for order, stage in ((1, "Survey"), (2, "Build")):
        db_session.add(PipelineTemplateStage(template_id=tmpl.id, stage_order=order, stage_name=stage, department_id=noc))
    project = Project(tenant_id=admin.tenant_id, name="6.4 contract project", project_type="internal", created_by=admin.id)
    db_session.add(project)
    await db_session.flush()

    async def arrived() -> list[str]:
        return list((await db_session.execute(text("""
            SELECT title FROM notifications WHERE recipient_id = :u AND related_project_id = :p ORDER BY created_at
        """), {"u": manager.id, "p": pid})).scalars())

    pid, tid = project.id, tmpl.id
    ctx = tenant_id_ctx.set(admin.tenant_id)          # as TenantMiddleware does for a request

    async def fresh_admin():
        """Like a request: a session that hasn't seen these rows yet, so the services' loader options apply."""
        db_session.expunge_all()
        return await user("admin@opsyn.ng")
    await pipeline_service.start_pipeline(pid, tid, db_session, await fresh_admin())
    assert await arrived() == ["New stage ready: Survey"]                    # the start was announced to no one before
    await pipeline_service.advance_stage(pid, None, db_session, await fresh_admin())
    assert await arrived() == ["New stage ready: Survey", "New stage ready: Build"]      # once per advance
    others = (await db_session.execute(text("""
        SELECT count(*) FROM notifications WHERE related_project_id = :p AND recipient_id <> :u
    """), {"p": pid, "u": manager.id})).scalar_one()
    tenant_id_ctx.reset(ctx)
    assert others == 0, others                       # the actor isn't told about their own step
