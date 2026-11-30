# ============================================================
# OPSYN — app/modules/fttx_designer/civil_catalogue.py
# Underground plan Phase 3: the tenant's chamber and duct types
# (tables ug_chamber_types / ug_duct_types, migration 0145), and Phase 6: the
# cost items that say which product each civil-works item is bought as
# (ug_cost_items, migration 0146; the rate is the product's standard_cost).
#
#   read    fttx_designer.view      write   catalogue.manage (who already manages the product catalogue)
#   bodies refuse unknown fields (tenant_id, id included: test plan P3-S05); limits match the CHECKs
#   a linked product must be the caller tenant's own (P3-S02)
#   "delete" deactivates: a type a run used never disappears
#   every write is audited in infrastructure_audit_log (asset types ug_chamber_type / ug_duct_type)
# ============================================================
from __future__ import annotations

import uuid
from typing import Any, Literal, Optional

from fastapi import HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

CHAMBER_COLS = ("code", "name", "kind", "size_class", "internal_length_mm", "internal_width_mm", "internal_depth_mm",
                "device_slots", "duct_entries", "reserve_pct", "product_id", "is_active")
DUCT_COLS = ("code", "name", "material", "internal_diameter_mm", "external_diameter_mm", "ways",
             "permissible_fill_pct", "product_id", "is_active")
COST_COLS = ("item_code", "product_id", "is_active")
_CODE = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$"
CostItemCode = Literal["TRENCH_DUCT", "TRENCH_BLOWN", "TRENCH_DIRECT_BURIED", "CROSSING_HDD", "CROSSING_OPEN_CUT",
                       "CHAMBER_INSTALL", "REUSE_CHAMBER", "REUSE_DUCT"]


class ChamberTypeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=_CODE)
    name: str = Field(min_length=1, max_length=200)
    kind: Literal["handhole", "manhole"]
    size_class: Literal["SMALL", "MEDIUM", "LARGE"]
    internal_length_mm: int = Field(ge=200, le=10000)
    internal_width_mm: int = Field(ge=200, le=10000)
    internal_depth_mm: int = Field(ge=200, le=10000)
    device_slots: int = Field(ge=0, le=64)
    duct_entries: int = Field(ge=1, le=64)
    reserve_pct: int = Field(default=25, ge=0, le=90)
    product_id: Optional[uuid.UUID] = None


class ChamberTypePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    internal_length_mm: Optional[int] = Field(default=None, ge=200, le=10000)
    internal_width_mm: Optional[int] = Field(default=None, ge=200, le=10000)
    internal_depth_mm: Optional[int] = Field(default=None, ge=200, le=10000)
    device_slots: Optional[int] = Field(default=None, ge=0, le=64)
    duct_entries: Optional[int] = Field(default=None, ge=1, le=64)
    reserve_pct: Optional[int] = Field(default=None, ge=0, le=90)
    product_id: Optional[uuid.UUID] = None
    is_active: Optional[bool] = None


class DuctTypeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=_CODE)
    name: str = Field(min_length=1, max_length=200)
    material: Literal["HDPE", "uPVC", "GI", "Microduct"]
    internal_diameter_mm: float = Field(gt=0, le=500)
    external_diameter_mm: float = Field(gt=0, le=600)
    ways: int = Field(ge=1, le=48)
    permissible_fill_pct: int = Field(default=40, ge=1, le=100)
    product_id: Optional[uuid.UUID] = None

    @model_validator(mode="after")
    def _diameters(self):
        if self.external_diameter_mm <= self.internal_diameter_mm:
            raise ValueError("external_diameter_mm must be larger than internal_diameter_mm")
        return self


class DuctTypePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    permissible_fill_pct: Optional[int] = Field(default=None, ge=1, le=100)
    product_id: Optional[uuid.UUID] = None
    is_active: Optional[bool] = None


class CostItemIn(BaseModel):
    """Which product a civil-works cost item is bought as (Phase 6). Its rate is that product's standard_cost:
    a rate is never posted here (P6-S03)."""
    model_config = ConfigDict(extra="forbid")
    item_code: CostItemCode
    product_id: uuid.UUID


class CostItemPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: Optional[uuid.UUID] = None
    is_active: Optional[bool] = None


# kind -> (table, columns, audit asset type, the column holding its code)
_TABLES = {"chamber": ("ug_chamber_types", CHAMBER_COLS, "ug_chamber_type", "code"),
           "duct": ("ug_duct_types", DUCT_COLS, "ug_duct_type", "code"),
           "cost": ("ug_cost_items", COST_COLS, "ug_cost_item", "item_code")}


def _out(row) -> dict[str, Any]:
    return {k: (str(v) if isinstance(v, uuid.UUID) else (float(v) if hasattr(v, "as_tuple") else v))
            for k, v in dict(row).items()}


async def list_catalogue(db: AsyncSession, tid: uuid.UUID) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for kind, (table, cols, _a, code_col) in _TABLES.items():
        if kind == "cost":
            continue
        rows = (await db.execute(text(f"SELECT id, {', '.join(cols)} FROM {table} WHERE tenant_id = :t ORDER BY {code_col}"),
                                 {"t": tid})).mappings().all()
        out[f"{kind}s"] = [_out(r) for r in rows]
    out["source"] = "tenant" if (out["chambers"] or out["ducts"]) else "default"
    # Phase 6: each cost item with the product it is bought as, and that product's rate (the tenant's own only)
    rows = (await db.execute(text(
        "SELECT c.id, c.item_code, c.product_id, c.is_active, p.product_code, p.product_name, p.unit, "
        "p.standard_cost FROM ug_cost_items c JOIN products p ON p.id = c.product_id AND p.tenant_id = c.tenant_id "
        "WHERE c.tenant_id = :t ORDER BY c.item_code"), {"t": tid})).mappings().all()
    out["cost_items"] = [{**_out(r), "standard_cost": None if r["standard_cost"] is None else str(r["standard_cost"])}
                         for r in rows]
    from app.modules.design.boq_pricing import currency
    out["currency"] = await currency(db, tid)
    return out


async def _check_product(db: AsyncSession, tid: uuid.UUID, product_id: Optional[uuid.UUID]) -> None:
    if product_id is None:
        return
    found = (await db.execute(text("SELECT 1 FROM products WHERE id = :p AND tenant_id = :t"),
                              {"p": product_id, "t": tid})).first()
    if not found:
        # Another tenant's product reads exactly like a missing one
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "product_id is not a product in your catalogue")


async def create(db: AsyncSession, tid: uuid.UUID, caller: Any, kind: str, body: BaseModel) -> dict[str, Any]:
    from app.modules.catalogue.service import _audit
    table, cols, asset_type, code_col = _TABLES[kind]
    data = body.model_dump()
    await _check_product(db, tid, data.get("product_id"))
    fields = [c for c in cols if c in data]
    try:
        # A savepoint: a duplicate code undoes this insert only, never the caller's transaction
        async with db.begin_nested():
            row = (await db.execute(text(
                f"INSERT INTO {table} (tenant_id, created_by, {', '.join(fields)}) "
                f"VALUES (:tenant_id, :created_by, {', '.join(':' + f for f in fields)}) RETURNING id, {', '.join(cols)}"),
                {"tenant_id": tid, "created_by": getattr(caller, "id", None), **{f: data[f] for f in fields}})
            ).mappings().one()
    except IntegrityError as exc:
        if f"uq_{table}_code" in str(exc.orig):
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"A {kind} {'item' if kind == 'cost' else 'type'} with code {data[code_col]!r} "
                                f"already exists") from exc
        # Any other refusal is a catalogue limit the database enforces (CHECK / foreign key)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"The {kind} type breaks a catalogue limit") from exc
    out = _out(row)
    await _audit(db, tid, caller, asset_type, row["id"], row[code_col], "create", None, out)
    await db.commit()
    return out


async def update(db: AsyncSession, tid: uuid.UUID, caller: Any, kind: str, item_id: uuid.UUID,
                 body: BaseModel) -> dict[str, Any]:
    from app.modules.catalogue.service import _audit
    table, cols, asset_type, code_col = _TABLES[kind]
    old = (await db.execute(text(f"SELECT id, {', '.join(cols)} FROM {table} WHERE id = :i AND tenant_id = :t FOR UPDATE"),
                            {"i": item_id, "t": tid})).mappings().first()
    if old is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{kind.capitalize()} type not found")
    changes = body.model_dump(exclude_unset=True)
    if kind == "cost" and "product_id" in changes and changes["product_id"] is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A cost item needs a product")
    if "product_id" in changes:
        await _check_product(db, tid, changes["product_id"])
    if not changes:
        return _out(old)
    sets = ", ".join(f"{k} = :{k}" for k in changes)
    row = (await db.execute(text(f"UPDATE {table} SET {sets}, updated_at = now() WHERE id = :i AND tenant_id = :t "
                                 f"RETURNING id, {', '.join(cols)}"), {"i": item_id, "t": tid, **changes})).mappings().one()
    out = _out(row)
    await _audit(db, tid, caller, asset_type, row["id"], row[code_col], "update", _out(old), out)
    await db.commit()
    return out


async def deactivate(db: AsyncSession, tid: uuid.UUID, caller: Any, kind: str, item_id: uuid.UUID) -> dict[str, Any]:
    patch = {"chamber": ChamberTypePatch, "duct": DuctTypePatch, "cost": CostItemPatch}[kind](is_active=False)
    return await update(db, tid, caller, kind, item_id, patch)
