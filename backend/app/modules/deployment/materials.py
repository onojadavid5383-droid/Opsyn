# ============================================================
# OPSYN — deployment/materials.py
# Chunk 4.2 (DC-36): material issued to a construction package and returned from it, per released BOQ line.
#
#   ISSUE    stores hand material to the crew for a line of the package's released baseline (package in construction)
#   RETURN   unused material comes back (also after acceptance or handover: leftovers come back late)
#
# Movements are records, never edited; a correction is a new movement. A retried submission with the same client
# operation id returns the first record. A return can't exceed what was issued and not yet returned (the line's
# baseline row is locked, so two returns can't both pass the check). Reused live plant is never issued: it is standing.
# The reconciliation per line -- issued − returned − installed -- is in deployment/quantities.py.
# ============================================================

import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design import audit

KINDS = ("ISSUE", "RETURN")


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


def _out(r: Any) -> dict[str, Any]:
    return {"id": str(r.id), "boq_item_id": str(r.boq_item_id), "kind": r.kind, "quantity": str(r.quantity),
            "unit": r.unit, "note": r.note, "client_op_id": r.client_op_id,
            "recorded_by": str(r.recorded_by) if r.recorded_by else None, "recorded_at": r.recorded_at.isoformat()}


def _quantity(raw: Any, unit: str) -> Decimal:
    try:
        q = Decimal(str(raw))
    except (InvalidOperation, ValueError):
        raise _bad("The quantity must be a number")
    if not q.is_finite() or q <= 0:
        raise _bad("The quantity must be more than 0")
    if q != q.quantize(Decimal("0.001")):
        raise _bad("The quantity can have at most 3 decimals")
    if unit == "each" and q != q.to_integral_value():
        raise _bad("Items counted each are issued and returned in whole numbers")
    return q


async def record(db: AsyncSession, tid: Any, caller: Any, design: Any, boq_item_id: str, kind: str, quantity: Any,
                 note: str | None = None, client_op_id: str | None = None, package_id: Any = None) -> dict[str, Any]:
    kind = (kind or "").upper()
    if kind not in KINDS:
        raise _bad("kind must be ISSUE or RETURN")
    op_id = (client_op_id or "").strip() or None
    if op_id is not None:
        prior = (await db.execute(text("""
            SELECT m.*, d.design_id FROM material_movements m JOIN deployments d ON d.id = m.deployment_id
            WHERE m.tenant_id = :t AND m.client_op_id = :op
        """), {"t": tid, "op": op_id})).first()
        if prior is not None:
            if prior.design_id != design.id:
                raise _bad("This operation id was already used for another package", status.HTTP_409_CONFLICT)
            return _out(prior)                                    # a retry: the first record, nothing new
    from app.modules.deployment.service import one_package
    dep = await one_package(db, design, package_id)             # chunk 4.4: the named package, or the only one
    if dep is not None:
        dep = (await db.execute(text("SELECT id, status, boq_id, package_number FROM deployments WHERE id = :p FOR UPDATE"),
                                {"p": dep.id})).first()
    if dep is None or dep.boq_id is None:
        raise _bad("Material is issued to a released construction package; this design has none", status.HTTP_409_CONFLICT)
    if kind == "ISSUE" and dep.status != "IN_PROGRESS":
        raise _bad(f"{dep.package_number} is no longer in construction: material can only be returned now",
                   status.HTTP_409_CONFLICT)
    try:
        item_uuid = uuid.UUID(str(boq_item_id))
    except ValueError:
        raise _bad("Unknown BOQ line", status.HTTP_404_NOT_FOUND)
    line = (await db.execute(text("""
        SELECT id, item_name, unit, rule, purchase FROM boq_items
        WHERE id = :i AND boq_id = :b AND tenant_id = :t FOR UPDATE
    """), {"i": item_uuid, "b": dep.boq_id, "t": tid})).first()
    if line is None:
        raise _bad(f"That line is not in {dep.package_number}'s released BOQ", status.HTTP_404_NOT_FOUND)
    if line.rule == "reference" or not line.purchase:
        raise _bad(f"{line.item_name} is existing plant or not purchased: nothing is issued for it")
    q = _quantity(quantity, line.unit)
    if kind == "RETURN":
        out = (await db.execute(text("""
            SELECT coalesce(sum(CASE kind WHEN 'ISSUE' THEN quantity ELSE -quantity END), 0)
            FROM material_movements WHERE deployment_id = :dep AND boq_item_id = :i
        """), {"dep": dep.id, "i": line.id})).scalar_one()
        if q > Decimal(out):
            raise _bad(f"Only {Decimal(out).normalize():f} {line.unit} of {line.item_name} is issued and not returned",
                       status.HTTP_409_CONFLICT)
    note = (note or "").strip() or None
    row = (await db.execute(text("""
        INSERT INTO material_movements (tenant_id, deployment_id, boq_item_id, kind, quantity, unit, note, client_op_id,
                                        recorded_by)
        VALUES (:t, :dep, :i, :k, :q, :u, :n, :op, :by)
        RETURNING *
    """), {"t": tid, "dep": dep.id, "i": line.id, "k": kind, "q": q, "u": line.unit, "n": note, "op": op_id,
           "by": getattr(caller, "id", None)})).one()
    await audit.summary(db, tid, design.id, "material_" + kind.lower(), caller, None,
                        {"package": dep.package_number, "line": line.item_name, "quantity": f"{q.normalize():f}",
                         "unit": line.unit, "note": note})
    return _out(row)


async def listing(db: AsyncSession, tid: Any, design: Any, package_id: Any = None) -> list[dict[str, Any]]:
    rows = (await db.execute(text("""
        SELECT m.* FROM material_movements m JOIN deployments d ON d.id = m.deployment_id
        WHERE d.design_id = :d AND m.tenant_id = :t AND (CAST(:p AS uuid) IS NULL OR m.deployment_id = :p)
        ORDER BY m.recorded_at, m.id
    """), {"d": design.id, "t": tid, "p": uuid.UUID(str(package_id)) if package_id else None})).all()
    return [_out(r) for r in rows]
