# ============================================================
# OPSYN — tests/integration/test_catalogue_db.py
# Chunk 2.3 against real PostGIS (migration 0117): the product catalogue.
#   - products: Decimal rates with their date; codes unique per tenant;
#     a rate change moves rate_updated_at, other edits don't; audited
#   - templates: folders of products, optionally linked to a design feature
#     type; items replaced as a whole; inactive/duplicate products refused;
#     a product in a template can't be deleted, only deactivated
#   - mappings and length classes: validated, unique, resolvable
#   - catalogue.manage is registered and only granted users hold it
#   - tenant-safe (composite FK + RLS)
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
from decimal import Decimal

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
from app.modules.catalogue.rules import LengthClass, Mapping, classify_length, resolve_mapping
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


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    return await ref.build(db)


async def refused(coro, code: int, says: str = "") -> str:
    with pytest.raises(HTTPException) as exc:
        await coro
    assert exc.value.status_code == code, exc.value.detail
    assert says in exc.value.detail, exc.value.detail
    return exc.value.detail


# ── Products ─────────────────────────────────────────────────

async def test_products_have_exact_rates_with_their_date(db, fx):
    admin = fx.people["admin"]
    p = await cat.create_product(db, T, admin, {"product_code": "CAT-POLE-9M", "product_name": "Pole 9 m",
                                                 "unit": "each", "standard_cost": "45000.50"})
    assert p["standard_cost"] == "45000.50" and p["rate_updated_at"] and p["category"] == "material" and p["is_active"]
    S["pole"] = p
    for code in ("CAT-CLAMP", "CAT-BRACKET", "CAT-FAT-8", "CAT-B2B-12", "CAT-DROP-50", "CAT-DROP-100", "CAT-B2B-BULK"):
        S[code] = await cat.create_product(db, T, admin, {"product_code": code, "product_name": code.title(),
                                                           "unit": "m" if "BULK" in code else "each", "standard_cost": 100})
    assert (await db.execute(text("SELECT pg_typeof(standard_cost)::text FROM products LIMIT 1"))).scalar_one() == "numeric"


@pytest.mark.parametrize("body, code, says", [
    ({"product_code": "CAT-POLE-9M", "product_name": "Again", "unit": "each"}, 409, "already exists"),
    ({"product_code": "X1", "product_name": "Neg", "unit": "each", "standard_cost": -1}, 422, "at least 0"),
    ({"product_code": "X2", "product_name": "Cents", "unit": "each", "standard_cost": "1.005"}, 422, "decimal places"),
    ({"product_code": "X3", "product_name": "Cat", "unit": "each", "category": "food"}, 422, "category"),
    ({"product_code": "X4", "product_name": "Odd", "unit": "each", "colour": "red"}, 422, "Unknown fields"),
    ({"product_code": "X5", "product_name": "No unit"}, 422, "unit is required"),
    ({"product_code": "X6", "product_name": "Bool", "unit": "each", "standard_cost": True}, 422, "must be a number"),
])
async def test_bad_products_are_refused(db, fx, body, code, says):
    await refused(cat.create_product(db, T, fx.people["admin"], body), code, says)


async def test_only_a_rate_change_moves_the_rate_date_and_every_change_is_audited(db, fx):
    admin, pid = fx.people["admin"], S["pole"]["id"]
    await db.execute(text("UPDATE products SET rate_updated_at = rate_updated_at - interval '1 day' WHERE id = :p"),
                     {"p": pid})
    before = (await db.execute(text("SELECT rate_updated_at FROM products WHERE id = :p"), {"p": pid})).scalar_one()
    renamed = await cat.update_product(db, T, admin, pid, {"product_name": "Pole 9 m (wood)"})
    assert renamed["rate_updated_at"] == before.isoformat()
    repriced = await cat.update_product(db, T, admin, pid, {"standard_cost": "47500"})
    assert repriced["standard_cost"] == "47500.00" and repriced["rate_updated_at"] > before.isoformat()
    log = (await db.execute(text("""
        SELECT action, old_data, new_data FROM infrastructure_audit_log
        WHERE asset_type = 'product' AND asset_id = :p ORDER BY timestamp, action
    """), {"p": pid})).all()
    assert [r.action for r in log] == ["create", "update", "update"]
    assert log[2].old_data == {"standard_cost": "45000.50"} and log[2].new_data == {"standard_cost": "47500.00"}


# ── Templates ────────────────────────────────────────────────

async def test_a_template_is_a_folder_of_products_linked_to_a_feature_type(db, fx):
    admin = fx.people["admin"]
    t = await cat.create_template(db, T, admin, {
        "name": "Pole template", "description": "Everything one pole needs", "feature_kind": "asset", "feature_type": "POLE",
        "items": [{"product_id": S["pole"]["id"], "quantity": 1}, {"product_id": S["CAT-CLAMP"]["id"], "quantity": 2},
                  {"product_id": S["CAT-BRACKET"]["id"], "quantity": "1.5", "note": "half a bracket kit"}]})
    assert (t["feature_kind"], t["feature_type"]) == ("asset", "POLE")
    assert [(i["product_code"], i["quantity"]) for i in t["items"]] == [
        ("CAT-POLE-9M", "1.000"), ("CAT-CLAMP", "2.000"), ("CAT-BRACKET", "1.500")]
    S["tpl"] = t
    listed = await cat.list_templates(db, T)
    assert [(x["name"], x["items"]) for x in listed if x["name"] == "Pole template"] == [("Pole template", 3)]
    # items are replaced as a whole
    t2 = await cat.update_template(db, T, admin, t["id"], {"items": [{"product_id": S["pole"]["id"], "quantity": 1}]})
    assert [i["product_code"] for i in t2["items"]] == ["CAT-POLE-9M"]
    t3 = await cat.update_template(db, T, admin, t["id"], {"feature_kind": None, "feature_type": None})
    assert t3["feature_kind"] is None                                                      # can be unlinked


@pytest.mark.parametrize("case", ["same name", "inactive product", "twice", "zero", "bad type", "kind only",
                                  "other tenant product"])
async def test_bad_templates_are_refused(db, fx, case):
    admin = fx.people["admin"]
    sp = await db.begin_nested()
    try:
        items = [{"product_id": S["CAT-CLAMP"]["id"], "quantity": 1}]
        body = {"name": f"T {case}", "items": items}
        if case == "same name":
            body["name"] = "POLE TEMPLATE"                                                # names are case-insensitive
            await refused(cat.create_template(db, T, admin, body), 409, "already exists")
        elif case == "inactive product":
            await cat.update_product(db, T, admin, S["CAT-CLAMP"]["id"], {"is_active": False})
            await refused(cat.create_template(db, T, admin, body), 422, "inactive")
        elif case == "twice":
            body["items"] = items * 2
            await refused(cat.create_template(db, T, admin, body), 422, "twice")
        elif case == "zero":
            body["items"] = [{"product_id": S["CAT-CLAMP"]["id"], "quantity": 0}]
            await refused(cat.create_template(db, T, admin, body), 422, "more than 0")
        elif case == "bad type":
            body |= {"feature_kind": "asset", "feature_type": "PYLON"}
            await refused(cat.create_template(db, T, admin, body), 422, "Unknown asset type")
        elif case == "kind only":
            body |= {"feature_kind": "cable"}
            await refused(cat.create_template(db, T, admin, body), 422, "Unknown cable type")
        else:
            other = (await db.execute(text("""
                INSERT INTO products (tenant_id, product_code, product_name, category, unit)
                VALUES (:t, 'B-ONLY', 'Tenant B item', 'material', 'each') RETURNING id
            """), {"t": ref.TENANT_B})).scalar_one()
            body["items"] = [{"product_id": str(other), "quantity": 1}]
            await refused(cat.create_template(db, T, admin, body), 422, "don't exist")
    finally:
        await sp.rollback()


async def test_a_product_in_a_template_is_deactivated_never_deleted(db, fx):
    sp = await db.begin_nested()
    try:
        with pytest.raises(DBAPIError) as exc:
            await db.execute(text("DELETE FROM products WHERE id = :p"), {"p": S["pole"]["id"]})
        assert "fk_template_items_product" in str(exc.value.orig)
    finally:
        await sp.rollback()
    off = await cat.update_product(db, T, fx.people["admin"], S["pole"]["id"], {"is_active": False})
    assert off["is_active"] is False
    assert S["pole"]["id"] not in [p["id"] for p in await cat.list_products(db, T)]
    assert S["pole"]["id"] in [p["id"] for p in await cat.list_products(db, T, active=None)]
    tpl = await cat.get_template(db, T, S["tpl"]["id"])
    assert tpl["items"][0]["product_active"] is False                                     # visible in the folder
    await cat.update_product(db, T, fx.people["admin"], S["pole"]["id"], {"is_active": True})


# ── Mappings and length classes ──────────────────────────────

async def test_mappings_are_validated_unique_and_resolve(db, fx):
    admin = fx.people["admin"]
    m1 = await cat.create_mapping(db, T, admin, {"feature_kind": "asset", "feature_type": "FAT",
                                                 "attribute_match": {"splitter_ratio": "1:8"}, "product_id": S["CAT-FAT-8"]["id"]})
    await cat.create_mapping(db, T, admin, {"feature_kind": "cable", "feature_type": "BOX_TO_BOX", "fiber_count": 12,
                                            "product_id": S["CAT-B2B-12"]["id"]})
    await refused(cat.create_mapping(db, T, admin, {"feature_kind": "asset", "feature_type": "FAT",
                                                    "attribute_match": {"splitter_ratio": "1:8"},
                                                    "product_id": S["CAT-B2B-12"]["id"]}), 409, "already exists")
    await refused(cat.create_mapping(db, T, admin, {"feature_kind": "asset", "feature_type": "BOX_TO_BOX",
                                                    "product_id": S["CAT-B2B-12"]["id"]}), 422, "Unknown asset type")
    rows = await cat.list_mappings(db, T)
    rules = [Mapping(r["id"], r["feature_kind"], r["feature_type"], r["product_id"], r["fiber_count"], r["attribute_match"],
                     r["priority"], n) for n, r in enumerate(rows)]
    assert resolve_mapping("asset", "FAT", None, {"splitter_ratio": "1:8"}, rules).product_id == S["CAT-FAT-8"]["id"]
    assert resolve_mapping("cable", "BOX_TO_BOX", 12, {}, rules).product_id == S["CAT-B2B-12"]["id"]
    assert resolve_mapping("asset", "FAT", None, {"splitter_ratio": "1:16"}, rules) is None
    await cat.delete_mapping(db, T, admin, m1["id"])
    assert m1["id"] not in [r["id"] for r in await cat.list_mappings(db, T)]


async def test_length_classes_are_empty_until_configured_then_classify(db, fx):
    admin = fx.people["admin"]
    assert await cat.list_length_classes(db, T) == []                                    # DC-23: nothing by default
    for m, code in ((50, "CAT-DROP-50"), (100, "CAT-DROP-100")):
        await cat.create_length_class(db, T, admin, {"cable_category": "DROP", "max_length_m": m, "product_id": S[code]["id"]})
    await cat.create_length_class(db, T, admin, {"cable_category": "BOX_TO_BOX", "max_length_m": None, "fiber_count": 12,
                                                 "product_id": S["CAT-B2B-BULK"]["id"]})
    await refused(cat.create_length_class(db, T, admin, {"cable_category": "DROP", "max_length_m": 50,
                                                         "product_id": S["CAT-DROP-50"]["id"]}), 409, "already exists")
    await refused(cat.create_length_class(db, T, admin, {"cable_category": "DROP", "max_length_m": 0,
                                                         "product_id": S["CAT-DROP-50"]["id"]}), 422, "more than 0")
    rows = await cat.list_length_classes(db, T)
    classes = [LengthClass(r["id"], r["cable_category"], r["product_id"],
                           Decimal(r["max_length_m"]) if r["max_length_m"] else None, r["fiber_count"],
                           Decimal(r["min_spare_m"])) for r in rows]
    assert classify_length("DROP", None, Decimal(40), classes).length_class.product_id == S["CAT-DROP-50"]["id"]
    assert classify_length("BOX_TO_BOX", 12, Decimal(400), classes).bulk


# ── Permission and tenancy ───────────────────────────────────

async def test_catalogue_manage_is_held_only_where_the_admin_grants_it(db, fx):
    """check_permission reads the request's tenant context: set it, so a denial is the real 403 and not the 400
    "no tenant context" (which would make the negative check pass for the wrong reason)."""
    from app.core.context import tenant_id_ctx
    from app.dependencies.permissions import check_permission
    eng = fx.people["engineer"]
    assert (await db.execute(text("SELECT 1 FROM feature_permissions WHERE feature_key = 'catalogue.manage'"))).first()
    token = tenant_id_ctx.set(str(T))
    sp = await db.begin_nested()
    try:
        assert await approval.can(db, fx.people["admin"], "catalogue.manage")          # admins pass every check
        with pytest.raises(HTTPException) as exc:
            await check_permission("catalogue.manage")(db=db, caller=eng)
        assert exc.value.status_code == 403                                             # denied, not "no tenant context"
        await db.execute(text("""
            INSERT INTO role_feature_overrides (tenant_id, role_id, feature_key, is_granted)
            VALUES (:t, :r, 'catalogue.manage', true)
        """), {"t": T, "r": eng.role_id})
        assert await approval.can(db, eng, "catalogue.manage")
    finally:
        await sp.rollback()
        tenant_id_ctx.reset(token)


async def test_catalogue_rows_stay_in_tenant(db, fx):
    if not (await db.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'opsyn_app'"))).first():
        pytest.skip("opsyn_app role not present")
    sp = await db.begin_nested()
    try:
        await db.execute(text("SET LOCAL ROLE opsyn_app"))
        for tenant, visible in ((ref.TENANT_B, False), (T, True)):
            await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
            for table in ("product_templates", "product_template_items", "product_mappings", "cable_length_classes"):
                n = (await db.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()
                assert (n > 0) == visible, (tenant, table, n)
    finally:
        await sp.rollback()
        await db.execute(text("RESET ROLE"))
