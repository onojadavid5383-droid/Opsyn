# ============================================================
# OPSYN — tests/integration/test_project_abbreviation_db.py
# Chunk C.9 (user, 2026-11-21) against real PostGIS (migration 0141):
#   - a project may be given an abbreviation when created: optional, 2-10 letters or digits, stored in capitals;
#     another project of the organisation typing one that's held is told it already exists (409), and the
#     database refuses a second holder too; another organisation may use the same one
#   - devices and cables a person adds to the project's designs carry it (FAT-C9T-0001), each tag with its own
#     sequence that counts live codes too; a project without one keeps today's codes; an auto run takes the
#     project's abbreviation unless the run sets its own
#   - at as-built capture the field engineer enters the id on the installed device (DEVICE_ID): reviewed and
#     accepted like a position, never a variation; it replaces the proposed code, which is kept; an id already used
#     by another device of the type, a device not installed yet and a malformed id are refused
#   - the abbreviation is freed when the project's designs have all been handed over, and another project may then
#     take it; the handed-over device keeps the on-site id in the live network
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
import re
import types
import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.all_modules import CreateProjectRequest, create_project
from app.modules.approval import service as approval
from app.modules.deployment import service as deployment
from app.modules.deployment import submissions as sub
from app.modules.design import auto_design, operations, service
from app.modules.design.inputs import parse_input_file
from app.modules.design.schemas import DesignCreate
from app.modules.projects import abbreviation as abbr
from scripts import seed_fttx_reference as ref
from tests.integration.field_helpers import install_and_verify

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
TAG = "C9T"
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


async def new_design(db, who, project_id, name) -> uuid.UUID:
    """A design in the given project with the reference survey inputs (as ref.new_design does for its project)."""
    out = await service.create_design(db, T, who, str(project_id), DesignCreate(name=name))
    d = await service.load_design(db, T, out.id)
    roads = ref._fc([{"type": "Feature", "properties": {"name": n}, "geometry": {"type": "LineString", "coordinates": c}}
                     for n, c in ref.ROAD_LINES])
    homes = ref._fc([{"type": "Feature", "properties": {"Customers": c}, "geometry": {"type": "Point", "coordinates": p}}
                     for p, c in ref.PREMISES])
    await service.save_inputs(db, T, who, d, "road", "roads.geojson", "replace", parse_input_file("road", "roads.geojson", roads))
    await service.save_inputs(db, T, who, d, "homepass", "homes.geojson", "replace",
                              parse_input_file("homepass", "homes.geojson", homes))
    await service.boundary_from_inputs(db, T, who, out.id)
    return d.id


def as_caller(who):
    """The project routes read the caller's tenant; the reference people are plain namespaces."""
    return types.SimpleNamespace(id=who.id, tenant_id=T)


async def code_of(db, table, rid) -> str:
    return (await db.execute(text(f"SELECT asset_code FROM {table} WHERE id = :i"), {"i": rid})).scalar_one()


async def refused(coro, code, words=None):
    with pytest.raises(HTTPException) as e:
        await coro
    assert e.value.status_code == code, e.value.detail
    if words:
        assert words in str(e.value.detail), e.value.detail
    return e.value.detail


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    S["eng"], S["admin"] = out.people["engineer"], out.people["admin"]
    return out


# ── The abbreviation ─────────────────────────────────────────

async def test_an_abbreviation_is_optional_checked_and_unique_while_held(db, fx):
    eng = S["eng"]
    assert (await abbr.availability(db, T, " c9t ")) == {"value": TAG, "valid": True, "available": True, "message": None}
    assert (await abbr.availability(db, T, "C 9"))["valid"] is False
    assert (await abbr.availability(db, T, "")) ["available"] is True

    made = (await create_project(CreateProjectRequest(name="C9 abbreviated", project_type="infrastructure",
                                                      abbreviation=" c9t "), db, as_caller(eng)))["data"]
    S["project"] = uuid.UUID(made["id"])
    assert made["abbreviation"] == TAG and made["abbreviation_released"] is False
    plain = (await create_project(CreateProjectRequest(name="C9 plain", project_type="infrastructure"), db, as_caller(eng)))["data"]
    S["plain"] = uuid.UUID(plain["id"])
    assert plain["abbreviation"] is None                                   # optional

    taken = await abbr.availability(db, T, "c9t")
    assert taken["available"] is False and "already exists" in taken["message"]
    detail = await refused(create_project(CreateProjectRequest(name="C9 second", project_type="infrastructure",
                                                                abbreviation="C9T"), db, as_caller(eng)), 409)
    assert detail["code"] == "ABBREVIATION_EXISTS" and "already exists" in detail["message"]
    for bad in ("X", "TOO-LONG-1", "ABCDEFGHIJK", "c9 t"):
        await refused(create_project(CreateProjectRequest(name="C9 bad", project_type="infrastructure",
                                                          abbreviation=bad), db, as_caller(eng)), 422)
    # Another organisation is free to use the same abbreviation
    assert (await abbr.availability(db, ref.TENANT_B, TAG))["available"] is True


async def test_the_database_refuses_a_second_holder(db, fx):
    async with db.begin_nested() as sp:
        with pytest.raises(IntegrityError) as e:
            await db.execute(text("""
                INSERT INTO projects (tenant_id, name, project_type, pipeline_status, auto_generated, updated_at, abbreviation)
                VALUES (:t, 'C9 race', 'internal', 'not_started', false, now(), :a)
            """), {"t": T, "a": TAG})
        assert "uq_projects_abbreviation_held" in str(e.value)
        await sp.rollback()
    async with db.begin_nested() as sp:                          # lower case is not stored
        with pytest.raises(IntegrityError):
            await db.execute(text("""
                INSERT INTO projects (tenant_id, name, project_type, pipeline_status, auto_generated, updated_at, abbreviation)
                VALUES (:t, 'C9 lower', 'internal', 'not_started', false, now(), 'c9x')
            """), {"t": T})
        await sp.rollback()


# ── Device codes ─────────────────────────────────────────────

async def test_manual_devices_and_cables_carry_the_project_abbreviation(db, fx):
    eng = S["eng"]
    S["design"] = await new_design(db, eng, S["project"], "C9 manual design")
    load = lambda: service.load_design(db, T, str(S["design"]))   # noqa: E731

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(), body))["operation"]
    x, y = ref.X0 - 0.004, ref.Y0 - 0.003
    S["xy"] = (x, y)
    fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    fat = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    fat2 = (await op(op="ADD_ASSET", asset_type="FAT", lng=x + 0.0006, lat=y + 0.0008))["asset_id"]
    S.update(fdt=fdt, fat=fat, fat2=fat2)
    fat_code, fat2_code = await code_of(db, "net_assets", fat), await code_of(db, "net_assets", fat2)
    assert re.fullmatch(rf"FAT-{TAG}-\d{{4}}", fat_code), fat_code
    assert int(fat2_code[-4:]) == int(fat_code[-4:]) + 1                       # its own sequence
    assert re.fullmatch(rf"FDT-{TAG}-\d{{4}}", await code_of(db, "net_assets", fdt))
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
             **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
             **{"from": {"asset_id": fdt}, "to": {"asset_id": fat2}})
    cables = (await db.execute(text("SELECT asset_code FROM net_cables WHERE design_id = :d"), {"d": S["design"]})).scalars().all()
    assert cables and all(re.fullmatch(rf"[A-Z0-9_]+-{TAG}-\d{{4}}", c) for c in cables), cables

    # The sequence counts live codes: a live FAT-C9T-0050 makes the next one 0051
    await db.execute(text("""
        INSERT INTO net_assets (tenant_id, asset_code, asset_type, name, geom, lifecycle_status)
        VALUES (:t, :c, 'FAT', 'C9 live', ST_SetSRID(ST_MakePoint(:x, :y), 4326), 'ACTIVE')
    """), {"t": T, "c": f"FAT-{TAG}-0050", "x": x + 0.002, "y": y})
    fat3 = (await op(op="ADD_ASSET", asset_type="FAT", lng=x + 0.0012, lat=y + 0.0008))["asset_id"]
    assert await code_of(db, "net_assets", fat3) == f"FAT-{TAG}-0051"
    await op(op="DELETE_ASSET", id=fat3)

    # A project without an abbreviation keeps today's codes
    plain = await new_design(db, eng, S["plain"], "C9 plain design")
    d = await service.load_design(db, T, str(plain))
    a = (await operations.apply_operation(db, T, eng, d, {"op": "ADD_ASSET", "asset_type": "FAT", "lng": x, "lat": y - 0.001}))
    assert re.fullmatch(r"FAT-\d{4,}", await code_of(db, "net_assets", a["operation"]["asset_id"]))


async def test_an_auto_run_takes_the_project_abbreviation_unless_it_sets_its_own(db, fx, monkeypatch):
    from app.tasks import fttx_design_run
    monkeypatch.setattr(fttx_design_run.run_fttx_design_task, "delay", lambda run_id: types.SimpleNamespace(id=f"t-{run_id}"))
    eng = S["eng"]
    auto = await new_design(db, eng, S["project"], "C9 auto design")
    out = await auto_design.queue_generate(db, T, eng, await service.load_design(db, T, str(auto)), {"coverage_pct": 100}, False)
    cfg = (await db.execute(text("SELECT config FROM fttx_design_runs WHERE id = CAST(:r AS uuid)"), {"r": out["run_id"]})).scalar_one()
    assert cfg["project_abbreviation"] == TAG
    await auto_design.cancel_generate(db, T, await service.load_design(db, T, str(auto)))
    out2 = await auto_design.queue_generate(db, T, eng, await service.load_design(db, T, str(auto)),
                                            {"coverage_pct": 100, "project_abbreviation": "OWN"}, True)
    cfg2 = (await db.execute(text("SELECT config FROM fttx_design_runs WHERE id = CAST(:r AS uuid)"), {"r": out2["run_id"]})).scalar_one()
    assert cfg2["project_abbreviation"] == "OWN"
    await auto_design.cancel_generate(db, T, await service.load_design(db, T, str(auto)))
    await db.execute(text("UPDATE designs SET status = 'REJECTED' WHERE id = :d"), {"d": auto})   # won't be built


# ── The id on the installed device ───────────────────────────

async def test_the_on_site_id_replaces_the_proposed_code_after_review(db, fx):
    eng, admin = S["eng"], S["admin"]
    load = lambda: service.load_design(db, T, str(S["design"]))   # noqa: E731
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    await deployment.deploy(db, T, admin, await load(), None)

    # Not installed yet: refused
    await refused(sub.submit(db, T, eng, await load(), "DEVICE_ID", S["fat"], {"device_id": "SITE-C9-001"}), 409, "isn't installed")
    await deployment.advance(db, T, admin, await load(), [{"kind": "asset", "id": str(S["fat"])},
                                                          {"kind": "asset", "id": str(S["fat2"])}], "install", None)
    proposed = await code_of(db, "net_assets", S["fat"])
    for bad in ("", "   ", "has space", "x" * 101, "-leading"):
        await refused(sub.submit(db, T, eng, await load(), "DEVICE_ID", S["fat"], {"device_id": bad}), 422)
    # Another device's code (live, same type) is refused
    await refused(sub.submit(db, T, eng, await load(), "DEVICE_ID", S["fat"], {"device_id": f"FAT-{TAG}-0050"}),
                  409, "already the code of another device in the live network")
    # ... and so is a code used by another device of this design
    other = await code_of(db, "net_assets", S["fat2"])
    await refused(sub.submit(db, T, eng, await load(), "DEVICE_ID", S["fat"], {"device_id": other}), 409, "in this design")

    s = await sub.submit(db, T, eng, await load(), "DEVICE_ID", S["fat"], {"device_id": "SITE-C9-001"})
    assert s["needs_variation"] is False and s["measure"] == {"measure": "device_id"}
    assert await code_of(db, "net_assets", S["fat"]) == proposed                # nothing changes before review
    await sub.accept(db, T, admin, await load(), s["id"])
    row = (await db.execute(text("SELECT asset_code, proposed_code FROM net_assets WHERE id = :i"), {"i": S["fat"]})).one()
    assert tuple(row) == ("SITE-C9-001", proposed)


async def test_handover_keeps_the_site_id_and_frees_the_abbreviation(db, fx):
    admin = S["admin"]
    load = lambda: service.load_design(db, T, str(S["design"]))   # noqa: E731
    assert await abbr.held(db, S["project"]) == TAG
    items = [{"kind": "asset", "id": str(S[k])} for k in ("fdt", "fat", "fat2")] + [
        {"kind": "cable", "id": str(c)} for c in (await db.execute(text(
            "SELECT id FROM net_cables WHERE design_id = :d AND deleted_at IS NULL"), {"d": S["design"]})).scalars()]
    await install_and_verify(db, T, admin, await load(), items)
    await deployment.promote(db, T, admin, await load())

    live = (await db.execute(text("""
        SELECT asset_code, proposed_code, design_id FROM net_assets WHERE id = :i"""), {"i": S["fat"]})).one()
    assert live.design_id is None and live.asset_code == "SITE-C9-001" and live.proposed_code.startswith(f"FAT-{TAG}-")
    released = (await db.execute(text("SELECT abbreviation, abbreviation_released_at FROM projects WHERE id = :p"),
                                 {"p": S["project"]})).one()
    assert released.abbreviation == TAG and released.abbreviation_released_at is not None      # kept as history
    assert await abbr.held(db, S["project"]) is None
    # Free again: another project may take it, and its devices continue the tag's sequence (no repeated code)
    assert (await abbr.availability(db, T, TAG))["available"] is True
    again = (await create_project(CreateProjectRequest(name="C9 reuse", project_type="infrastructure",
                                                       abbreviation=TAG), db, as_caller(S["eng"])))["data"]
    assert again["abbreviation"] == TAG


async def test_an_open_design_keeps_the_abbreviation_held(db, fx):
    eng = S["eng"]
    p = (await create_project(CreateProjectRequest(name="C9 open", project_type="infrastructure", abbreviation="C9OPEN"),
                              db, as_caller(eng)))["data"]
    pid = uuid.UUID(p["id"])
    d1 = await new_design(db, eng, pid, "C9 open one")
    d2 = await new_design(db, eng, pid, "C9 open two")
    await db.execute(text("UPDATE designs SET status = 'DEPLOYED' WHERE id = :d"), {"d": d1})
    assert await abbr.release_if_handed_over(db, pid) is False                  # d2 is still to be built
    await db.execute(text("UPDATE designs SET status = 'SUPERSEDED' WHERE id = :d"), {"d": d2})
    assert await abbr.release_if_handed_over(db, pid) is True                   # superseded: never built
    assert await abbr.release_if_handed_over(db, pid) is False                  # once
