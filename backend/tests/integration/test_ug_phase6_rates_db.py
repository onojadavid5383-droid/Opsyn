# ============================================================
# OPSYN — tests/integration/test_ug_phase6_rates_db.py
# Underground plan Phase 6, slice 1b, against PostGIS (migration 0146):
#   cost items   map a civil-works item to a product; persist, deactivate, audited (P6-S04), 409 on a duplicate
#   P6-S01       another tenant's product can't be linked; the worker's rate loader reads the run tenant's rates
#                only (it connects as the system role), active rows only
#   P6-S02       rates are numeric end to end (Decimal), never float; no rate on the product = no rate
#   P6-S03       a cost item body can't carry a rate
#   P6-E06       a re-run reads the current rates (the stored run keeps the ones it was costed with)
#   DB           the CHECK refuses an unknown item code; the FK refuses another tenant's product
# Tenant isolation through the restricted app role: tests/integration/test_tenant_sweep_db.py (picks up ug_cost_items).
# ============================================================
import os
import types
import uuid
from decimal import Decimal

import pytest
import pytest_asyncio
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.modules.fttx_designer import civil_catalogue as civil
from app.tasks.fttx_design_run import load_underground_rates

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]

TENANT_A = uuid.UUID("00000000-0000-0000-0000-000000000001")
TENANT_B = uuid.UUID("00000000-0000-0000-0000-0000000006b0")
CALLER = types.SimpleNamespace(id=None, username="ug-p6", staff_profile=None)
TAG = uuid.uuid4().hex[:6].upper()


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def db():
    engine = create_async_engine(DB_URL)
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        await session.execute(text("INSERT INTO tenants (id, name, slug) VALUES (:b, 'UG P6 B', 'ug-p6-b') "
                                   "ON CONFLICT (id) DO NOTHING"), {"b": TENANT_B})
        await session.execute(text("DELETE FROM ug_cost_items WHERE tenant_id IN (:a, :b)"), {"a": TENANT_A, "b": TENANT_B})
        try:
            yield session
        finally:
            await session.close()
            await trans.rollback()
    await engine.dispose()


async def product(db, tenant, code, cost):
    return (await db.execute(text(
        "INSERT INTO products (tenant_id, product_code, product_name, category, unit, standard_cost) "
        "VALUES (:t, :c, :c, 'material', 'm', :s) RETURNING id"),
        {"t": tenant, "c": f"{code}-{TAG}", "s": cost})).scalar()


async def test_a_cost_item_persists_is_listed_with_its_rate_and_is_audited(db):
    pid = await product(db, TENANT_A, "TRENCH", Decimal("45.50"))
    made = await civil.create(db, TENANT_A, CALLER, "cost", civil.CostItemIn(item_code="TRENCH_DUCT", product_id=pid))
    assert made["item_code"] == "TRENCH_DUCT" and made["is_active"] is True
    listed = await civil.list_catalogue(db, TENANT_A)
    row = next(r for r in listed["cost_items"] if r["item_code"] == "TRENCH_DUCT")
    assert row["standard_cost"] == "45.50" and row["product_code"] == f"TRENCH-{TAG}"
    assert listed["currency"] and len(listed["currency"]) == 3
    with pytest.raises(HTTPException) as dup:
        await civil.create(db, TENANT_A, CALLER, "cost", civil.CostItemIn(item_code="TRENCH_DUCT", product_id=pid))
    assert dup.value.status_code == 409
    await civil.deactivate(db, TENANT_A, CALLER, "cost", uuid.UUID(made["id"]))
    actions = (await db.execute(text(
        "SELECT action FROM infrastructure_audit_log WHERE tenant_id = :t AND asset_type = 'ug_cost_item' "
        "AND asset_key = 'TRENCH_DUCT' ORDER BY timestamp"), {"t": TENANT_A})).scalars().all()
    assert actions[-2:] == ["create", "update"]


async def test_p6_s01_another_tenants_product_is_refused(db):
    theirs = await product(db, TENANT_B, "B-HDD", Decimal("99.00"))
    with pytest.raises(HTTPException) as exc:
        await civil.create(db, TENANT_A, CALLER, "cost", civil.CostItemIn(item_code="CROSSING_HDD", product_id=theirs))
    assert exc.value.status_code == 400
    with pytest.raises(IntegrityError):                                # and the FK, whatever the API does
        async with db.begin_nested():
            await db.execute(text("INSERT INTO ug_cost_items (tenant_id, item_code, product_id) VALUES (:t, 'CROSSING_HDD', :p)"),
                             {"t": TENANT_A, "p": theirs})


async def test_the_database_refuses_an_unknown_item_code(db):
    pid = await product(db, TENANT_A, "ODD", Decimal("1.00"))
    with pytest.raises(IntegrityError):
        async with db.begin_nested():
            await db.execute(text("INSERT INTO ug_cost_items (tenant_id, item_code, product_id) VALUES (:t, 'GOLD_PLATING', :p)"),
                             {"t": TENANT_A, "p": pid})


@pytest.mark.parametrize("body", [
    {"item_code": "TRENCH_DUCT", "product_id": str(uuid.uuid4()), "rate": "0.01"},          # P6-S03
    {"item_code": "TRENCH_DUCT", "product_id": str(uuid.uuid4()), "standard_cost": 1},
    {"item_code": "GOLD_PLATING", "product_id": str(uuid.uuid4())},
    {"item_code": "TRENCH_DUCT"},
    {"item_code": "TRENCH_DUCT", "product_id": str(uuid.uuid4()), "tenant_id": str(TENANT_B)},
])
def test_p6_s03_a_cost_item_body_carries_no_rate(body):
    with pytest.raises(ValidationError):
        civil.CostItemIn(**body)


async def test_a_cost_item_always_has_a_product(db):
    pid = await product(db, TENANT_A, "INSTALL", Decimal("120.00"))
    made = await civil.create(db, TENANT_A, CALLER, "cost", civil.CostItemIn(item_code="CHAMBER_INSTALL", product_id=pid))
    with pytest.raises(HTTPException) as exc:
        await civil.update(db, TENANT_A, CALLER, "cost", uuid.UUID(made["id"]), civil.CostItemPatch(product_id=None))
    assert exc.value.status_code == 400


async def test_the_worker_loads_the_run_tenants_active_rates_as_decimals(db):
    # tenant A: an HDD item and a priced duct type; an unpriced product; tenant B: its own trench item
    hdd = await product(db, TENANT_A, "HDD", Decimal("180.1250"))
    await civil.create(db, TENANT_A, CALLER, "cost", civil.CostItemIn(item_code="CROSSING_HDD", product_id=hdd))
    unpriced = await product(db, TENANT_A, "REUSE", None)
    await civil.create(db, TENANT_A, CALLER, "cost", civil.CostItemIn(item_code="REUSE_DUCT", product_id=unpriced))
    duct_product = await product(db, TENANT_A, "HDPE8", Decimal("7.25"))
    await civil.create(db, TENANT_A, CALLER, "duct", civil.DuctTypeIn(
        code=f"D8-{TAG}", name="HDPE 8-way", material="HDPE", internal_diameter_mm=41, external_diameter_mm=50,
        ways=8, product_id=duct_product))
    b_trench = await product(db, TENANT_B, "B-TRENCH", Decimal("1.00"))
    await civil.create(db, TENANT_B, CALLER, "cost", civil.CostItemIn(item_code="TRENCH_BLOWN", product_id=b_trench))

    card = await load_underground_rates(db, TENANT_A)
    assert card.rates["CROSSING_HDD"] == (Decimal("180.13"), f"HDD-{TAG}")          # products: numeric(15,2)
    assert isinstance(card.rates["CROSSING_HDD"][0], Decimal)
    assert card.rates[f"DUCT:D8-{TAG}"] == (Decimal("7.25"), f"HDPE8-{TAG}")
    assert "REUSE_DUCT" not in card.rates                              # no standard_cost: no rate, never 0
    assert "TRENCH_BLOWN" not in card.rates                            # tenant B's
    assert len(card.currency) == 3


async def test_p6_e06_a_re_run_reads_the_current_rate(db):
    pid = await product(db, TENANT_A, "OPEN", Decimal("60.00"))
    await civil.create(db, TENANT_A, CALLER, "cost", civil.CostItemIn(item_code="CROSSING_OPEN_CUT", product_id=pid))
    before = (await load_underground_rates(db, TENANT_A)).rates["CROSSING_OPEN_CUT"][0]
    await db.execute(text("UPDATE products SET standard_cost = 75.00 WHERE id = :p"), {"p": pid})
    after = (await load_underground_rates(db, TENANT_A)).rates["CROSSING_OPEN_CUT"][0]
    assert (before, after) == (Decimal("60.00"), Decimal("75.00"))


async def test_inactive_items_and_products_give_no_rate(db):
    pid = await product(db, TENANT_A, "BURY", Decimal("30.00"))
    made = await civil.create(db, TENANT_A, CALLER, "cost", civil.CostItemIn(item_code="TRENCH_DIRECT_BURIED", product_id=pid))
    assert "TRENCH_DIRECT_BURIED" in (await load_underground_rates(db, TENANT_A)).rates
    await civil.deactivate(db, TENANT_A, CALLER, "cost", uuid.UUID(made["id"]))
    assert "TRENCH_DIRECT_BURIED" not in (await load_underground_rates(db, TENANT_A)).rates
