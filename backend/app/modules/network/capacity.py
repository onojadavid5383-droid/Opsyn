# ============================================================
# OPSYN — network/capacity.py
# Chunk 5.4: capacity measures and reservations on the live network.
#
# Five measures, kept apart, each with where it comes from:
#   design     the planned capacity (net_assets.capacity / a cable's fibre count): from the design that built it, or
#              from the last direct change to the live record (who, when)
#   installed  what is physically there: the ports recorded on the device / the cable's fibres
#   reserved   ports / fibres held for someone, until a date (net_capacity_claims RESERVED, unexpired)
#   allocated  ports / fibres given to someone (net_capacity_claims ALLOCATED)
#   observed   the latest figure measured or reported (field, NMS, import), with when and who recorded it
# Claims: one active claim per port and per fibre (the database refuses a second); a reservation has an owner and an
# expiry (at most a year ahead); expired reservations are released (reason "expired") before anything else reads or
# claims; the owner of a reservation can turn it into an allocation; a faulty port or fibre can't be claimed.
# Every change is audited on the device / cable.
# ============================================================

from __future__ import annotations

import datetime
import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

MAX_RESERVATION = datetime.timedelta(days=366)
SOURCES = ("field", "nms", "import")
SOURCE_WORD = {"field": "Field", "nms": "NMS", "import": "Import"}


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


def _id(v: Any, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except (TypeError, ValueError):
        raise _bad(f"{what} is not a valid id") from None


def _when(v: Any, what: str) -> datetime.datetime:
    try:
        d = v if isinstance(v, datetime.datetime) else datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise _bad(f"{what} is not a date and time") from None
    return d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc)


async def expire(db: AsyncSession, tid: Any) -> int:
    """Release the tenant's reservations whose time is up (reason "expired", at their expiry)."""
    return (await db.execute(text("""
        UPDATE net_capacity_claims SET released_at = expires_at, release_reason = 'expired'
        WHERE tenant_id = :t AND released_at IS NULL AND kind = 'RESERVED' AND expires_at <= clock_timestamp()
    """), {"t": tid})).rowcount


async def _audit(db: AsyncSession, tid: Any, caller: Any, kind: str, row: Any, field: str, old: Any, new: Any) -> None:
    from app.modules.design.audit import actor_label
    await db.execute(text("""
        INSERT INTO network_audit_log (tenant_id, entity_type, entity_id, entity_code, design_id, action, actor_id,
                                       actor_label, changed_fields, old_data, new_data)
        VALUES (:t, :k, :i, :c, NULL, 'update', :a, :l, ARRAY[CAST(:f AS text)], CAST(:o AS jsonb), CAST(:n AS jsonb))
    """), {"t": tid, "k": kind, "i": row.id, "c": row.asset_code, "a": getattr(caller, "id", None), "l": actor_label(caller),
           "f": field, "o": json.dumps({field: old}), "n": json.dumps({field: new})})


NAME = """(SELECT coalesce(nullif(trim(sp.first_name || ' ' || sp.last_name), ''), u.username)
           FROM users u LEFT JOIN staff_profiles sp ON sp.user_id = u.id WHERE u.id = {col})"""


def _claim_out(r: Any) -> dict[str, Any]:
    return {"id": str(r.id), "kind": r.kind, "owner": r.owner, "purpose": r.purpose,
            "expires_at": r.expires_at.isoformat() if r.expires_at else None, "source": r.source,
            "by": r.by, "at": r.created_at.isoformat()}


# ── The resource a claim is on ──────────────────────────────

async def _resource(db: AsyncSession, tid: Any, target: dict[str, Any]) -> dict[str, Any]:
    """{port_id} or {cable_id, fiber_no} → what it is, its owner record (for the audit), and whether it is faulty."""
    if target.get("port_id"):
        r = (await db.execute(text("""
            SELECT p.id AS port_id, p.port_label, p.status, a.id, a.asset_code FROM net_ports p JOIN net_assets a ON a.id = p.asset_id
            WHERE p.id = :p AND p.tenant_id = :t AND a.design_id IS NULL AND a.deleted_at IS NULL FOR UPDATE OF p
        """), {"p": _id(target["port_id"], "The port"), "t": tid})).first()
        if r is None:
            raise _bad("That port is not in the live network", status.HTTP_404_NOT_FOUND)
        return {"kind": "asset", "row": r, "label": f"{r.asset_code} {r.port_label}", "faulty": r.status == "FAULTY",
                "where": "port_id = :port", "params": {"port": r.port_id}, "values": {"port_id": r.port_id}}
    c = (await db.execute(text("""
        SELECT id, asset_code, fiber_count FROM net_cables
        WHERE id = :c AND tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL FOR UPDATE
    """), {"c": _id(target.get("cable_id"), "The cable"), "t": tid})).first()
    if c is None:
        raise _bad("That cable is not in the live network", status.HTTP_404_NOT_FOUND)
    n = target.get("fiber_no")
    if not isinstance(n, int) or not c.fiber_count or not 1 <= n <= c.fiber_count:
        raise _bad(f"{c.asset_code} has fibres 1 to {c.fiber_count}" if c.fiber_count else f"{c.asset_code} has no fibre count recorded")
    fstat = (await db.execute(text("SELECT status FROM net_fibers WHERE cable_id = :c AND fiber_no = :n"),
                              {"c": c.id, "n": n})).scalar()
    return {"kind": "cable", "row": c, "label": f"{c.asset_code} fibre {n}", "faulty": fstat == "FAULTY",
            "where": "cable_id = :cable AND fiber_no = :fibre", "params": {"cable": c.id, "fibre": n},
            "values": {"cable_id": c.id, "fiber_no": n}}


async def _active(db: AsyncSession, res: dict[str, Any]) -> Any:
    return (await db.execute(text(f"""
        SELECT id, kind, owner, purpose, expires_at, source, created_at, {NAME.format(col='x.created_by')} AS by
        FROM net_capacity_claims x WHERE {res['where']} AND released_at IS NULL
    """), res["params"])).first()


async def claim(db: AsyncSession, tid: Any, caller: Any, target: dict[str, Any], kind: str, owner: str,
                purpose: str | None = None, expires_at: Any = None) -> dict[str, Any]:
    """Reserve (until expires_at) or allocate a port or a fibre for an owner. Refused while someone else holds it."""
    if kind not in ("RESERVED", "ALLOCATED"):
        raise _bad("kind must be RESERVED or ALLOCATED")
    owner = (owner or "").strip()
    if not owner:
        raise _bad("Say who it is for (the owner)")
    until = None
    if kind == "RESERVED":
        if expires_at is None:
            raise _bad("A reservation needs an expiry")
        until = _when(expires_at, "The expiry")
        now = datetime.datetime.now(datetime.timezone.utc)
        if until <= now:
            raise _bad("The expiry must be in the future")
        if until > now + MAX_RESERVATION:
            raise _bad("A reservation runs at most a year; allocate it instead")
    res = await _resource(db, tid, target)
    if res["faulty"]:
        raise _bad(f"{res['label']} is faulty: it can't be reserved or allocated", status.HTTP_409_CONFLICT)
    await expire(db, tid)
    held = await _active(db, res)
    if held is not None:
        if kind == "ALLOCATED" and held.kind == "RESERVED" and held.owner.lower() == owner.lower():
            await db.execute(text("""UPDATE net_capacity_claims SET released_at = clock_timestamp(), released_by = :by,
                                     release_reason = 'allocated' WHERE id = :i"""), {"i": held.id, "by": getattr(caller, "id", None)})
        else:
            what = "reserved" if held.kind == "RESERVED" else "allocated"
            until_s = f" until {held.expires_at:%d %b %Y}" if held.expires_at else ""
            raise _bad(f"{res['label']} is already {what} for {held.owner}{until_s}", status.HTTP_409_CONFLICT)
    try:
        async with db.begin_nested():
            await db.execute(text("""
                INSERT INTO net_capacity_claims (tenant_id, port_id, cable_id, fiber_no, kind, owner, purpose, expires_at, created_by)
                VALUES (:t, :port_id, :cable_id, :fiber_no, :k, :o, :p, :e, :by)
            """), {"t": tid, "port_id": None, "cable_id": None, "fiber_no": None, **res["values"], "k": kind, "o": owner,
                   "p": (purpose or "").strip() or None, "e": until, "by": getattr(caller, "id", None)})
    except IntegrityError:                    # someone claimed it between our check and the insert
        raise _bad(f"{res['label']} was just claimed by someone else", status.HTTP_409_CONFLICT) from None
    word = "reserved" if kind == "RESERVED" else "allocated"
    await _audit(db, tid, caller, res["kind"], res["row"], "claims", None,
                 f"{res['label']} {word} for {owner}" + (f" until {until:%d %b %Y}" if until else ""))
    return _claim_out(await _active(db, res))


async def release(db: AsyncSession, tid: Any, caller: Any, claim_id: Any) -> None:
    await expire(db, tid)
    c = (await db.execute(text("""
        SELECT id, kind, owner, port_id, cable_id, fiber_no, released_at, release_reason FROM net_capacity_claims
        WHERE id = :i AND tenant_id = :t FOR UPDATE
    """), {"i": _id(claim_id, "The claim"), "t": tid})).first()
    if c is None:
        raise _bad("That claim is not recorded", status.HTTP_404_NOT_FOUND)
    if c.released_at is not None:
        raise _bad(f"It was already released ({c.release_reason})", status.HTTP_409_CONFLICT)
    res = await _resource(db, tid, {"port_id": c.port_id} if c.port_id else {"cable_id": c.cable_id, "fiber_no": c.fiber_no})
    await db.execute(text("""UPDATE net_capacity_claims SET released_at = clock_timestamp(), released_by = :by,
                             release_reason = 'released' WHERE id = :i"""), {"i": c.id, "by": getattr(caller, "id", None)})
    word = "reserved" if c.kind == "RESERVED" else "allocated"
    await _audit(db, tid, caller, res["kind"], res["row"], "claims", f"{res['label']} {word} for {c.owner}", None)


# ── Reading ──────────────────────────────────────────────────

async def port_claims(db: AsyncSession, tid: Any, asset_id: Any) -> dict[str, dict[str, Any]]:
    """{port id: its active claim} for a device."""
    from app.modules.network import fibre_paths
    await fibre_paths._asset(db, tid, asset_id)                       # 6.1: another tenant's id is "not found"
    await expire(db, tid)
    rows = (await db.execute(text(f"""
        SELECT x.id, x.port_id, x.kind, x.owner, x.purpose, x.expires_at, x.source, x.created_at, {NAME.format(col='x.created_by')} AS by
        FROM net_capacity_claims x JOIN net_ports p ON p.id = x.port_id
        WHERE p.asset_id = :a AND x.tenant_id = :t AND x.released_at IS NULL
    """), {"a": _id(asset_id, "The device"), "t": tid})).all()
    return {str(r.port_id): _claim_out(r) for r in rows}


async def fibre_claims(db: AsyncSession, tid: Any, cable_id: Any) -> dict[int, dict[str, Any]]:
    if (await db.execute(text("SELECT 1 FROM net_cables WHERE id = :c AND tenant_id = :t AND design_id IS NULL "
                              "AND deleted_at IS NULL"), {"c": _id(cable_id, "The cable"), "t": tid})).first() is None:
        raise _bad("That cable is not in the live network", status.HTTP_404_NOT_FOUND)   # 6.1
    await expire(db, tid)
    rows = (await db.execute(text(f"""
        SELECT x.id, x.fiber_no, x.kind, x.owner, x.purpose, x.expires_at, x.source, x.created_at, {NAME.format(col='x.created_by')} AS by
        FROM net_capacity_claims x WHERE x.cable_id = :c AND x.tenant_id = :t AND x.released_at IS NULL
    """), {"c": _id(cable_id, "The cable"), "t": tid})).all()
    return {r.fiber_no: _claim_out(r) for r in rows}


async def _observed(db: AsyncSession, col: str, rid: Any) -> dict[str, Any] | None:
    o = (await db.execute(text(f"""
        SELECT value, source, observed_at, note, {NAME.format(col='o.recorded_by')} AS who
        FROM net_capacity_observations o WHERE {col} = :i ORDER BY observed_at DESC, created_at DESC LIMIT 1
    """), {"i": rid})).first()
    if o is None:
        return None
    return {"value": o.value, "source": f"{SOURCE_WORD[o.source]}, "
            f"observed {o.observed_at:%d %b %Y %H:%M}, recorded by {o.who or 'unknown'}" + (f" ({o.note})" if o.note else ""),
            "kind": o.source, "observed_at": o.observed_at.isoformat()}


async def _design_source(db: AsyncSession, tid: Any, entity: str, rid: Any, origin: Any, field: str) -> str:
    """Where the planned figure comes from: the last direct change to it on the live record, else the design."""
    changed = (await db.execute(text("""
        SELECT actor_label, occurred_at, action, new_data->'provenance'->>'ticket' AS ticket FROM network_audit_log
        WHERE tenant_id = :t AND entity_id = :i AND design_id IS NULL AND :f = ANY(changed_fields)
        ORDER BY occurred_at DESC LIMIT 1
    """), {"t": tid, "i": rid, "f": field})).first()
    if changed and changed.action == "maintenance":           # chunk 5.5: a published maintenance change set
        return f"Changed by maintenance ticket {changed.ticket}, published by {changed.actor_label}, {changed.occurred_at:%d %b %Y}"
    if changed:
        return f"Changed on the live record by {changed.actor_label}, {changed.occurred_at:%d %b %Y}"
    if origin:
        name = (await db.execute(text("SELECT name FROM designs WHERE id = :d"), {"d": origin})).scalar()
        return f"From design {name}" if name else "From its design"
    return "Recorded on the live record"


async def asset_capacity(db: AsyncSession, tid: Any, asset_id: Any) -> dict[str, Any]:
    from app.modules.network import fibre_paths
    a = await fibre_paths._asset(db, tid, asset_id)
    await fibre_paths.ensure_ports(db, tid, a)
    await expire(db, tid)
    origin = (await db.execute(text("SELECT origin_design_id FROM net_assets WHERE id = :a"), {"a": a.id})).scalar()
    n = (await db.execute(text("""
        SELECT count(*) AS ports,
               count(*) FILTER (WHERE p.port_type NOT IN ('SPLITTER_IN', 'FDT_IN', 'UPLINK')) AS serving,
               count(x.id) FILTER (WHERE x.kind = 'RESERVED') AS reserved,
               count(x.id) FILTER (WHERE x.kind = 'ALLOCATED') AS allocated
        FROM net_ports p LEFT JOIN net_capacity_claims x ON x.port_id = p.id AND x.released_at IS NULL
        WHERE p.asset_id = :a
    """), {"a": a.id})).one()
    cabinet_inventory = (await fibre_paths.ports(db, tid, a.id, materialize=False))["cabinet"]["inventory"] if a.asset_type == "CABINET" else None
    return {"unit": "ports", **({"cabinet_inventory": cabinet_inventory} if cabinet_inventory else {}), "measures": [
        {"measure": "design", "value": a.capacity, "source": await _design_source(db, tid, "asset", a.id, origin, "capacity")},
        {"measure": "installed", "value": n.serving if n.ports or a.cabinet_module_size else None,
         "source": f"{n.ports} ports recorded on the device" if n.ports else "No ports recorded"},
        {"measure": "reserved", "value": n.reserved, "source": "Active reservations on its ports"},
        {"measure": "allocated", "value": n.allocated, "source": "Allocations on its ports"},
        {"measure": "observed", **(await _observed(db, "asset_id", a.id) or {"value": None, "source": "Nothing observed yet"})},
    ]}


async def cable_capacity(db: AsyncSession, tid: Any, cable_id: Any) -> dict[str, Any]:
    c = (await db.execute(text("""
        SELECT id, asset_code, fiber_count, origin_design_id FROM net_cables
        WHERE id = :c AND tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL
    """), {"c": _id(cable_id, "The cable"), "t": tid})).first()
    if c is None:
        raise _bad("That cable is not in the live network", status.HTTP_404_NOT_FOUND)
    await expire(db, tid)
    n = (await db.execute(text("""
        SELECT count(*) FILTER (WHERE kind = 'RESERVED') AS reserved, count(*) FILTER (WHERE kind = 'ALLOCATED') AS allocated
        FROM net_capacity_claims WHERE cable_id = :c AND released_at IS NULL
    """), {"c": c.id})).one()
    faulty = (await db.execute(text("SELECT count(*) FROM net_fibers WHERE cable_id = :c AND status = 'FAULTY'"),
                               {"c": c.id})).scalar_one()
    return {"unit": "fibres", "measures": [
        {"measure": "design", "value": c.fiber_count, "source": await _design_source(db, tid, "cable", c.id, c.origin_design_id, "fiber_count")},
        {"measure": "installed", "value": (c.fiber_count - faulty) if c.fiber_count else None,
         "source": f"{c.fiber_count} fibres in the cable" + (f", {faulty} faulty" if faulty else "") if c.fiber_count else "No fibre count recorded"},
        {"measure": "reserved", "value": n.reserved, "source": "Active reservations on its fibres"},
        {"measure": "allocated", "value": n.allocated, "source": "Allocations on its fibres"},
        {"measure": "observed", **(await _observed(db, "cable_id", c.id) or {"value": None, "source": "Nothing observed yet"})},
    ]}


async def observe(db: AsyncSession, tid: Any, caller: Any, target: dict[str, Any], value: Any, source: str,
                  observed_at: Any = None, note: str | None = None) -> None:
    """Record a measured / reported 'in use' figure for a device or a cable."""
    if target.get("asset_id"):                      # the record first: another tenant's id is "not found", not "bad input"
        row = (await db.execute(text("SELECT id, asset_code FROM net_assets WHERE id = :i AND tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL"),
                                {"i": _id(target["asset_id"], "The device"), "t": tid})).first()
        kind, col = "asset", "asset_id"
    else:
        row = (await db.execute(text("SELECT id, asset_code FROM net_cables WHERE id = :i AND tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL"),
                                {"i": _id(target.get("cable_id"), "The cable"), "t": tid})).first()
        kind, col = "cable", "cable_id"
    if row is None:
        raise _bad(f"That {'device' if kind == 'asset' else 'cable'} is not in the live network", status.HTTP_404_NOT_FOUND)
    if source not in SOURCES:
        raise _bad(f"source must be one of {', '.join(SOURCES)}")
    if not isinstance(value, int) or value < 0:
        raise _bad("The value is a whole number of 0 or more")
    when = _when(observed_at, "The time observed") if observed_at else datetime.datetime.now(datetime.timezone.utc)
    if when > datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=5):
        raise _bad("An observation can't be in the future")
    await db.execute(text(f"""
        INSERT INTO net_capacity_observations (tenant_id, {col}, value, source, observed_at, note, recorded_by)
        VALUES (:t, :i, :v, :s, :w, :n, :by)
    """), {"t": tid, "i": row.id, "v": value, "s": source, "w": when, "n": (note or "").strip() or None,
           "by": getattr(caller, "id", None)})
    await _audit(db, tid, caller, kind, row, "observed", None, f"{value} in use ({source}, {when:%d %b %Y %H:%M})")
