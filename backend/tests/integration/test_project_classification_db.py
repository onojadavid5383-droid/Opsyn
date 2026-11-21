# ============================================================
# OPSYN — tests/integration/test_project_classification_db.py
# Chunk C.3 (classification addendum, DC-28) against real PostGIS:
#   GET /projects?category=engineering|tasks
#   - engineering = project_type infrastructure / cable_upgrade / olt_installation
#     OR the project owns a design (computed; nothing reclassified)
#   - tasks = every other project (e.g. auto-generated external-task projects)
#   - a project becomes engineering the moment it gets a design
#   - another tenant's projects never appear, even an engineering one
#   - an unknown category is refused (422)
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
import uuid
from types import SimpleNamespace

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.all_modules import get_project, list_projects
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T, TB = ref.TENANT_A, ref.TENANT_B
P: dict[str, uuid.UUID] = {}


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


async def project(db, tenant, name, ptype, auto=False):
    pid = uuid.uuid4()
    await db.execute(text("""
        INSERT INTO projects (id, tenant_id, name, project_type, pipeline_status, auto_generated, updated_at)
        VALUES (:id, :t, :n, :ty, 'not_started', :a, now())
    """), {"id": pid, "t": tenant, "n": name, "ty": ptype, "a": auto})
    return pid


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    await ref.new_design(db, out.people["engineer"], "REF classification")      # PROJECT_A ('internal') owns a design
    P["cable"] = await project(db, T, "C3 cable upgrade", "cable_upgrade")
    P["olt"] = await project(db, T, "C3 OLT installation", "olt_installation")
    P["infra"] = await project(db, T, "C3 network project", "infrastructure")
    P["ext"] = await project(db, T, "C3 external task project", "external", auto=True)
    P["ops"] = await project(db, T, "C3 operations project", "operations")
    P["b_infra"] = await project(db, TB, "C3 tenant B network project", "infrastructure")
    return out


def caller(tenant):
    return SimpleNamespace(tenant_id=tenant)


async def names(db, tenant, category):
    res = await list_projects(status=None, category=category, db=db, caller=caller(tenant))
    return {i["name"]: i["engineering"] for i in res["data"]["items"]}


async def test_engineering_lists_engineering_types_and_projects_with_a_design(db, fx):
    eng = await names(db, T, "engineering")
    assert {"C3 cable upgrade", "C3 OLT installation", "C3 network project", "REF lifecycle project"} <= set(eng)
    assert "C3 external task project" not in eng and "C3 operations project" not in eng
    assert all(eng.values())


async def test_tasks_lists_the_rest(db, fx):
    tasks = await names(db, T, "tasks")
    assert {"C3 external task project", "C3 operations project"} <= set(tasks)
    assert not ({"C3 cable upgrade", "C3 OLT installation", "C3 network project", "REF lifecycle project"} & set(tasks))
    assert not any(tasks.values())


async def test_all_projects_carry_the_flag_and_the_two_categories_partition_them(db, fx):
    every = await names(db, T, None)
    eng, tasks = await names(db, T, "engineering"), await names(db, T, "tasks")
    assert set(every) == set(eng) | set(tasks) and not (set(eng) & set(tasks))
    assert every["REF lifecycle project"] is True and every["C3 operations project"] is False


async def test_a_project_becomes_engineering_when_it_gets_a_design(db, fx):
    from app.modules.design import service as design_service
    from app.modules.design.schemas import DesignCreate
    assert (await get_project(P["ops"], db=db, _=caller(T)))["data"]["engineering"] is False
    await design_service.create_design(db, T, fx.people["engineer"], str(P["ops"]), DesignCreate(name="C3 first design"))
    assert (await get_project(P["ops"], db=db, _=caller(T)))["data"]["engineering"] is True
    assert "C3 operations project" in await names(db, T, "engineering")


async def test_another_tenants_projects_never_appear(db, fx):
    for category in (None, "engineering", "tasks"):
        assert "C3 tenant B network project" not in await names(db, T, category)
    assert "C3 tenant B network project" in await names(db, TB, "engineering")


async def test_an_unknown_category_is_refused(db, fx):
    with pytest.raises(HTTPException) as e:
        await list_projects(status=None, category="network", db=db, caller=caller(T))
    assert e.value.status_code == 422
