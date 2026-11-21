# ============================================================
# OPSYN — tests/integration/test_design_methods_runs_db.py
# Chunk C.5 (DC-30, DC-31) against real PostGIS:
#   - a design's method: 'manual' until a version comes from the engine
#     (AUTO or IMPORTED), then 'auto' (hybrid) for good, even after manual edits
#   - an FTTx run carries the design and engineering project it belongs to;
#     a run in no design has none; another tenant neither sees these runs nor
#     can link a run to this tenant's design (composite tenant FK)
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
import uuid
from types import SimpleNamespace

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.design import service as design_service
from app.modules.design import auto_design
from app.modules.design.schemas import DesignCreate
from app.modules.fttx_designer.models import FttxDesignRun
from app.modules.fttx_designer.router import get_run, list_runs
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T, TB = ref.TENANT_A, ref.TENANT_B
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


async def version(db, design_id, no, method):
    await db.execute(text("""
        INSERT INTO design_versions (id, tenant_id, design_id, version_no, creation_method, label)
        VALUES (gen_random_uuid(), :t, :d, :n, :m, :m)
    """), {"t": T, "d": design_id, "n": no, "m": method})


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    eng = out.people["engineer"]
    S["d"] = (await design_service.create_design(db, T, eng, str(ref.PROJECT_A), DesignCreate(name="C5 method"))).id
    S["linked"] = FttxDesignRun(tenant_id=T, name="C5 linked run", status="completed", config={}, design_id=uuid.UUID(S["d"]))
    S["loose"] = FttxDesignRun(tenant_id=T, name="C5 loose run", status="completed", config={})
    db.add_all([S["linked"], S["loose"]])
    await db.flush()
    return out


async def method(db):
    return (await design_service.design_out(db, T, await design_service.load_design(db, T, S["d"]))).method


async def test_a_design_is_manual_until_the_engine_produces_a_version_then_stays_auto(db, fx):
    assert await method(db) == "manual"                      # only INITIAL
    await version(db, S["d"], 2, "MANUAL")
    assert await method(db) == "manual"
    await version(db, S["d"], 3, "AUTO")
    assert await method(db) == "auto"
    await version(db, S["d"], 4, "MANUAL")                    # hybrid: adjusted by hand afterwards
    assert await method(db) == "auto"
    listed = {x.name: x.method for x in await design_service.list_designs(db, T, str(ref.PROJECT_A))}
    assert listed["C5 method"] == "auto"


async def test_an_imported_run_also_makes_it_auto(db, fx):
    d2 = (await design_service.create_design(db, T, fx.people["engineer"], str(ref.PROJECT_A), DesignCreate(name="C5 imported"))).id
    await version(db, d2, 2, "IMPORTED")
    assert (await design_service.design_out(db, T, await design_service.load_design(db, T, d2))).method == "auto"


@pytest.mark.parametrize("selected_method", ["manual", "auto"])
async def test_creation_persists_selected_method(db, fx, selected_method):
    actor = fx.people["engineer"]
    created = await design_service.create_design(
        db, T, actor, str(ref.PROJECT_A), DesignCreate(name=f"Selected {selected_method}", method=selected_method),
    )
    design = await design_service.load_design(db, T, created.id)
    result = await design_service.design_out(db, T, design)
    assert result.method == result.selected_method == selected_method
    assert result.current_version.creation_method == "INITIAL"
    if selected_method == "manual":
        with pytest.raises(HTTPException, match="Engine runs require a Hybrid design"):
            await auto_design.import_run(db, T, actor, design, str(S["loose"].id), False)


async def test_runs_name_their_design_and_project(db, fx):
    runs = {r.name: r for r in await list_runs(db=db, caller=SimpleNamespace(tenant_id=T))}
    linked, loose = runs["C5 linked run"], runs["C5 loose run"]
    assert str(linked.design_id) == S["d"] and linked.design_name == "C5 method"
    assert linked.project_id == ref.PROJECT_A and linked.project_name == "REF lifecycle project"
    assert loose.design_id is None and loose.project_id is None and loose.project_name is None
    one = await get_run(S["linked"].id, db=db, caller=SimpleNamespace(tenant_id=T))
    assert one.project_name == "REF lifecycle project" and one.design_name == "C5 method"


async def test_another_tenant_never_sees_or_links_these_runs(db, fx):
    runs = {r.name for r in await list_runs(db=db, caller=SimpleNamespace(tenant_id=TB))}
    assert not ({"C5 linked run", "C5 loose run"} & runs)
    # a tenant-B run can't even point at tenant A's design: the composite tenant FK (0110) refuses it
    with pytest.raises(IntegrityError):
        async with db.begin_nested():
            db.add(FttxDesignRun(tenant_id=TB, name="C5 tenant B run", status="completed", config={},
                                 design_id=uuid.UUID(S["d"])))
            await db.flush()
