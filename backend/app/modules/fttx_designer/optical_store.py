# ============================================================
# OPSYN — app/modules/fttx_designer/optical_store.py
# Underground plan Phase 7: the tenant's confirmed optical equipment specs
# (table fttx_optical_specs, migration 0147).
#
#   read    fttx_designer.view      write   catalogue.manage
#   one active spec per tenant: saving a new one retires the previous (kept, audited)
#   bodies refuse unknown fields; limits match the CHECKs
#   load_optical_specs(db, tenant) -> engine OpticalSpecs, or None (results are then preliminary)
# ============================================================
from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

COLS = ("code", "name", "olt_launch_power_dbm", "optical_budget_class", "atten_1310_db_per_km", "atten_1490_db_per_km",
        "splice_loss_db", "connector_loss_db", "engineering_margin_db", "splitter_1x2_db", "splitter_1x8_db",
        "splitter_1x9_cascade_db", "splitter_1x9_local_db", "is_active")


class OpticalSpecIn(BaseModel):
    """The figures from the equipment datasheets. Saving makes this the tenant's active spec."""
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")
    name: str = Field(min_length=1, max_length=200)
    olt_launch_power_dbm: float = Field(ge=-10, le=15, allow_inf_nan=False)
    optical_budget_class: Literal["B+", "C+", "D"]
    atten_1310_db_per_km: float = Field(ge=0.1, le=1.5, allow_inf_nan=False)
    atten_1490_db_per_km: float = Field(ge=0.1, le=1.5, allow_inf_nan=False)
    splice_loss_db: float = Field(ge=0, le=1, allow_inf_nan=False)
    connector_loss_db: float = Field(ge=0, le=2, allow_inf_nan=False)
    engineering_margin_db: float = Field(ge=0, le=10, allow_inf_nan=False)
    splitter_1x2_db: float = Field(ge=0, le=10, allow_inf_nan=False)
    splitter_1x8_db: float = Field(ge=0, le=25, allow_inf_nan=False)
    splitter_1x9_cascade_db: float = Field(ge=0, le=10, allow_inf_nan=False)
    splitter_1x9_local_db: float = Field(ge=0, le=25, allow_inf_nan=False)


def _out(row) -> dict[str, Any]:
    return {k: (str(v) if isinstance(v, uuid.UUID) else (float(v) if hasattr(v, "as_tuple") else v))
            for k, v in dict(row).items()}


async def list_specs(db: AsyncSession, tid: uuid.UUID) -> dict[str, Any]:
    rows = (await db.execute(text(f"SELECT id, {', '.join(COLS)} FROM fttx_optical_specs WHERE tenant_id = :t "
                                  f"ORDER BY is_active DESC, code"), {"t": tid})).mappings().all()
    specs = [_out(r) for r in rows]
    active = next((s for s in specs if s["is_active"]), None)
    return {"specs": specs, "active": active, "mode": "final" if active else "preliminary"}


async def save_spec(db: AsyncSession, tid: uuid.UUID, caller: Any, body: OpticalSpecIn) -> dict[str, Any]:
    """Make this the tenant's active spec. The previous active one is retired (kept for the runs it traced)."""
    from app.modules.catalogue.service import _audit
    data = body.model_dump()
    fields = [c for c in COLS if c in data]
    previous = (await db.execute(text(f"SELECT id, {', '.join(COLS)} FROM fttx_optical_specs "
                                      "WHERE tenant_id = :t AND is_active FOR UPDATE"), {"t": tid})).mappings().first()
    try:
        async with db.begin_nested():
            if previous is not None:
                await db.execute(text("UPDATE fttx_optical_specs SET is_active = false, updated_at = now() "
                                      "WHERE id = :i AND tenant_id = :t"), {"i": previous["id"], "t": tid})
            row = (await db.execute(text(
                f"INSERT INTO fttx_optical_specs (tenant_id, created_by, {', '.join(fields)}) "
                f"VALUES (:tenant_id, :created_by, {', '.join(':' + f for f in fields)}) "
                f"RETURNING id, {', '.join(COLS)}"),
                {"tenant_id": tid, "created_by": getattr(caller, "id", None), **data})).mappings().one()
    except IntegrityError as exc:
        if "uq_fttx_optical_specs_code" in str(exc.orig):
            raise HTTPException(status.HTTP_409_CONFLICT, f"An optical spec with code {data['code']!r} already exists") from exc
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The optical spec breaks a limit") from exc
    out = _out(row)
    await _audit(db, tid, caller, "fttx_optical_spec", row["id"], row["code"], "create",
                 _out(previous) if previous is not None else None, out)
    await db.commit()
    return out


async def retire_active(db: AsyncSession, tid: uuid.UUID, caller: Any) -> dict[str, Any]:
    """No active spec: runs go back to preliminary optical results."""
    from app.modules.catalogue.service import _audit
    row = (await db.execute(text(f"UPDATE fttx_optical_specs SET is_active = false, updated_at = now() "
                                 f"WHERE tenant_id = :t AND is_active RETURNING id, {', '.join(COLS)}"),
                            {"t": tid})).mappings().first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No active optical spec")
    await _audit(db, tid, caller, "fttx_optical_spec", row["id"], row["code"], "update", None, _out(row))
    await db.commit()
    return _out(row)


async def load_optical_specs(db: AsyncSession, tenant_id: uuid.UUID):
    """The tenant's active spec as engine OpticalSpecs, or None. The worker bypasses RLS, so the tenant filter is
    the isolation (SEC-TENANT-02)."""
    from app.modules.fttx_designer.engine.optical_specs import OpticalSpecs
    r = (await db.execute(text(f"SELECT {', '.join(COLS)} FROM fttx_optical_specs WHERE tenant_id = :t AND is_active"),
                          {"t": tenant_id})).mappings().first()
    if r is None:
        return None
    f = {k: float(r[k]) for k in COLS if k not in ("code", "name", "optical_budget_class", "is_active")}
    library = {
        "1x2": {"outputs": 2, "roles": {"cascade": f["splitter_1x2_db"]}},
        "1x9": {"outputs": 9, "local_ports": 8,
                "roles": {"cascade": f["splitter_1x9_cascade_db"], "local": f["splitter_1x9_local_db"]}},
        "1x8": {"outputs": 8, "local_ports": 8, "roles": {"local": f["splitter_1x8_db"]}},
    }
    return OpticalSpecs({
        "olt_launch_power_dbm": f["olt_launch_power_dbm"], "optical_budget_class": r["optical_budget_class"],
        "optical_splitter_library": library,
        "optical_fiber_atten_db_per_km": {"1310": f["atten_1310_db_per_km"], "1490": f["atten_1490_db_per_km"]},
        "optical_splice_loss_db": f["splice_loss_db"], "optical_connector_loss_db": f["connector_loss_db"],
        "optical_engineering_margin_db": f["engineering_margin_db"],
    }, source=r["code"])
