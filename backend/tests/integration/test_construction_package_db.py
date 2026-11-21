# ============================================================
# OPSYN — tests/integration/test_construction_package_db.py
# Chunk 3.1 (DC-9) against real PostGIS (migration 0121): construction package release.
#   - releasing an approved design makes a package {project}-PKG-000k that references the exact design version and
#     the approved BOQ baseline with its fingerprint; progress and the audit trail name it
#   - the release is refused (409) when what the user was shown is no longer what would be released: another design
#     version, or another BOQ baseline -- nothing is written
#   - a second release in the same project gets the next number; numbers are unique per tenant (DB)
#   - a package's fingerprint never stands without its BOQ link (DB check)
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.catalogue import service as cat
from app.modules.deployment import service as deployment
from app.modules.design import operations, service
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
PRJ = "PRJ-2026-0099"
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


async def approved_design(db, fx, name: str, dx: float) -> uuid.UUID:
    """A small design, approved, with its BOQ approved (so it is releasable)."""
    eng = fx.people["engineer"]
    did = await ref.new_design(db, eng, name)
    x, y = ref.X0 - 0.003 + dx, ref.Y0 - 0.002

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await service.load_design(db, T, str(did)), body))["operation"]
    fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    fat = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12, **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await service.load_design(db, T, str(did)), None)
        for _ in range(2):
            await approval.decide(db, T, fx.people["admin"], str(r["id"]), "APPROVE", None)
    return did


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    await db.execute(text("UPDATE projects SET ticket_number = :n WHERE id = :p"), {"n": PRJ, "p": ref.PROJECT_A})
    pid = (await cat.create_product(db, T, out.people["admin"], {"product_code": "PK-FAT", "product_name": "Package FAT",
                                                                  "unit": "each", "standard_cost": "500"}))["id"]
    await cat.create_mapping(db, T, out.people["admin"], {"feature_kind": "asset", "feature_type": "FAT", "product_id": pid})
    S["d1"] = await approved_design(db, out, "REF package one", 0.0)
    S["d2"] = await approved_design(db, out, "REF package two", 0.0004)
    return out


async def packages(db) -> int:
    return (await db.execute(text("SELECT count(*) FROM deployments WHERE tenant_id = :t"), {"t": T})).scalar_one()


async def test_a_stale_release_is_refused_and_writes_nothing(db, fx):
    design = await service.load_design(db, T, str(S["d1"]))
    g = await approval.gate(db, T, design)
    assert g["can_deploy"] and g["baseline"]
    before = await packages(db)
    with pytest.raises(HTTPException) as exc:                                    # another BOQ than the one shown
        await deployment.deploy(db, T, fx.people["admin"], design, None, str(design.current_version_id), str(uuid.uuid4()))
    assert exc.value.status_code == 409 and f"The BOQ changed since this release was prepared (now {g['baseline']['boq_number']})" in exc.value.detail
    with pytest.raises(HTTPException) as exc:                                    # another design version than the one shown
        await deployment.deploy(db, T, fx.people["admin"], design, None, str(uuid.uuid4()), g["baseline"]["id"])
    assert exc.value.status_code == 409 and "The design changed since this release was prepared" in exc.value.detail
    assert await packages(db) == before


async def test_release_makes_a_package_of_exactly_what_was_shown(db, fx):
    design = await service.load_design(db, T, str(S["d1"]))
    g = await approval.gate(db, T, design)
    out = await deployment.deploy(db, T, fx.people["admin"], design, "Crew A from Monday",
                                  str(design.current_version_id), g["baseline"]["id"])
    row = (await db.execute(text("""
        SELECT package_number, package_seq, version_id, boq_id, boq_content_hash, note FROM deployments WHERE design_id = :d
    """), {"d": S["d1"]})).one()
    assert row.package_number == f"{PRJ}-PKG-0001" and row.package_seq == 1
    assert row.version_id == design.current_version_id
    assert str(row.boq_id) == g["baseline"]["id"] and row.boq_content_hash == g["baseline"]["content_hash"]
    dep = out["deployment"]
    assert dep["package_number"] == f"{PRJ}-PKG-0001" and dep["boq_number"] == g["baseline"]["boq_number"]
    assert dep["boq_content_hash"] == g["baseline"]["content_hash"] and dep["version_no"] == g["baseline"]["version_no"]
    audit_row = (await db.execute(text("""
        SELECT new_data FROM network_audit_log WHERE design_id = :d AND action = 'deployment_started'
        ORDER BY occurred_at DESC LIMIT 1
    """), {"d": S["d1"]})).scalar_one()
    assert audit_row["package"] == f"{PRJ}-PKG-0001" and audit_row["boq"] == g["baseline"]["boq_number"]


async def test_the_next_release_in_the_project_gets_the_next_number(db, fx):
    design = await service.load_design(db, T, str(S["d2"]))
    g = await approval.gate(db, T, design)
    await deployment.deploy(db, T, fx.people["admin"], design, None, str(design.current_version_id), g["baseline"]["id"])
    n = (await db.execute(text("SELECT package_number FROM deployments WHERE design_id = :d"), {"d": S["d2"]})).scalar_one()
    assert n == f"{PRJ}-PKG-0002"


async def test_the_database_keeps_numbers_unique_and_fingerprints_with_their_boq(db, fx):
    one = (await db.execute(text("SELECT * FROM deployments WHERE design_id = :d"), {"d": S["d1"]})).one()
    for sql, params in (
        ("UPDATE deployments SET package_number = :n WHERE design_id = :d", {"n": f"{PRJ}-PKG-0001", "d": S["d2"]}),
        ("UPDATE deployments SET boq_id = NULL WHERE id = :i", {"i": one.id}),   # a fingerprint never without its BOQ
    ):
        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                await db.execute(text(sql), params)
