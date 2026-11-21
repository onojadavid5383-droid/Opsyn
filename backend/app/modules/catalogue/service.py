# ============================================================
# OPSYN CATALOGUE SERVICE — app/modules/catalogue/service.py
#
# Products, templates, design-to-product mappings and cable length classes
# (chunk 2.3, migration 0117; DC-20, DC-21, DC-23). Reads need network.view,
# writes catalogue.manage (router). Rates are Decimal; a product in use is
# retired; admins may delete unused products (RESTRICT FKs). Every write is audited in
# infrastructure_audit_log (asset types product / product_template /
# product_mapping / length_class), so rate changes have a history.
# ============================================================

from __future__ import annotations

import json
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.network.asset_types import ASSET_TYPES, CABLE_CATEGORIES

CATEGORIES = ("material", "labor", "consumable", "equipment_rental", "permit", "service")
PRODUCT_CLASSES = {"splitters": "SPL", "cables": "CAB", "core": "CORE", "distribution": "DIST", "civil": "CIV"}
FEATURE_KINDS = {"asset": ASSET_TYPES, "cable": CABLE_CATEGORIES}
MAX_RATE = Decimal("9999999999999.99")
MAX_QTY = Decimal("999999999999.999")


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


def _id(v: Any, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except (TypeError, ValueError):
        raise _bad(f"{what} is not a valid id") from None


def _text(v: Any, what: str, max_len: int, required: bool = True) -> str | None:
    if v is not None and not isinstance(v, str):
        raise _bad(f"{what} must be text")
    v = (v or "").strip() or None
    if required and v is None:
        raise _bad(f"{what} is required")
    if v and len(v) > max_len:
        raise _bad(f"{what} is longer than {max_len} characters")
    return v


def _decimal(v: Any, what: str, *, minimum: Decimal, maximum: Decimal, places: int, allow_none: bool = False,
             exclusive_min: bool = False) -> Decimal | None:
    if v is None or v == "":
        if allow_none:
            return None
        raise _bad(f"{what} is required")
    if isinstance(v, bool):
        raise _bad(f"{what} must be a number")
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        raise _bad(f"{what} must be a number") from None
    if not d.is_finite() or d < minimum or (exclusive_min and d == minimum) or d > maximum:
        raise _bad(f"{what} must be {'more than' if exclusive_min else 'at least'} {minimum}")
    if d != d.quantize(Decimal(1).scaleb(-places)):
        raise _bad(f"{what} has more than {places} decimal places")
    return d


def _feature(kind: Any, ftype: Any, required: bool) -> tuple[str | None, str | None]:
    if not kind and not ftype and not required:
        return None, None
    if kind not in FEATURE_KINDS:
        raise _bad("The feature kind must be asset or cable")
    if ftype not in FEATURE_KINDS[kind]:
        raise _bad(f"Unknown {kind} type '{ftype}'")
    return kind, ftype


async def _audit(db: AsyncSession, tid: uuid.UUID, caller: Any, asset_type: str, asset_id: Any, key: str | None,
                 action: str, old: dict | None, new: dict | None) -> None:
    from app.modules.design.audit import actor_label
    await db.execute(text("""
        INSERT INTO infrastructure_audit_log (tenant_id, asset_type, asset_id, asset_key, action, actor_id, actor_label,
                                              timestamp, old_data, new_data)
        VALUES (:t, :ty, :id, :k, :a, :by, :label, clock_timestamp(), CAST(:o AS jsonb), CAST(:n AS jsonb))
    """), {"t": tid, "ty": asset_type, "id": asset_id, "k": key, "a": action, "by": getattr(caller, "id", None),
           "label": actor_label(caller) if caller else "System",
           "o": json.dumps(old, default=str) if old is not None else None,
           "n": json.dumps(new, default=str) if new is not None else None})


def _row(r: Any) -> dict[str, Any]:
    out = {}
    for k, v in r._mapping.items():
        out[k] = str(v) if isinstance(v, (uuid.UUID, Decimal)) else (v.isoformat() if hasattr(v, "isoformat") else v)
    return out


# ── Products ─────────────────────────────────────────────────

PRODUCT_COLS = """id, product_class, product_code, product_name, category, description, unit, standard_cost, rate_updated_at, supplier,
                  lead_time_days, is_active, updated_at"""


async def list_products(db: AsyncSession, tid: uuid.UUID, q: str | None = None, active: bool | None = True,
                        category: str | None = None) -> list[dict[str, Any]]:
    rows = (await db.execute(text(f"""
        SELECT {PRODUCT_COLS} FROM products
        WHERE tenant_id = :t AND (CAST(:active AS boolean) IS NULL OR is_active = :active)
          AND (CAST(:cat AS varchar) IS NULL OR category = CAST(:cat AS varchar))
          AND (CAST(:q AS text) IS NULL OR product_code ILIKE '%' || :q || '%' OR product_name ILIKE '%' || :q || '%')
        ORDER BY product_name, product_code
    """), {"t": tid, "active": active, "cat": category, "q": (q or "").strip() or None})).all()
    return [_row(r) for r in rows]


def _product_fields(body: dict[str, Any], partial: bool) -> dict[str, Any]:
    f: dict[str, Any] = {}
    if "product_class" in body:
        product_class = body["product_class"]
        if product_class is not None and (not isinstance(product_class, str) or product_class not in PRODUCT_CLASSES):
            raise _bad("Unknown product class")
        f["product_class"] = product_class
    if not partial or "product_code" in body:
        code = body.get("product_code")
        if not partial and not code and f.get("product_class"):
            code = f"{PRODUCT_CLASSES[f['product_class']]}-{uuid.uuid4().hex[:8].upper()}"
        f["product_code"] = _text(code, "The code", 100)
    if not partial or "product_name" in body:
        f["product_name"] = _text(body.get("product_name"), "The name", 200)
    if not partial or "unit" in body:
        f["unit"] = _text(body.get("unit"), "The unit", 50)
    if not partial or "category" in body:
        cat = body.get("category") or "material"
        if cat not in CATEGORIES:
            raise _bad(f"The category must be one of: {', '.join(CATEGORIES)}")
        f["category"] = cat
    if not partial or "standard_cost" in body:
        f["standard_cost"] = _decimal(body.get("standard_cost"), "The rate", minimum=Decimal(0), maximum=MAX_RATE,
                                      places=2, allow_none=True)
    for k, n in (("description", 2000), ("supplier", 200)):
        if k in body:
            f[k] = _text(body.get(k), k.capitalize(), n, required=False)
    if "lead_time_days" in body:
        v = body.get("lead_time_days")
        if v is not None and (isinstance(v, bool) or not isinstance(v, int) or v < 0):
            raise _bad("The lead time must be a whole number of days, 0 or more")
        f["lead_time_days"] = v
    if "is_active" in body:
        if not isinstance(body["is_active"], bool):
            raise _bad("is_active must be true or false")
        f["is_active"] = body["is_active"]
    unknown = set(body) - {"product_class", "product_code", "product_name", "unit", "category", "standard_cost", "description",
                           "supplier", "lead_time_days", "is_active"}
    if unknown:
        raise _bad(f"Unknown fields: {', '.join(sorted(unknown))}")
    return f


async def _product(db: AsyncSession, tid: uuid.UUID, pid: Any) -> Any:
    r = (await db.execute(text(f"SELECT {PRODUCT_COLS} FROM products WHERE id = :id AND tenant_id = :t"),
                          {"id": _id(pid, "The product"), "t": tid})).first()
    if r is None:
        raise _bad("No such product", status.HTTP_404_NOT_FOUND)
    return r


async def delete_product(db: AsyncSession, tid: uuid.UUID, caller: Any, pid: str) -> None:
    old = await _product(db, tid, pid)
    # Keep historical BOQ links, including the legacy ON DELETE SET NULL relation.
    linked = (await db.execute(text("SELECT 1 FROM boq_items WHERE tenant_id = :t AND product_id = :id LIMIT 1"),
                               {"t": tid, "id": old.id})).first()
    message = "This product is in use by a BOQ or catalogue rule. Remove catalogue links or retire the product instead."
    if linked:
        raise _bad(message, status.HTTP_409_CONFLICT)
    sp = await db.begin_nested()
    try:
        await db.execute(text("DELETE FROM products WHERE tenant_id = :t AND id = :id"), {"t": tid, "id": old.id})
        await sp.commit()
    except IntegrityError:
        await sp.rollback()
        raise _bad(message, status.HTTP_409_CONFLICT) from None
    await _audit(db, tid, caller, "product", old.id, old.product_code, "delete", _row(old), None)


async def create_product(db: AsyncSession, tid: uuid.UUID, caller: Any, body: dict[str, Any]) -> dict[str, Any]:
    f = _product_fields(body, partial=False)
    sp = await db.begin_nested()
    try:
        r = (await db.execute(text(f"""
            INSERT INTO products (tenant_id, product_class, product_code, product_name, category, description, unit, standard_cost,
                                  rate_updated_at, supplier, lead_time_days, is_active, created_by)
            VALUES (:t, :product_class, :product_code, :product_name, :category, :description, :unit, :standard_cost,
                    CASE WHEN CAST(:standard_cost AS numeric) IS NULL THEN NULL ELSE now() END, :supplier,
                    :lead_time_days, coalesce(CAST(:is_active AS boolean), true), :by)
            RETURNING {PRODUCT_COLS}
        """), {"t": tid, "by": getattr(caller, "id", None), "description": None, "supplier": None,
               "lead_time_days": None, "is_active": None, "product_class": None, **f})).one()
        await sp.commit()
    except IntegrityError:
        await sp.rollback()
        raise _bad(f"A product with code {f['product_code']} already exists", status.HTTP_409_CONFLICT) from None
    out = _row(r)
    await _audit(db, tid, caller, "product", r.id, r.product_code, "create", None, out)
    return out


async def update_product(db: AsyncSession, tid: uuid.UUID, caller: Any, pid: str, body: dict[str, Any]) -> dict[str, Any]:
    old = await _product(db, tid, pid)
    f = _product_fields(body, partial=True)
    if not f:
        raise _bad("Nothing to change")
    if "unit" in f:
        linked = (await db.execute(text("""
            SELECT max_length_m FROM cable_length_classes WHERE tenant_id = :t AND product_id = :id
        """), {"t": tid, "id": old.id})).all()
        for rule in linked:
            expected = "m" if rule.max_length_m is None else "each"
            if f["unit"] != expected:
                raise _bad("This product's unit is required by a cable length class: " + expected)
    sets = ", ".join(f"{k} = :{k}" for k in f)
    rate_changed = "standard_cost" in f and f["standard_cost"] != old.standard_cost
    sp = await db.begin_nested()
    try:
        r = (await db.execute(text(f"""
            UPDATE products SET {sets}, updated_at = now()
                {", rate_updated_at = now()" if rate_changed else ""}
            WHERE id = :id RETURNING {PRODUCT_COLS}
        """), {"id": old.id, **f})).one()
        await sp.commit()
    except IntegrityError:
        await sp.rollback()
        raise _bad(f"A product with code {f.get('product_code')} already exists", status.HTTP_409_CONFLICT) from None
    before, after = _row(old), _row(r)
    await _audit(db, tid, caller, "product", r.id, r.product_code, "update",
                 {k: before.get(k) for k in f}, {k: after.get(k) for k in f})
    return after


# ── Templates ────────────────────────────────────────────────

async def list_templates(db: AsyncSession, tid: uuid.UUID, active: bool | None = True) -> list[dict[str, Any]]:
    rows = (await db.execute(text("""
        SELECT t.id, t.name, t.description, t.feature_kind, t.feature_type, t.is_active, t.updated_at,
               (SELECT count(*) FROM product_template_items i WHERE i.template_id = t.id) AS items
        FROM product_templates t
        WHERE t.tenant_id = :t AND (CAST(:active AS boolean) IS NULL OR t.is_active = :active)
        ORDER BY lower(t.name)
    """), {"t": tid, "active": active})).all()
    return [_row(r) for r in rows]


async def get_template(db: AsyncSession, tid: uuid.UUID, template_id: str) -> dict[str, Any]:
    t = (await db.execute(text("""
        SELECT id, name, description, feature_kind, feature_type, is_active, updated_at FROM product_templates
        WHERE id = :id AND tenant_id = :t
    """), {"id": _id(template_id, "The template"), "t": tid})).first()
    if t is None:
        raise _bad("No such template", status.HTTP_404_NOT_FOUND)
    items = (await db.execute(text("""
        SELECT i.id, i.product_id, p.product_code, p.product_name, p.unit, p.standard_cost, p.is_active AS product_active,
               i.quantity, i.sort_order, i.note
        FROM product_template_items i JOIN products p ON p.id = i.product_id
        WHERE i.template_id = :id ORDER BY i.sort_order, p.product_name
    """), {"id": t.id})).all()
    return {**_row(t), "items": [_row(i) for i in items]}


def _template_fields(body: dict[str, Any], partial: bool) -> dict[str, Any]:
    f: dict[str, Any] = {}
    if not partial or "name" in body:
        f["name"] = _text(body.get("name"), "The name", 120)
    if "description" in body:
        f["description"] = _text(body.get("description"), "The description", 2000, required=False)
    if not partial or "feature_kind" in body or "feature_type" in body:
        f["feature_kind"], f["feature_type"] = _feature(body.get("feature_kind"), body.get("feature_type"), required=False)
    if "is_active" in body:
        if not isinstance(body["is_active"], bool):
            raise _bad("is_active must be true or false")
        f["is_active"] = body["is_active"]
    unknown = set(body) - {"name", "description", "feature_kind", "feature_type", "is_active", "items"}
    if unknown:
        raise _bad(f"Unknown fields: {', '.join(sorted(unknown))}")
    return f


async def _write_items(db: AsyncSession, tid: uuid.UUID, template_id: Any, items: Any) -> None:
    if not isinstance(items, list):
        raise _bad("items must be a list")
    seen: set[uuid.UUID] = set()
    clean = []
    for n, it in enumerate(items):
        if not isinstance(it, dict):
            raise _bad("Each item needs a product_id and a quantity")
        pid = _id(it.get("product_id"), "The product")
        if pid in seen:
            raise _bad("A product appears twice in the template")
        seen.add(pid)
        q = _decimal(it.get("quantity", 1), "The quantity", minimum=Decimal(0), maximum=MAX_QTY, places=3,
                     exclusive_min=True)
        clean.append((pid, q, n, _text(it.get("note"), "The note", 500, required=False)))
    if clean:
        active = set((await db.execute(text(
            "SELECT id FROM products WHERE tenant_id = :t AND is_active AND id = ANY(:ids)"),
            {"t": tid, "ids": [c[0] for c in clean]})).scalars())
        missing = [str(c[0]) for c in clean if c[0] not in active]
        if missing:
            raise _bad("These products don't exist or are inactive: " + ", ".join(missing))
    await db.execute(text("DELETE FROM product_template_items WHERE template_id = :id"), {"id": template_id})
    for pid, q, n, note in clean:
        await db.execute(text("""
            INSERT INTO product_template_items (tenant_id, template_id, product_id, quantity, sort_order, note)
            VALUES (:t, :tpl, :p, :q, :n, :note)
        """), {"t": tid, "tpl": template_id, "p": pid, "q": q, "n": n, "note": note})


async def create_template(db: AsyncSession, tid: uuid.UUID, caller: Any, body: dict[str, Any]) -> dict[str, Any]:
    f = _template_fields(body, partial=False)
    sp = await db.begin_nested()
    try:
        tpl = (await db.execute(text("""
            INSERT INTO product_templates (tenant_id, name, description, feature_kind, feature_type, created_by)
            VALUES (:t, :name, :description, :feature_kind, :feature_type, :by) RETURNING id
        """), {"t": tid, "by": getattr(caller, "id", None), "description": None, **f})).scalar_one()
        await sp.commit()
    except IntegrityError:
        await sp.rollback()
        raise _bad(f"A template named {f['name']} already exists", status.HTTP_409_CONFLICT) from None
    await _write_items(db, tid, tpl, body.get("items") or [])
    out = await get_template(db, tid, str(tpl))
    await _audit(db, tid, caller, "product_template", tpl, out["name"], "create", None, out)
    return out


async def update_template(db: AsyncSession, tid: uuid.UUID, caller: Any, template_id: str,
                          body: dict[str, Any]) -> dict[str, Any]:
    before = await get_template(db, tid, template_id)
    f = _template_fields(body, partial=True)
    if not f and "items" not in body:
        raise _bad("Nothing to change")
    if f:
        sets = ", ".join(f"{k} = :{k}" for k in f)
        sp = await db.begin_nested()
        try:
            await db.execute(text(f"UPDATE product_templates SET {sets}, updated_at = now() WHERE id = :id"),
                             {"id": uuid.UUID(before["id"]), **f})
            await sp.commit()
        except IntegrityError:
            await sp.rollback()
            raise _bad(f"A template named {f.get('name')} already exists", status.HTTP_409_CONFLICT) from None
    if "items" in body:
        await _write_items(db, tid, uuid.UUID(before["id"]), body["items"])
        await db.execute(text("UPDATE product_templates SET updated_at = now() WHERE id = :id"),
                         {"id": uuid.UUID(before["id"])})
    after = await get_template(db, tid, template_id)
    await _audit(db, tid, caller, "product_template", after["id"], after["name"], "update", before, after)
    return after


# ── Mappings ─────────────────────────────────────────────────

async def list_mappings(db: AsyncSession, tid: uuid.UUID) -> list[dict[str, Any]]:
    rows = (await db.execute(text("""
        SELECT m.id, m.feature_kind, m.feature_type, m.fiber_count, m.attribute_match, m.priority, m.note,
               m.product_id, p.product_code, p.product_name, p.is_active AS product_active, m.created_at
        FROM product_mappings m JOIN products p ON p.id = m.product_id
        WHERE m.tenant_id = :t ORDER BY m.feature_kind, m.feature_type, m.fiber_count NULLS FIRST, m.created_at
    """), {"t": tid})).all()
    return [_row(r) for r in rows]


async def create_mapping(db: AsyncSession, tid: uuid.UUID, caller: Any, body: dict[str, Any]) -> dict[str, Any]:
    kind, ftype = _feature(body.get("feature_kind"), body.get("feature_type"), required=True)
    fibres = body.get("fiber_count")
    if fibres is not None and (isinstance(fibres, bool) or not isinstance(fibres, int) or fibres < 1):
        raise _bad("The fibre count must be a whole number, 1 or more")
    attrs = body.get("attribute_match") or {}
    if not isinstance(attrs, dict) or not all(isinstance(k, str) and isinstance(v, (str, int, float, bool))
                                              for k, v in attrs.items()):
        raise _bad("attribute_match maps attribute names to plain values")
    prio = body.get("priority", 0)
    if isinstance(prio, bool) or not isinstance(prio, int):
        raise _bad("The priority must be a whole number")
    p = await _product(db, tid, body.get("product_id"))
    if not p.is_active:
        raise _bad(f"{p.product_code} is inactive", status.HTTP_409_CONFLICT)
    sp = await db.begin_nested()
    try:
        mid = (await db.execute(text("""
            INSERT INTO product_mappings (tenant_id, feature_kind, feature_type, fiber_count, attribute_match, product_id,
                                          priority, note, created_by)
            VALUES (:t, :k, :ft, :fc, CAST(:am AS jsonb), :p, :prio, :note, :by) RETURNING id
        """), {"t": tid, "k": kind, "ft": ftype, "fc": fibres, "am": json.dumps(attrs, sort_keys=True), "p": p.id,
               "prio": prio, "note": _text(body.get("note"), "The note", 500, required=False),
               "by": getattr(caller, "id", None)})).scalar_one()
        await sp.commit()
    except IntegrityError:
        await sp.rollback()
        raise _bad("The same rule already exists", status.HTTP_409_CONFLICT) from None
    out = next(m for m in await list_mappings(db, tid) if m["id"] == str(mid))
    await _audit(db, tid, caller, "product_mapping", mid, f"{kind}:{ftype}", "create", None, out)
    return out


async def delete_mapping(db: AsyncSession, tid: uuid.UUID, caller: Any, mapping_id: str) -> None:
    mid = _id(mapping_id, "The mapping")
    old = next((m for m in await list_mappings(db, tid) if m["id"] == str(mid)), None)
    if old is None:
        raise _bad("No such mapping", status.HTTP_404_NOT_FOUND)
    await db.execute(text("DELETE FROM product_mappings WHERE id = :id"), {"id": mid})
    await _audit(db, tid, caller, "product_mapping", mid, f"{old['feature_kind']}:{old['feature_type']}", "delete", old, None)


# ── Length classes (DC-23 hook; empty until configured) ──────

async def list_length_classes(db: AsyncSession, tid: uuid.UUID) -> list[dict[str, Any]]:
    rows = (await db.execute(text("""
        SELECT c.id, c.cable_category, c.fiber_count, c.max_length_m, c.min_spare_m, c.product_id, p.product_code,
               p.product_name, p.unit
        FROM cable_length_classes c JOIN products p ON p.id = c.product_id
        WHERE c.tenant_id = :t ORDER BY c.cable_category, c.fiber_count NULLS FIRST, c.max_length_m NULLS LAST
    """), {"t": tid})).all()
    return [_row(r) for r in rows]


async def create_length_class(db: AsyncSession, tid: uuid.UUID, caller: Any, body: dict[str, Any]) -> dict[str, Any]:
    cat = body.get("cable_category")
    if cat not in CABLE_CATEGORIES:
        raise _bad(f"Unknown cable category '{cat}'")
    fibres = body.get("fiber_count")
    if fibres is not None and (isinstance(fibres, bool) or not isinstance(fibres, int) or fibres < 1):
        raise _bad("The fibre count must be a whole number, 1 or more")
    max_m = _decimal(body.get("max_length_m"), "The class length", minimum=Decimal(0), maximum=Decimal(100000),
                     places=2, allow_none=True, exclusive_min=True)
    spare = _decimal(body.get("min_spare_m", 0), "The minimum spare", minimum=Decimal(0), maximum=Decimal(1000), places=2)
    p = await _product(db, tid, body.get("product_id"))
    if not p.is_active:
        raise _bad(f"{p.product_code} is inactive", status.HTTP_409_CONFLICT)
    expected_unit = "m" if max_m is None else "each"
    if p.unit != expected_unit:
        raise _bad("Bulk cable products must use meters (m)" if max_m is None
                   else "Fixed-length cable products must use pieces (each)")
    sp = await db.begin_nested()
    try:
        cid = (await db.execute(text("""
            INSERT INTO cable_length_classes (tenant_id, cable_category, fiber_count, max_length_m, min_spare_m, product_id,
                                              created_by)
            VALUES (:t, :c, :fc, :mx, :sp, :p, :by) RETURNING id
        """), {"t": tid, "c": cat, "fc": fibres, "mx": max_m, "sp": spare, "p": p.id,
               "by": getattr(caller, "id", None)})).scalar_one()
        await sp.commit()
    except IntegrityError:
        await sp.rollback()
        raise _bad("That length class already exists", status.HTTP_409_CONFLICT) from None
    out = next(c for c in await list_length_classes(db, tid) if c["id"] == str(cid))
    await _audit(db, tid, caller, "length_class", cid, cat, "create", None, out)
    return out


async def delete_length_class(db: AsyncSession, tid: uuid.UUID, caller: Any, class_id: str) -> None:
    cid = _id(class_id, "The length class")
    old = next((c for c in await list_length_classes(db, tid) if c["id"] == str(cid)), None)
    if old is None:
        raise _bad("No such length class", status.HTTP_404_NOT_FOUND)
    await db.execute(text("DELETE FROM cable_length_classes WHERE id = :id"), {"id": cid})
    await _audit(db, tid, caller, "length_class", cid, old["cable_category"], "delete", old, None)


def feature_types() -> dict[str, Any]:
    """What a template or mapping can be linked to, with display labels."""
    return {"asset": [{"value": k, "label": v.label} for k, v in ASSET_TYPES.items()],
            "cable": [{"value": k, "label": v.label} for k, v in CABLE_CATEGORIES.items()],
            "categories": list(CATEGORIES)}
