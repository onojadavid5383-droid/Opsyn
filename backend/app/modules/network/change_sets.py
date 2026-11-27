# ============================================================
# OPSYN — network/change_sets.py
# Chunk 5.5 (DC-44..46): maintenance and fault changes to live plant -- only through a controlled change set, opened
# from a ticket, approved by someone other than its author, published in one transaction like a handover, and kept
# as provenance on every record it changed.
#
#   DRAFT      opened from a ticket (Tasks); items added / removed by anyone with network.edit
#   SUBMITTED  its author (or anyone with network.edit) submits it: no more item changes
#   APPROVED   one approval by someone other than its author (DC-46); or REJECTED with a note
#   PUBLISHED  applied to the live records in one transaction: refused as a whole if any record changed since its item
#              was proposed, or a change is no longer legal (a status move off the lifecycle graph)
#   WITHDRAWN  by its author or anyone with network.edit, before publishing
#
# Items, on a live device or cable:
#   MOVE      a device to a point / a cable along a new line
#   STATUS    FAULTY (a fault) or ACTIVE (repaired) -- along the lifecycle graph
#   CAPACITY  a device's capacity / a cable's fibre count
#   TYPE      replacing equipment: a device's type / a cable's category (with the new capacity / fibre count, if any)
#   RETIRE    out of service (RETIRED; the record is kept)
# DC-45: these are the plant; network/service.py and cable_service.py refuse them as direct edits. Records (names,
# notes, attributes, relations, terminations, claims, observations) stay direct.
#
# Provenance: each published change writes one audit entry on its record (action "maintenance") naming the ticket,
# the change set, its author and approver, and before / after; the row trigger is switched off for those updates so
# the change appears once. The record's timeline shows it as "Changed by maintenance ticket T-…".
# ============================================================

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.network.asset_types import ASSET_TYPES, CABLE_CATEGORIES
from app.modules.network import cabinet_layout
from app.modules.network.lifecycle import can_transition

KINDS = ("MOVE", "STATUS", "CAPACITY", "TYPE", "RETIRE")
KIND_WORD = {"MOVE": "Move", "STATUS": "Status", "CAPACITY": "Capacity", "TYPE": "Replace with", "RETIRE": "Retire"}
OPEN = ("DRAFT", "SUBMITTED", "APPROVED")
NAME = """(SELECT coalesce(nullif(trim(sp.first_name || ' ' || sp.last_name), ''), u.username)
           FROM users u LEFT JOIN staff_profiles sp ON sp.user_id = u.id WHERE u.id = {col})"""


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


def _id(v: Any, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except (TypeError, ValueError):
        raise _bad(f"{what} is not a valid id") from None


# ── DC-45: the plant is changed only through a change set ─────

PLANT_ASSET = {"geometry": "position", "lifecycle_status": "status", "capacity": "capacity"}
PLANT_CABLE = {"geometry": "route", "lifecycle_status": "status", "fiber_count": "fibre count"}


def refuse_plant_edit(what: list[str]) -> None:
    """A direct edit of the plant itself (DC-45) is refused, naming what and where to do it instead."""
    if what:
        raise _bad(f"The {' and '.join(what)} of live plant change only through a maintenance change set on a ticket "
                   "(approved by someone else, then published)", status.HTTP_409_CONFLICT)


def refuse_plant_removal(code: str) -> None:
    raise _bad(f"{code} is live plant: retire it through a maintenance change set on a ticket", status.HTTP_409_CONFLICT)


# ── Reading ──────────────────────────────────────────────────

async def _set_row(db: AsyncSession, tid: Any, set_id: Any, lock: bool = False) -> Any:
    r = (await db.execute(text(f"""
        SELECT s.*, t.ticket_number, t.title AS task_title FROM net_change_sets s JOIN tasks t ON t.id = s.task_id
        WHERE s.id = :i AND s.tenant_id = :t {'FOR UPDATE OF s' if lock else ''}
    """), {"i": _id(set_id, "The change set"), "t": tid})).first()
    if r is None:
        raise _bad("That change set is not recorded", status.HTTP_404_NOT_FOUND)
    return r


async def get(db: AsyncSession, tid: Any, set_id: Any) -> dict[str, Any]:
    s = (await db.execute(text(f"""
        SELECT s.id, s.status, s.title, s.task_id, t.ticket_number, t.title AS task_title, s.created_at, s.submitted_at,
               s.decided_at, s.decision_note, s.published_at, s.result, s.created_by,
               {NAME.format(col='s.created_by')} AS author, {NAME.format(col='s.submitted_by')} AS submitter,
               {NAME.format(col='s.decided_by')} AS decider, {NAME.format(col='s.published_by')} AS publisher
        FROM net_change_sets s JOIN tasks t ON t.id = s.task_id WHERE s.id = :i AND s.tenant_id = :t
    """), {"i": _id(set_id, "The change set"), "t": tid})).first()
    if s is None:
        raise _bad("That change set is not recorded", status.HTTP_404_NOT_FOUND)
    items = (await db.execute(text(f"""
        SELECT i.id, i.kind, i.proposed, i.reason, i.created_at, i.asset_id, i.cable_id, i.base_updated_at,
               coalesce(a.asset_code, c.asset_code) AS code, coalesce(a.asset_type, c.cable_category) AS typ,
               coalesce(a.lifecycle_status, c.lifecycle_status) AS state, coalesce(a.capacity, c.fiber_count) AS capacity,
               coalesce(a.updated_at, c.updated_at) AS updated_at, {NAME.format(col='i.created_by')} AS who
        FROM net_change_items i LEFT JOIN net_assets a ON a.id = i.asset_id LEFT JOIN net_cables c ON c.id = i.cable_id
        WHERE i.change_set_id = :s ORDER BY i.created_at, i.id
    """), {"s": s.id})).all()
    return {"id": str(s.id), "status": s.status, "title": s.title, "task_id": str(s.task_id), "ticket": s.ticket_number,
            "task_title": s.task_title, "author": s.author, "author_id": str(s.created_by) if s.created_by else None,
            "created_at": s.created_at.isoformat(),
            "submitted": {"by": s.submitter, "at": s.submitted_at.isoformat()} if s.submitted_at else None,
            "decided": {"by": s.decider, "at": s.decided_at.isoformat(), "note": s.decision_note} if s.decided_at else None,
            "published": {"by": s.publisher, "at": s.published_at.isoformat(), "result": s.result} if s.published_at else None,
            "items": [{"id": str(i.id), "kind": i.kind, "target": "asset" if i.asset_id else "cable",
                       "target_id": str(i.asset_id or i.cable_id), "code": i.code, "type": i.typ, "state": i.state,
                       "proposed": i.proposed, "reason": i.reason, "by": i.who,
                       "stale": s.status in OPEN and i.updated_at != i.base_updated_at} for i in items]}


async def listing(db: AsyncSession, tid: Any, state: str | None = None, task_id: Any = None,
                  record_id: Any = None) -> list[dict[str, Any]]:
    """Change sets, newest first: all, by status, of one ticket, or touching one record."""
    rows = (await db.execute(text(f"""
        SELECT s.id, s.status, s.title, t.ticket_number, s.created_at, {NAME.format(col='s.created_by')} AS author,
               (SELECT count(*) FROM net_change_items i WHERE i.change_set_id = s.id) AS items
        FROM net_change_sets s JOIN tasks t ON t.id = s.task_id
        WHERE s.tenant_id = :t AND (CAST(:st AS text) IS NULL OR s.status = :st)
          AND (CAST(:task AS uuid) IS NULL OR s.task_id = :task)
          AND (CAST(:rec AS uuid) IS NULL OR EXISTS (SELECT 1 FROM net_change_items i WHERE i.change_set_id = s.id
                                                     AND (i.asset_id = :rec OR i.cable_id = :rec)))
        ORDER BY s.created_at DESC LIMIT 200
    """), {"t": tid, "st": state, "task": _id(task_id, "The ticket") if task_id else None,
           "rec": _id(record_id, "The record") if record_id else None})).all()
    return [{"id": str(r.id), "status": r.status, "title": r.title, "ticket": r.ticket_number, "author": r.author,
             "created_at": r.created_at.isoformat(), "items": r.items} for r in rows]


# ── Drafting ─────────────────────────────────────────────────

async def open_set(db: AsyncSession, tid: Any, caller: Any, task_ref: Any, title: str) -> dict[str, Any]:
    """Open a change set from a ticket: its id or its ticket number."""
    ref = str(task_ref or "").strip()
    if not ref:
        raise _bad("Name the ticket the change is for")
    try:
        tid_ref: Any = uuid.UUID(ref)
    except ValueError:
        tid_ref = None
    task = (await db.execute(text("""
        SELECT id, ticket_number FROM tasks WHERE tenant_id = :t AND coalesce(is_deleted, false) = false
          AND (id = CAST(:i AS uuid) OR upper(ticket_number) = upper(:n))
    """), {"t": tid, "i": str(tid_ref) if tid_ref else None, "n": ref})).first()
    if task is None:
        raise _bad(f"No open ticket {ref}", status.HTTP_404_NOT_FOUND)
    title = (title or "").strip()
    if not title:
        raise _bad("Give the change set a title")
    sid = (await db.execute(text("""
        INSERT INTO net_change_sets (tenant_id, task_id, title, created_by) VALUES (:t, :task, :title, :by) RETURNING id
    """), {"t": tid, "task": task.id, "title": title[:200], "by": getattr(caller, "id", None)})).scalar_one()
    return await get(db, tid, sid)


async def _target(db: AsyncSession, tid: Any, target: str, rid: Any) -> Any:
    table, typ, cap = (("net_assets", "asset_type", "capacity") if target == "asset"
                       else ("net_cables", "cable_category", "fiber_count"))
    module_column = "cabinet_module_size" if target == "asset" else "NULL AS cabinet_module_size"
    tube_column = "fibres_per_tube" if target == "cable" else "NULL AS fibres_per_tube"
    r = (await db.execute(text(f"""
        SELECT id, asset_code, {typ} AS typ, {cap} AS capacity, lifecycle_status, updated_at,
               {module_column}, {tube_column}, attributes ? '_cabinet_configuration' AS configured_cabinet,
               ST_AsGeoJSON(geom, 7) AS g FROM {table}
        WHERE id = :i AND tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL
    """), {"i": _id(rid, "The record"), "t": tid})).first()
    if r is None:
        raise _bad(f"That {'device' if target == 'asset' else 'cable'} is not in the live network", status.HTTP_404_NOT_FOUND)
    return r


def _check(target: str, row: Any, kind: str, p: dict[str, Any]) -> dict[str, Any]:
    """The proposed values, validated and normalised, for this kind of change."""
    if row.lifecycle_status == "RETIRED":
        raise _bad(f"{row.asset_code} is retired")
    if kind == "MOVE":
        g = p.get("geometry") or {}
        want = "Point" if target == "asset" else "LineString"
        coords = g.get("coordinates")
        if g.get("type") != want or not isinstance(coords, list):
            raise _bad(f"Moving a {'device' if target == 'asset' else 'cable'} needs a {want}")
        pts = [coords] if want == "Point" else coords
        for c in pts:
            if not (isinstance(c, list) and len(c) >= 2 and all(isinstance(v, (int, float)) for v in c[:2])
                    and -180 <= c[0] <= 180 and -90 <= c[1] <= 90):
                raise _bad("A coordinate is not [lng, lat]")
        if want == "LineString" and len(coords) < 2:
            raise _bad("A cable's line needs at least two points")
        return {"geometry": {"type": want, "coordinates": coords}}
    if kind == "STATUS":
        to = str(p.get("to") or "").upper()
        if to not in ("FAULTY", "ACTIVE"):
            raise _bad("A status change is to FAULTY (a fault) or ACTIVE (repaired); retiring is its own change")
        if not can_transition(row.lifecycle_status, to):
            raise _bad(f"{row.asset_code} is {row.lifecycle_status.lower()}: it can't become {to.lower()}")
        return {"to": to}
    if kind == "CAPACITY":
        if getattr(row, "configured_cabinet", False):
            raise _bad("This cabinet has a provisioned layout. Its capacity is tied to its termination and splice records.")
        v = p.get("capacity")
        if type(v) is not int or v < (0 if target == "asset" else 1):
            raise _bad("The capacity is a whole number" + (" of 0 or more" if target == "asset" else " of fibres, 1 or more"))
        out = {"capacity": v}
        if "module_size" in p or "installed_modules" in p:
            if target != "asset" or row.typ != "CABINET":
                raise _bad("Module layouts apply to cabinets")
            size, installed = p.get("module_size"), p.get("installed_modules")
            if type(size) is not int or size not in cabinet_layout.MODULE_SIZES:
                raise _bad("A cabinet module has 12, 24 or 48 positions")
            if not size <= v <= cabinet_layout.MAX_POSITIONS or v % size:
                raise _bad(f"Design capacity must be a multiple of {size}, up to {cabinet_layout.MAX_POSITIONS}")
            if type(installed) is not int or not 0 <= installed <= v // size:
                raise _bad("Installed module count must fit the design capacity")
            out.update(module_size=size, installed_modules=installed)
        elif row.cabinet_module_size is not None:
            raise _bad("Change the capacity together with the cabinet module layout")
        if target == "cable":
            width = p.get("fibres_per_tube")
            if width is None:
                width = row.fibres_per_tube
            if width is not None:
                if type(width) is not int or not 1 <= width <= 48 or v % width:
                    raise _bad("Fibres per tube must be a whole number from 1 to 48 that divides the cable's fibre count")
                out["fibres_per_tube"] = width
        return out
    if kind == "TYPE":
        if row.cabinet_module_size is not None or getattr(row, "configured_cabinet", False):
            raise _bad("A configured cabinet cannot be reclassified. Retire it through maintenance instead.")
        new = str(p.get("type") or "").upper()
        known = ASSET_TYPES if target == "asset" else CABLE_CATEGORIES
        if new not in known:
            raise _bad(f"Unknown {'device type' if target == 'asset' else 'cable category'} '{new}'")
        if new == row.typ:
            raise _bad(f"{row.asset_code} is already a {new}")
        out: dict[str, Any] = {"type": new}
        if p.get("capacity") is not None:
            out.update(_check(target, row, "CAPACITY", {"capacity": p["capacity"]}))
        return out
    if kind == "RETIRE":
        if not can_transition(row.lifecycle_status, "RETIRED"):
            raise _bad(f"{row.asset_code} is {row.lifecycle_status.lower()}: it can't be retired")
        return {}
    raise _bad(f"kind must be one of {', '.join(KINDS)}")


async def add_item(db: AsyncSession, tid: Any, caller: Any, set_id: Any, target: str, rid: Any, kind: str,
                   proposed: dict[str, Any] | None, reason: str) -> dict[str, Any]:
    cs = await _set_row(db, tid, set_id, lock=True)
    if cs.status != "DRAFT":
        raise _bad(f"The change set is {cs.status.lower()}: items change only while it is a draft", status.HTTP_409_CONFLICT)
    if target not in ("asset", "cable"):
        raise _bad("target must be asset or cable")
    kind = str(kind or "").upper()
    if kind not in KINDS:
        raise _bad(f"kind must be one of {', '.join(KINDS)}")
    reason = (reason or "").strip()
    if not reason:
        raise _bad("Say why (the reason is kept with the change)")
    row = await _target(db, tid, target, rid)
    value = _check(target, row, kind, proposed or {})
    col = "asset_id" if target == "asset" else "cable_id"
    if (await db.execute(text(f"SELECT 1 FROM net_change_items WHERE change_set_id = :s AND {col} = :i AND kind = :k"),
                         {"s": cs.id, "i": row.id, "k": kind})).first():
        raise _bad(f"This change set already has a {KIND_WORD[kind].lower()} change for {row.asset_code}", status.HTTP_409_CONFLICT)
    await db.execute(text(f"""
        INSERT INTO net_change_items (tenant_id, change_set_id, {col}, kind, proposed, reason, base_updated_at, created_by)
        VALUES (:t, :s, :i, :k, CAST(:p AS jsonb), :r, :base, :by)
    """), {"t": tid, "s": cs.id, "i": row.id, "k": kind, "p": json.dumps(value), "r": reason, "base": row.updated_at,
           "by": getattr(caller, "id", None)})
    return await get(db, tid, cs.id)


async def remove_item(db: AsyncSession, tid: Any, caller: Any, set_id: Any, item_id: Any) -> dict[str, Any]:
    cs = await _set_row(db, tid, set_id, lock=True)
    if cs.status != "DRAFT":
        raise _bad(f"The change set is {cs.status.lower()}: items change only while it is a draft", status.HTTP_409_CONFLICT)
    gone = (await db.execute(text("DELETE FROM net_change_items WHERE id = :i AND change_set_id = :s"),
                             {"i": _id(item_id, "The item"), "s": cs.id})).rowcount
    if not gone:
        raise _bad("That item is not in this change set", status.HTTP_404_NOT_FOUND)
    return await get(db, tid, cs.id)


# ── Review ───────────────────────────────────────────────────

async def _step(db: AsyncSession, cs: Any, frm: tuple[str, ...], sets: str, params: dict[str, Any]) -> None:
    if cs.status not in frm:
        raise _bad(f"The change set is {cs.status.lower()}", status.HTTP_409_CONFLICT)
    await db.execute(text(f"UPDATE net_change_sets SET {sets} WHERE id = :i"), {"i": cs.id, **params})


async def submit(db: AsyncSession, tid: Any, caller: Any, set_id: Any) -> dict[str, Any]:
    cs = await _set_row(db, tid, set_id, lock=True)
    if not (await db.execute(text("SELECT 1 FROM net_change_items WHERE change_set_id = :s"), {"s": cs.id})).first():
        raise _bad("Add at least one change before submitting")
    await _step(db, cs, ("DRAFT",), "status = 'SUBMITTED', submitted_by = :by, submitted_at = clock_timestamp()",
                {"by": getattr(caller, "id", None)})
    return await get(db, tid, cs.id)


async def decide(db: AsyncSession, tid: Any, caller: Any, set_id: Any, decision: str, note: str | None) -> dict[str, Any]:
    """DC-46: one approval by someone other than its author; a rejection needs a note."""
    cs = await _set_row(db, tid, set_id, lock=True)
    if cs.created_by is not None and cs.created_by == getattr(caller, "id", None):
        raise _bad("You opened this change set, so someone else has to approve or reject it", status.HTTP_403_FORBIDDEN)
    decision = str(decision or "").upper()
    if decision not in ("APPROVE", "REJECT"):
        raise _bad("decision must be APPROVE or REJECT")
    note = (note or "").strip() or None
    if decision == "REJECT" and not note:
        raise _bad("Say why it is rejected")
    await _step(db, cs, ("SUBMITTED",), "status = :st, decided_by = :by, decided_at = clock_timestamp(), decision_note = :n",
                {"st": "APPROVED" if decision == "APPROVE" else "REJECTED", "by": getattr(caller, "id", None), "n": note})
    return await get(db, tid, cs.id)


async def withdraw(db: AsyncSession, tid: Any, caller: Any, set_id: Any) -> dict[str, Any]:
    cs = await _set_row(db, tid, set_id, lock=True)
    await _step(db, cs, OPEN, "status = 'WITHDRAWN'", {})
    return await get(db, tid, cs.id)


# ── Publishing ───────────────────────────────────────────────

APPLY = {
    ("asset", "MOVE"): "geom = ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326)",
    ("cable", "MOVE"): "geom = ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326), route_method = 'MANUAL_GEOMETRY'",
    ("asset", "STATUS"): "lifecycle_status = :to",
    ("cable", "STATUS"): "lifecycle_status = :to",
    ("asset", "CAPACITY"): "capacity = :cap, cabinet_module_size = :module_size",
    ("cable", "CAPACITY"): "fiber_count = :cap, fibres_per_tube = coalesce(:width, fibres_per_tube)",
    ("asset", "TYPE"): "asset_type = :typ, capacity = coalesce(:cap, capacity)",
    ("cable", "TYPE"): "cable_category = :typ, fiber_count = coalesce(:cap, fiber_count)",
    ("asset", "RETIRE"): "lifecycle_status = 'RETIRED'",
    ("cable", "RETIRE"): "lifecycle_status = 'RETIRED'",
}
FIELDS = {"MOVE": ["geom"], "STATUS": ["lifecycle_status"], "CAPACITY": ["capacity"], "TYPE": ["type", "capacity"],
          "RETIRE": ["lifecycle_status"]}


def _summary(kind: str, before: Any, p: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    if kind == "MOVE":
        return {"geometry": json.loads(before.g)}, {"geometry": p["geometry"]}
    if kind == "STATUS":
        return {"status": before.lifecycle_status}, {"status": p["to"]}
    if kind == "CAPACITY":
        return {"capacity": before.capacity}, {"capacity": p["capacity"]}
    if kind == "TYPE":
        return ({"type": before.typ, "capacity": before.capacity},
                {"type": p["type"], "capacity": p.get("capacity", before.capacity)})
    return {"status": before.lifecycle_status}, {"status": "RETIRED"}


async def _install_cabinet_modules(db: AsyncSession, tid: Any, row: Any, p: dict[str, Any]) -> int:
    modules = cabinet_layout.layout(row.id, p["capacity"], p["module_size"])
    positions = [position for module in modules[:p["installed_modules"]] for position in module["positions"]]
    wanted = {position["id"]: position["label"] for position in positions}
    existing = (await db.execute(text("""
        SELECT id, port_label, port_type FROM net_ports WHERE asset_id = :a AND tenant_id = :t
    """), {"a": row.id, "t": tid})).all()
    if existing and any(port.port_type != "CABINET" or wanted.get(str(port.id)) != port.port_label for port in existing):
        raise _bad("The proposed layout would move, remove or replace a recorded port", status.HTTP_409_CONFLICT)
    await db.execute(text("""
        INSERT INTO net_ports (id, tenant_id, asset_id, port_label, port_no, port_type, direction, source_table)
        SELECT CAST(x.id AS uuid), :t, :a, x.label, x.no, 'CABINET', 'BIDI', 'cabinet_layout'
        FROM jsonb_to_recordset(CAST(:positions AS jsonb)) AS x(id text, label text, no integer)
        ON CONFLICT (id) DO NOTHING
    """), {"a": row.id, "t": tid, "positions": json.dumps(positions)})
    return len(existing)


async def publish(db: AsyncSession, tid: Any, caller: Any, set_id: Any) -> dict[str, Any]:
    """Apply an approved change set to the live records, all or nothing, with provenance on each."""
    from app.modules.design.audit import actor_label
    cs = await _set_row(db, tid, set_id, lock=True)
    if cs.status != "APPROVED":
        raise _bad(f"Only an approved change set is published; this one is {cs.status.lower()}", status.HTTP_409_CONFLICT)
    items = (await db.execute(text("""
        SELECT id, kind, asset_id, cable_id, proposed, reason, base_updated_at FROM net_change_items
        WHERE change_set_id = :s ORDER BY created_at, id
    """), {"s": cs.id})).all()
    names = (await db.execute(text(f"SELECT {NAME.format(col='CAST(:a AS uuid)')} AS a, {NAME.format(col='CAST(:d AS uuid)')} AS d"),
                              {"a": cs.created_by, "d": cs.decided_by})).one()
    applied, refused = [], []
    async with db.begin_nested():
        rows = []
        for it in items:
            target = "asset" if it.asset_id else "cable"
            table = "net_assets" if target == "asset" else "net_cables"
            locked = (await db.execute(text(f"SELECT id FROM {table} WHERE id = :i FOR UPDATE"),
                                       {"i": it.asset_id or it.cable_id})).first()
            try:
                row = await _target(db, tid, target, it.asset_id or it.cable_id) if locked else None
            except HTTPException:
                row = None
            if row is None:
                refused.append(f"{it.kind.lower()}: the record is no longer in the live network")
                continue
            if row.updated_at != it.base_updated_at:
                refused.append(f"{row.asset_code} changed since this was proposed: propose it again")
                continue
            try:
                p = _check(target, row, it.kind, it.proposed)
            except HTTPException as exc:
                refused.append(f"{row.asset_code}: {exc.detail}")
                continue
            rows.append((it, target, table, row, p))
        if refused:
            raise _bad("Not published -- " + "; ".join(refused), status.HTTP_409_CONFLICT)
        layout_assets = {row.id for _, _, _, row, p in rows if "module_size" in p}
        if any(row.id in layout_assets and it.kind in ("TYPE", "RETIRE") for it, _, _, row, _ in rows):
            raise _bad("Configure the cabinet layout separately from replacement or retirement")
        await db.execute(text("SELECT set_config('app.audit_bulk', 'off', true)"))      # one entry per change, below
        for it, target, table, row, p in rows:
            old, new = _summary(it.kind, row, p)
            fields = FIELDS[it.kind]
            if "module_size" in p:
                previous = await _install_cabinet_modules(db, tid, row, p)
                old.update(module_size=row.cabinet_module_size, installed_ports=previous)
                new.update(module_size=p["module_size"], installed_ports=p["installed_modules"] * p["module_size"])
                fields = [*fields, "cabinet_module_size", "installed_ports"]
            if target == "cable" and it.kind in ("CAPACITY", "TYPE") and "capacity" in p:
                width = p.get("fibres_per_tube", row.fibres_per_tube)
                relabel = (width or 12) != (row.fibres_per_tube or 12)
                recorded = (await db.execute(text("""
                    SELECT 1 FROM (
                        SELECT fiber_no FROM net_fiber_ends WHERE cable_id = :i
                        UNION ALL SELECT fiber_no FROM net_fibers WHERE cable_id = :i
                        UNION ALL SELECT fiber_no FROM net_capacity_claims WHERE cable_id = :i AND released_at IS NULL
                    ) fibres WHERE :relabel OR fiber_no > :cap LIMIT 1
                """), {"i": row.id, "relabel": relabel, "cap": p["capacity"]})).first()
                if recorded:
                    raise _bad("This cable change would relabel or remove recorded fibres", status.HTTP_409_CONFLICT)
                if width != row.fibres_per_tube:
                    old["fibres_per_tube"] = row.fibres_per_tube
                    new["fibres_per_tube"] = width
                    fields = [*fields, "fibres_per_tube"]
            await db.execute(text(f"""
                UPDATE {table} SET {APPLY[(target, it.kind)]}, updated_at = clock_timestamp(), updated_by = :by WHERE id = :i
            """), {"i": row.id, "by": getattr(caller, "id", None), "g": json.dumps(p.get("geometry")),
                   "to": p.get("to"), "cap": p.get("capacity"), "typ": p.get("type"),
                   "module_size": p.get("module_size"), "width": p.get("fibres_per_tube")})
            provenance = {"change_set": str(cs.id), "ticket": cs.ticket_number, "task_id": str(cs.task_id),
                          "title": cs.title, "reason": it.reason, "author": names.a, "approved_by": names.d}
            await db.execute(text("""
                INSERT INTO network_audit_log (tenant_id, entity_type, entity_id, entity_code, design_id, action, actor_id,
                                               actor_label, changed_fields, old_data, new_data)
                VALUES (:t, :k, :i, :c, NULL, 'maintenance', :a, :l, CAST(:f AS text[]), CAST(:o AS jsonb), CAST(:n AS jsonb))
            """), {"t": tid, "k": target, "i": row.id, "c": row.asset_code, "a": getattr(caller, "id", None),
                   "l": actor_label(caller), "f": fields, "o": json.dumps(old),
                   "n": json.dumps({**new, "provenance": provenance})})
            applied.append({"kind": it.kind, "target": target, "id": str(row.id), "code": row.asset_code,
                            "before": old, "after": new, "reason": it.reason})
        await db.execute(text("SELECT set_config('app.audit_bulk', '', true)"))
        if any(a["target"] == "cable" or a["kind"] in ("STATUS", "RETIRE", "TYPE") for a in applied):
            from app.modules.network.topology import sync_derived_connections
            await sync_derived_connections(db, tid)
        await db.execute(text("""
            UPDATE net_change_sets SET status = 'PUBLISHED', published_by = :by, published_at = clock_timestamp(),
                   result = CAST(:r AS jsonb) WHERE id = :i
        """), {"i": cs.id, "by": getattr(caller, "id", None), "r": json.dumps({"applied": applied})})
    return await get(db, tid, cs.id)
