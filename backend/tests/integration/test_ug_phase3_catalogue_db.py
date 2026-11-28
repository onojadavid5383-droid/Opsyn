# ============================================================
# OPSYN — tests/integration/test_ug_phase3_catalogue_db.py
# Underground plan Phase 3 against PostGIS (migration 0145):
#   P3-E08   create / update / deactivate chamber and duct types; they persist
#   P3-S02   a product of another tenant can't be linked
#   P3-S03   the database CHECKs refuse impossible rows, whatever the API does
#   P3-S04   every write is audited (infrastructure_audit_log)
#   SEC-TENANT-02  the worker's loader reads the run tenant's active rows only (it connects as the system role)
# Tenant isolation through the restricted app role is covered for every tenant table by
# tests/integration/test_tenant_sweep_db.py, which picks up ug_chamber_types / ug_duct_types by itself.
# ============================================================
import os
import types
import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.modules.fttx_designer import civil_catalogue as civil
from app.tasks.fttx_design_run import load_underground_catalogue

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]

TENANT_A = uuid.UUID("00000000-0000-0000-0000-000000000001")
TENANT_B = uuid.UUID("00000000-0000-0000-0000-0000000003b0")
CALLER = types.SimpleNamespace(id=None, username="ug-p3", staff_profile=None)
TAG = uuid.uuid4().hex[:6].upper()


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def db():
    engine = create_async_engine(DB_URL)
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        await session.execute(text("INSERT INTO tenants (id, name, slug) VALUES (:b, 'UG P3 B', 'ug-p3-b') "
                                   "ON CONFLICT (id) DO NOTHING"), {"b": TENANT_B})
        try:
            yield session
        finally:
            await session.close()
            await trans.rollback()
    await engine.dispose()


def chamber(code, **kw):
    return civil.ChamberTypeIn(**{"code": code, "name": code, "kind": "handhole", "size_class": "MEDIUM",
                                  "internal_length_mm": 900, "internal_width_mm": 900, "internal_depth_mm": 900,
                                  "device_slots": 4, "duct_entries": 6, **kw})


async def test_create_update_deactivate_persist_and_are_audited(db):
    created = await civil.create(db, TENANT_A, CALLER, "chamber", chamber(f"P3-{TAG}"))
    assert created["device_slots"] == 4 and created["is_active"] is True
    updated = await civil.update(db, TENANT_A, CALLER, "chamber", uuid.UUID(created["id"]),
                                 civil.ChamberTypePatch(device_slots=8))
    assert updated["device_slots"] == 8
    gone = await civil.deactivate(db, TENANT_A, CALLER, "chamber", uuid.UUID(created["id"]))
    assert gone["is_active"] is False
    listed = {c["code"]: c for c in (await civil.list_catalogue(db, TENANT_A))["chambers"]}
    assert listed[f"P3-{TAG}"]["is_active"] is False                                  # deactivated, never deleted
    actions = (await db.execute(text(
        "SELECT action FROM infrastructure_audit_log WHERE tenant_id = :t AND asset_type = 'ug_chamber_type' "
        "AND asset_key = :k ORDER BY timestamp"), {"t": TENANT_A, "k": f"P3-{TAG}"})).scalars().all()
    assert actions == ["create", "update", "update"]


async def test_duplicate_code_is_a_conflict(db):
    await civil.create(db, TENANT_A, CALLER, "duct", civil.DuctTypeIn(
        code=f"D-{TAG}", name="HDPE 50", material="HDPE", internal_diameter_mm=41, external_diameter_mm=50, ways=1))
    with pytest.raises(HTTPException) as exc:
        await civil.create(db, TENANT_A, CALLER, "duct", civil.DuctTypeIn(
            code=f"D-{TAG}", name="again", material="HDPE", internal_diameter_mm=41, external_diameter_mm=50, ways=1))
    assert exc.value.status_code == 409


async def test_another_tenants_product_cannot_be_linked(db):
    product = (await db.execute(text(
        "INSERT INTO products (tenant_id, product_code, product_name, category, unit) "
        "VALUES (:t, :c, 'B handhole', 'material', 'no.') RETURNING id"), {"t": TENANT_B, "c": f"B-{TAG}"})).scalar()
    with pytest.raises(HTTPException) as exc:
        await civil.create(db, TENANT_A, CALLER, "chamber", chamber(f"X-{TAG}", product_id=product))
    assert exc.value.status_code == 400
    with pytest.raises(IntegrityError):                                # and the database refuses it too
        async with db.begin_nested():
            await db.execute(text(
                "INSERT INTO ug_chamber_types (tenant_id, code, name, kind, size_class, internal_length_mm, "
                "internal_width_mm, internal_depth_mm, device_slots, duct_entries, product_id) "
                "VALUES (:t, :c, 'x', 'handhole', 'SMALL', 600, 600, 600, 2, 4, :p)"),
                {"t": TENANT_A, "c": f"FK-{TAG}", "p": product})


@pytest.mark.parametrize("column, value", [
    ("device_slots", 100), ("reserve_pct", 95), ("internal_length_mm", 50), ("kind", "'pit'"), ("size_class", "'HUGE'"),
])
async def test_database_checks_refuse_impossible_chambers(db, column, value):
    values = {"device_slots": 2, "reserve_pct": 25, "internal_length_mm": 600, "kind": "'handhole'", "size_class": "'SMALL'"}
    values[column] = value
    with pytest.raises(IntegrityError):
        async with db.begin_nested():
            await db.execute(text(
                f"INSERT INTO ug_chamber_types (tenant_id, code, name, kind, size_class, internal_length_mm, "
                f"internal_width_mm, internal_depth_mm, device_slots, duct_entries, reserve_pct) VALUES "
                f"(:t, :c, 'x', {values['kind']}, {values['size_class']}, {values['internal_length_mm']}, 600, 600, "
                f"{values['device_slots']}, 4, {values['reserve_pct']})"), {"t": TENANT_A, "c": f"CK-{column}-{TAG}"})


async def test_database_checks_refuse_impossible_ducts(db):
    with pytest.raises(IntegrityError):
        async with db.begin_nested():
            await db.execute(text(
                "INSERT INTO ug_duct_types (tenant_id, code, name, material, internal_diameter_mm, external_diameter_mm, "
                "ways) VALUES (:t, :c, 'x', 'HDPE', 50, 40, 1)"), {"t": TENANT_A, "c": f"CKD-{TAG}"})


async def test_the_worker_loads_only_this_tenants_active_types(db):
    await civil.create(db, TENANT_A, CALLER, "chamber", chamber(f"A-ON-{TAG}", device_slots=6))
    off = await civil.create(db, TENANT_A, CALLER, "chamber", chamber(f"A-OFF-{TAG}"))
    await civil.deactivate(db, TENANT_A, CALLER, "chamber", uuid.UUID(off["id"]))
    await civil.create(db, TENANT_B, CALLER, "chamber", chamber(f"B-{TAG}", device_slots=10))
    catalogue = await load_underground_catalogue(db, TENANT_A)
    codes = {c.code for c in catalogue.chambers}
    assert f"A-ON-{TAG}" in codes and f"A-OFF-{TAG}" not in codes and f"B-{TAG}" not in codes
    assert catalogue.source == "tenant"
