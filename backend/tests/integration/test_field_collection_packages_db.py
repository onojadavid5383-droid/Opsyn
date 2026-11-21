# ============================================================
# OPSYN — tests/integration/test_field_collection_packages_db.py
# Chunk 4.5 (DC-8) against real PostGIS: the field-collection bridge finds the work item's OWN construction package
# when a design has several in construction (0130).
#   - asked without a package, "the design's open package" is ambiguous: refused (409, "say which one")
#   - the work item's package (by its deployment_id) is found, whichever of the two it is
#   - a package that is no longer in construction is refused
# The bridge's other steps need the workstream's own harness (ODK Central, restricted roles); this checks the package
# resolution it now relies on (delivery._package and _require_open(package_id=...)).
# ============================================================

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
from app.modules.design import operations, service
from app.modules.field_collection import delivery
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
    S["design"] = await ref.new_design(db, eng, "REF field collection packages")
    x, y = ref.X0 - 0.004, ref.Y0 - 0.004
    areas = []
    for dx in (0.0, 0.002):
        async def op(**body):
            return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
        fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=x + dx, lat=y))["asset_id"]
        fat = (await op(op="ADD_ASSET", asset_type="FAT", lng=x + dx, lat=y + 0.0006))["asset_id"]
        await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
        cable = (await db.execute(text("SELECT id FROM net_cables WHERE source_asset_id = :f"), {"f": fdt})).scalar_one()
        areas.append([{"kind": "asset", "id": fdt}, {"kind": "asset", "id": fat}, {"kind": "cable", "id": str(cable)}])
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    S["pkg"] = []
    for items in areas:
        p = await deployment.deploy(db, T, admin, await load(db), None, items=items)
        S["pkg"].append(p["deployment"]["id"])
    return out


async def test_two_packages_in_construction_make_the_old_question_ambiguous(db, fx):
    sp = await db.begin_nested()
    try:
        with pytest.raises(HTTPException) as exc:
            await deployment._require_open(db, await load(db))          # what the bridge used to ask
        assert exc.value.status_code == 409 and "say which one" in exc.value.detail
    finally:
        await sp.rollback()


@pytest.mark.parametrize("which", [0, 1])
async def test_the_work_items_own_package_is_found(db, fx, which):
    item = {"design_id": S["design"], "deployment_id": __import__("uuid").UUID(S["pkg"][which])}
    await delivery._package(db, item)                                    # no error: its package is in construction
    dep = await deployment._require_open(db, await load(db), package_id=item["deployment_id"])
    assert str(dep.id) == S["pkg"][which]


async def test_a_package_no_longer_in_construction_is_refused(db, fx):
    import uuid
    sp = await db.begin_nested()
    try:
        await db.execute(text("UPDATE deployments SET status = 'ACCEPTED', accepted_at = now() WHERE id = :p"),
                         {"p": uuid.UUID(S["pkg"][1])})
        item = {"design_id": S["design"], "deployment_id": uuid.UUID(S["pkg"][1])}
        with pytest.raises(HTTPException) as exc:
            await delivery._package(db, item)
        assert exc.value.status_code == 409
        with pytest.raises(HTTPException) as exc:
            await deployment._require_open(db, await load(db), package_id=item["deployment_id"])
        assert exc.value.status_code == 409 and "accepted as built" in exc.value.detail
    finally:
        await sp.rollback()
