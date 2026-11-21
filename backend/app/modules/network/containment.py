# ============================================================
# OPSYN — network/containment.py
# Chunk 5.2 (DC-43): containment and support are explicit records, never inferred from where things are drawn.
#
#   a cable runs through ducts      net_cable_ducts: the duct sections it passes, in order, optionally a sub-duct
#   a box is mounted on a pole      net_supports (MOUNTED_ON): the box's one support
#   equipment is housed somewhere   net_assets.parent_id: an OLT in a room at a site, a splitter in a cabinet
#
# Which types can be what is decided here and checked by every path that records a relation: the design operations
# (design/containment_ops.py) and, for plant already in service, the live record's own endpoints below. Nothing here
# looks at distances: two features drawn at the same spot are not related until someone records that they are.
# ============================================================

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# A duct runs between structures: chambers, cabinets and buildings, or up a pole as a riser
DUCT_ENDS: tuple[str, ...] = ("MANHOLE", "HANDHOLE", "CABINET", "FDT", "SITE", "POP", "ROOM", "POLE")
# What can be mounted, and on what
MOUNT_HOSTS: tuple[str, ...] = ("POLE",)
MOUNTABLE: tuple[str, ...] = ("FAT", "FDT", "CLOSURE", "ENCLOSURE", "CABINET")
# What can house what (parent → children types)
_CORE = ("OLT", "ODF", "ROUTER", "SWITCH", "WDM")
HOUSES: dict[str, tuple[str, ...]] = {
    "SITE": ("ROOM", "RACK", "CABINET", *_CORE),
    "POP": ("ROOM", "RACK", "CABINET", *_CORE),
    "ROOM": ("RACK", "CABINET", *_CORE),
    "RACK": _CORE,
    "CABINET": ("SPLITTER", "ODF", "CLOSURE"),
    "FDT": ("SPLITTER",),
    "FAT": ("SPLITTER",),
    "CLOSURE": ("SPLITTER",),
    "ENCLOSURE": ("SPLITTER",),
    "MANHOLE": ("CLOSURE", "SPLITTER"),
    "HANDHOLE": ("CLOSURE", "SPLITTER"),
}
OWNERSHIP: tuple[str, ...] = ("OWNED", "LEASED", "SHARED")
DUCT_PREFIX = "DCT"


def why_not_duct_end(asset_type: str) -> str | None:
    if asset_type in DUCT_ENDS:
        return None
    return f"A duct runs between chambers, cabinets, buildings or poles, not a {asset_type}"


def why_not_mount(asset_type: str, host_type: str) -> str | None:
    if host_type not in MOUNT_HOSTS:
        return f"Only a pole carries mounted equipment, not a {host_type}"
    if asset_type not in MOUNTABLE:
        return f"A {asset_type} isn't mounted on a pole"
    return None


def why_not_housed(asset_type: str, host_type: str) -> str | None:
    if asset_type in HOUSES.get(host_type, ()):
        return None
    return f"A {host_type} doesn't house a {asset_type}"


def chain_gap(ducts: list[Any]) -> tuple[str, str] | None:
    """The first pair of consecutive ducts that don't meet at a shared end structure, or None.

    `ducts` are rows with asset_code, from_asset_id and to_asset_id, in the cable's order. Ducts meet only where both
    record the same end structure -- not where their lines happen to touch.
    """
    for a, b in zip(ducts, ducts[1:]):
        ends_a = {a.from_asset_id, a.to_asset_id} - {None}
        ends_b = {b.from_asset_id, b.to_asset_id} - {None}
        if not ends_a & ends_b:
            return a.asset_code, b.asset_code
    return None


# ── The live network: read what is recorded, and record it for existing plant ──
# Plant built before 5.2 has no recorded ducts or mountings; an operator records them here, explicitly, on the live
# rows (network.edit; one audit entry on the cable / asset, with before and after). A design records its own through
# design operations, and they go live with it at handover.

def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


def _id(v: Any, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except (TypeError, ValueError):
        raise _bad(f"{what} is not a valid id") from None


LIVE_COLS = {"net_assets": "asset_type AS typ", "net_cables": "cable_category AS typ",
             "net_ducts": "subduct_count, from_asset_id, to_asset_id, 'DUCT' AS typ"}


async def _live(db: AsyncSession, tid: Any, table: str, item_id: Any, what: str, lock: bool = False) -> Any:
    lock_sql = "FOR UPDATE" if lock else ""
    r = (await db.execute(text(f"""
        SELECT id, asset_code, {LIVE_COLS[table]} FROM {table}
        WHERE id = :i AND tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL {lock_sql}
    """), {"i": _id(item_id, what), "t": tid})).first()
    if r is None:
        raise _bad(f"{what} is not in the live network", status.HTTP_404_NOT_FOUND)
    return r


async def cable_ducts(db: AsyncSession, tid: Any, cable_id: Any) -> list[dict[str, Any]]:
    """The ducts a cable runs through, in order."""
    await _live(db, tid, "net_cables", cable_id, "The cable")        # 6.1: another tenant's id is "not found"
    rows = (await db.execute(text("""
        SELECT x.seq, x.subduct, u.id, u.asset_code, u.size_mm, u.subduct_count, u.lifecycle_status, u.design_id
        FROM net_cable_ducts x JOIN net_ducts u ON u.id = x.duct_id
        WHERE x.cable_id = :c AND x.tenant_id = :t ORDER BY x.seq
    """), {"c": _id(cable_id, "The cable"), "t": tid})).all()
    return [{"seq": r.seq, "subduct": r.subduct, "duct_id": str(r.id), "code": r.asset_code, "size_mm": r.size_mm,
             "subduct_count": r.subduct_count, "status": r.lifecycle_status, "live": r.design_id is None} for r in rows]


async def asset_support(db: AsyncSession, tid: Any, asset_id: Any) -> dict[str, Any]:
    """What an asset is mounted on, what is mounted on it (a pole's boxes), and the live ducts that end at it."""
    aid = (await _live(db, tid, "net_assets", asset_id, "The asset")).id   # 6.1: another tenant's id is "not found"
    on = (await db.execute(text("""
        SELECT h.id, h.asset_code, h.asset_type FROM net_supports s JOIN net_assets h ON h.id = s.host_asset_id
        WHERE s.asset_id = :a AND s.tenant_id = :t
    """), {"a": aid, "t": tid})).first()
    carries = (await db.execute(text("""
        SELECT a.id, a.asset_code, a.asset_type, a.design_id FROM net_supports s JOIN net_assets a ON a.id = s.asset_id
        WHERE s.host_asset_id = :a AND s.tenant_id = :t AND a.deleted_at IS NULL ORDER BY a.asset_code
    """), {"a": aid, "t": tid})).all()
    ducts = (await db.execute(text("""
        SELECT id, asset_code, CASE WHEN from_asset_id = :a THEN 'from' ELSE 'to' END AS side FROM net_ducts
        WHERE tenant_id = :t AND deleted_at IS NULL AND design_id IS NULL AND (from_asset_id = :a OR to_asset_id = :a)
        ORDER BY asset_code
    """), {"a": aid, "t": tid})).all()
    return {"mounted_on": {"id": str(on.id), "code": on.asset_code, "type": on.asset_type} if on else None,
            "carries": [{"id": str(c.id), "code": c.asset_code, "type": c.asset_type, "live": c.design_id is None}
                        for c in carries],
            "ducts": [{"id": str(d.id), "code": d.asset_code, "side": d.side} for d in ducts]}


async def search_ducts(db: AsyncSession, tid: Any, q: str, limit: int = 10) -> list[dict[str, Any]]:
    """Live ducts whose code starts with q (case-insensitive), for recording a cable's ducts by code."""
    term = (q or "").strip()
    if len(term) < 2:
        return []
    rows = (await db.execute(text("""
        SELECT id, asset_code, size_mm, subduct_count FROM net_ducts
        WHERE tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL AND starts_with(lower(asset_code), lower(:q))
        ORDER BY asset_code LIMIT :n
    """), {"t": tid, "q": term, "n": limit})).all()
    return [{"id": str(r.id), "code": r.asset_code, "size_mm": r.size_mm, "subduct_count": r.subduct_count} for r in rows]


def _end(i: Any, code: Any, typ: Any) -> dict[str, Any] | None:
    return {"id": str(i), "code": code, "type": typ} if i else None


async def duct(db: AsyncSession, tid: Any, duct_id: Any) -> dict[str, Any]:
    """A live duct: its ends, size and the cables in it (by sub-duct)."""
    r = (await db.execute(text("""
        SELECT u.id, u.asset_code, u.name, u.size_mm, u.subduct_count, u.ownership, u.lifecycle_status,
               u.length_m::float8 AS length_m, u.created_at, u.updated_at,
               f.id AS from_id, f.asset_code AS from_code, f.asset_type AS from_type,
               d.id AS to_id, d.asset_code AS to_code, d.asset_type AS to_type,
               ST_XMin(u.geom) AS x0, ST_YMin(u.geom) AS y0, ST_XMax(u.geom) AS x1, ST_YMax(u.geom) AS y1
        FROM net_ducts u LEFT JOIN net_assets f ON f.id = u.from_asset_id LEFT JOIN net_assets d ON d.id = u.to_asset_id
        WHERE u.id = :i AND u.tenant_id = :t AND u.design_id IS NULL AND u.deleted_at IS NULL
    """), {"i": _id(duct_id, "The duct"), "t": tid})).first()
    if r is None:
        raise _bad("That duct is not in the live network", status.HTTP_404_NOT_FOUND)
    cables = (await db.execute(text("""
        SELECT c.id, c.asset_code, c.cable_category, c.fiber_count, x.subduct, c.design_id
        FROM net_cable_ducts x JOIN net_cables c ON c.id = x.cable_id
        WHERE x.duct_id = :i AND c.deleted_at IS NULL ORDER BY x.subduct NULLS LAST, c.asset_code
    """), {"i": r.id})).all()
    return {"id": str(r.id), "code": r.asset_code, "name": r.name, "size_mm": r.size_mm,
            "subduct_count": r.subduct_count, "ownership": r.ownership, "status": r.lifecycle_status,
            "length_m": r.length_m, "created_at": r.created_at.isoformat(), "updated_at": r.updated_at.isoformat(),
            "bbox": [r.x0, r.y0, r.x1, r.y1],
            "from": _end(r.from_id, r.from_code, r.from_type), "to": _end(r.to_id, r.to_code, r.to_type),
            "cables": [{"id": str(c.id), "code": c.asset_code, "category": c.cable_category, "fibres": c.fiber_count,
                        "subduct": c.subduct, "live": c.design_id is None} for c in cables]}


def _placed(code: str, subduct: Any) -> str:
    """How a placement reads in the audit trail: the duct, and the sub-duct when one is recorded."""
    return f"{code} sub-duct {subduct}" if subduct else code


async def _audit(db: AsyncSession, tid: Any, caller: Any, kind: str, row: Any, field: str, old: Any, new: Any) -> None:
    from app.modules.design.audit import actor_label
    await db.execute(text("""
        INSERT INTO network_audit_log (tenant_id, entity_type, entity_id, entity_code, design_id, action, actor_id,
                                       actor_label, changed_fields, old_data, new_data)
        VALUES (:t, :k, :i, :c, NULL, 'update', :a, :l, ARRAY[CAST(:f AS text)], CAST(:o AS jsonb), CAST(:n AS jsonb))
    """), {"t": tid, "k": kind, "i": row.id, "c": row.asset_code, "a": getattr(caller, "id", None),
           "l": actor_label(caller), "f": field, "o": json.dumps({field: old}), "n": json.dumps({field: new})})


async def set_cable_ducts(db: AsyncSession, tid: Any, caller: Any, cable_id: Any, wanted: Any) -> list[dict[str, Any]]:
    """Record which live ducts a live cable runs through (replacing what was recorded); [] takes it out of ducts."""
    c = await _live(db, tid, "net_cables", cable_id, "The cable", lock=True)     # another tenant's cable: 404 first
    if not isinstance(wanted, list):
        raise _bad("ducts must be a list of {duct_id, subduct} in the order the cable runs")
    rows: list[tuple[Any, Any]] = []
    for w in wanted:
        w = w if isinstance(w, dict) else {"duct_id": w}
        d = await _live(db, tid, "net_ducts", w.get("duct_id"), "A duct")
        sub = w.get("subduct")
        if sub is not None and (not isinstance(sub, int) or not 1 <= sub <= d.subduct_count):
            raise _bad(f"{d.asset_code} has sub-ducts 1 to {d.subduct_count}")
        if any(r[0].id == d.id for r in rows):
            raise _bad(f"The cable passes {d.asset_code} once")
        rows.append((d, sub))
    if gap := chain_gap([r[0] for r in rows]):
        raise _bad(f"{gap[0]} and {gap[1]} don't meet at a recorded chamber or structure: list the ducts in the "
                   "order the cable runs, without gaps")
    before = [_placed(x["code"], x["subduct"]) for x in await cable_ducts(db, tid, c.id)]
    await db.execute(text("DELETE FROM net_cable_ducts WHERE cable_id = :c"), {"c": c.id})
    for seq, (d, sub) in enumerate(rows, start=1):
        await db.execute(text("""
            INSERT INTO net_cable_ducts (tenant_id, cable_id, duct_id, seq, subduct, created_by)
            VALUES (:t, :c, :d, :s, :sub, :by)
        """), {"t": tid, "c": c.id, "d": d.id, "s": seq, "sub": sub, "by": getattr(caller, "id", None)})
    after = [_placed(r[0].asset_code, r[1]) for r in rows]
    if before != after:
        await _audit(db, tid, caller, "cable", c, "ducts", before, after)
    return await cable_ducts(db, tid, c.id)


async def set_mount(db: AsyncSession, tid: Any, caller: Any, asset_id: Any, host_id: Any) -> dict[str, Any]:
    """Record the live pole a live box is mounted on (host_id None: not mounted)."""
    a = await _live(db, tid, "net_assets", asset_id, "The device", lock=True)
    old = (await db.execute(text("""
        SELECT h.asset_code FROM net_supports s JOIN net_assets h ON h.id = s.host_asset_id WHERE s.asset_id = :a
    """), {"a": a.id})).scalar()
    host = None
    if host_id is not None:
        host = await _live(db, tid, "net_assets", host_id, "The pole")
        if host.id == a.id:
            raise _bad("A device isn't mounted on itself")
        if why := why_not_mount(a.typ, host.typ):
            raise _bad(why)
    await db.execute(text("DELETE FROM net_supports WHERE asset_id = :a"), {"a": a.id})
    if host is not None:
        await db.execute(text("""
            INSERT INTO net_supports (tenant_id, asset_id, host_asset_id, kind, created_by)
            VALUES (:t, :a, :h, 'MOUNTED_ON', :by)
        """), {"t": tid, "a": a.id, "h": host.id, "by": getattr(caller, "id", None)})
    new = host.asset_code if host is not None else None
    if old != new:
        await _audit(db, tid, caller, "asset", a, "mounted_on", old, new)
    return await asset_support(db, tid, a.id)
