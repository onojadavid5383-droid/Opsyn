# ============================================================
# OPSYN — app/modules/deployment/submissions.py
# Chunk 3.2: field submissions. What the field captures against a released
# construction package is recorded as a submission and changes nothing until a
# reviewer accepts it (migration 0122).
#
#   ASSET_POSITION   a device's as-built point          -> asbuilt_geom + geom
#   CABLE_ROUTE      a cable's as-built line            -> asbuilt_geom + geom (route_method IMPORTED)
#   SUBSTITUTION     a device installed differently     -> name / capacity / attributes
#   CONNECTION       a connection added or removed      -> net_connections row added / soft-deleted
#   DEVICE_ID        the id on the installed device     -> asset_code (the design code kept as proposed_code)
#                    (chunk C.9; never a variation; refused if another device of the type already has it)
#
# Retries: a submission may carry the field device's client_op_id; the same id
# again returns the first submission (no duplicate). Staleness: the target's
# updated_at is kept at capture; accepting after the row changed is refused
# (409) -- the reviewer rejects it and the field submits again. Acceptance of
# out-of-tolerance changes (variations) is chunk 3.3.
# ============================================================

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design.models import Design

KINDS = ("ASSET_POSITION", "CABLE_ROUTE", "SUBSTITUTION", "CONNECTION", "DEVICE_ID")
# ASBUILT_CAPTURE (field collection phase 4) is recorded by deployment/captures.submit_capture, not submit()
# chunk 3.3 (DC-33): what the field may change without a variation. A tenant overrides any of them in
# tenants.settings -> 'field_tolerances'. Substitutions and connection changes are scope changes: always a variation.
TOLERANCES = {"position_m": 2.0, "cable_length_m": 5.0, "cable_length_pct": 5.0}
TABLE = {"asset": "net_assets", "cable": "net_cables"}
TARGET = {"ASSET_POSITION": "asset", "CABLE_ROUTE": "cable", "SUBSTITUTION": "asset", "DEVICE_ID": "asset"}
# chunk C.9: the id on the physical device, entered at as-built capture; it replaces the proposed code
DEVICE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")
SUBSTITUTABLE = ("name", "capacity", "attributes")


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


async def _row(db: AsyncSession, design: Design, kind: str, rid: uuid.UUID) -> Any:
    row = (await db.execute(text(f"""
        SELECT id, asset_code, lifecycle_status, updated_at FROM {TABLE[kind]}
        WHERE id = :id AND design_id = :d AND deleted_at IS NULL
    """), {"id": rid, "d": design.id})).first()
    if row is None:
        raise _bad("That is not part of this deployment", status.HTTP_404_NOT_FOUND)
    return row


async def _device_id_clash(db: AsyncSession, design: Design, asset_id: Any, device_id: str) -> None:
    """The on-site id must not already be the code of another device of the same type, live or in this design."""
    other = (await db.execute(text("""
        SELECT o.asset_code, (o.design_id IS NULL) AS live FROM net_assets a
        JOIN net_assets o ON o.tenant_id = a.tenant_id AND o.asset_type = a.asset_type AND o.asset_code = :c
             AND o.id <> a.id AND o.deleted_at IS NULL AND (o.design_id IS NULL OR o.design_id = :d)
        WHERE a.id = :a LIMIT 1
    """), {"a": asset_id, "c": device_id, "d": design.id})).first()
    if other is not None:
        where = "in the live network" if other.live else "in this design"
        raise _bad(f"{device_id} is already the code of another device {where}", status.HTTP_409_CONFLICT)


def _uuid(v: Any, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except (ValueError, TypeError):
        raise _bad(f"{what} is not a valid id") from None


def _geometry(kind: str, geometry: Any) -> dict[str, Any]:
    want = "Point" if kind == "ASSET_POSITION" else "LineString"
    if not isinstance(geometry, dict) or geometry.get("type") != want:
        raise _bad(f"An as-built {'asset' if want == 'Point' else 'cable'} is a {want}")
    coords = geometry.get("coordinates") or []
    if want == "LineString" and len({tuple(c[:2]) for c in coords}) < 2:
        raise _bad("An as-built cable needs at least two different points")
    return {"type": want, "coordinates": coords}


async def _validate(db: AsyncSession, design: Design, kind: str, target_id: Any, payload: Any) -> tuple[uuid.UUID | None, Any, dict]:
    """(target id, target row, normalised payload) -- or a named refusal."""
    if kind not in KINDS:
        raise _bad(f"kind must be one of {', '.join(KINDS)}")
    if not isinstance(payload, dict):
        raise _bad("payload must be an object")
    if kind == "CONNECTION":
        change = payload.get("change")
        if change not in ("add", "remove"):
            raise _bad("A connection change is add or remove")
        src, dst = _uuid(payload.get("source_id"), "source_id"), _uuid(payload.get("dest_id"), "dest_id")
        if src == dst:
            raise _bad("A connection joins two different devices")
        for a in (src, dst):
            await _row(db, design, "asset", a)
        exists = (await db.execute(text("""
            SELECT 1 FROM net_connections WHERE design_id = :d AND deleted_at IS NULL
              AND source_asset_id = :s AND dest_asset_id = :t
        """), {"d": design.id, "s": src, "t": dst})).first() is not None
        if change == "add" and exists:
            raise _bad("Those devices are already connected", status.HTTP_409_CONFLICT)
        if change == "remove" and not exists:
            raise _bad("Those devices are not connected", status.HTTP_409_CONFLICT)
        return None, None, {"change": change, "source_id": str(src), "dest_id": str(dst)}
    tid_ = _uuid(target_id, "target_id")
    row = await _row(db, design, TARGET[kind], tid_)
    if kind in ("ASSET_POSITION", "CABLE_ROUTE"):
        if row.lifecycle_status == "CONSTRUCTION":
            raise _bad(f"{row.asset_code} isn't installed yet; record where it went once it is", status.HTTP_409_CONFLICT)
        return tid_, row, {"geometry": _geometry(kind, payload.get("geometry"))}
    if kind == "DEVICE_ID":
        if row.lifecycle_status == "CONSTRUCTION":
            raise _bad(f"{row.asset_code} isn't installed yet; record its id once it is", status.HTTP_409_CONFLICT)
        did = str(payload.get("device_id") or "").strip()
        if not DEVICE_ID.match(did):
            raise _bad("The device id is 1 to 100 letters, digits, dots, dashes, underscores or slashes")
        await _device_id_clash(db, design, tid_, did)
        return tid_, row, {"device_id": did}
    # SUBSTITUTION: what was installed instead (name, capacity, attributes), with why
    changes = {k: payload[k] for k in SUBSTITUTABLE if k in payload}
    if not changes:
        raise _bad("A substitution names what changed: name, capacity or attributes")
    if "attributes" in changes and not isinstance(changes["attributes"], dict):
        raise _bad("attributes must be an object")
    if "capacity" in changes and changes["capacity"] is not None and (not isinstance(changes["capacity"], int) or changes["capacity"] < 0):
        raise _bad("capacity must be a whole number")
    reason = str(payload.get("reason") or "").strip()
    if not reason:
        raise _bad("A substitution needs a reason")
    return tid_, row, {**changes, "reason": reason[:1000]}


async def _tolerances(db: AsyncSession, tid: uuid.UUID) -> dict[str, float]:
    own = (await db.execute(text("SELECT settings->'field_tolerances' FROM tenants WHERE id = :t"), {"t": tid})).scalar()
    out = dict(TOLERANCES)
    for k, v in (own or {}).items():
        if k in out and isinstance(v, (int, float)) and v >= 0:
            out[k] = float(v)
    return out


async def _measure(db: AsyncSession, tid: uuid.UUID, kind: str, target: uuid.UUID | None, clean: dict) -> tuple[dict, bool]:
    """How a submission compares with the released design, and whether it is outside tolerance (chunk 3.3)."""
    tol = await _tolerances(db, tid)
    g = json.dumps(clean.get("geometry")) if "geometry" in clean else None
    if kind == "ASSET_POSITION":
        moved = (await db.execute(text("""
            SELECT ST_Distance(coalesce(design_geom, geom)::geography, ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326)::geography)
            FROM net_assets WHERE id = :i
        """), {"g": g, "i": target})).scalar_one()
        m = {"measure": "moved_m", "value": round(float(moved), 2), "limit": tol["position_m"]}
        return m, m["value"] > m["limit"]
    if kind == "CABLE_ROUTE":
        r = (await db.execute(text("""
            SELECT ST_Length(coalesce(design_geom, geom)::geography) AS designed,
                   ST_Length(ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326)::geography) AS captured
            FROM net_cables WHERE id = :i
        """), {"g": g, "i": target})).one()
        limit = max(tol["cable_length_m"], float(r.designed) * tol["cable_length_pct"] / 100)
        change = abs(float(r.captured) - float(r.designed))
        m = {"measure": "length_change_m", "value": round(change, 2), "limit": round(limit, 2),
             "designed_m": round(float(r.designed), 2), "captured_m": round(float(r.captured), 2)}
        return m, change > limit
    if kind == "DEVICE_ID":
        return {"measure": "device_id"}, False                  # identity, not scope: never a variation
    return {"measure": "scope"}, True


def _out(r: Any, code: str | None, stale: bool, variation: Any = None) -> dict[str, Any]:
    return {"id": str(r.id), "kind": r.kind, "target_kind": r.target_kind,
            "measure": r.measure, "needs_variation": r.needs_variation,
            "variation": None if variation is None else {"id": str(variation.id), "status": variation.status,
                                                          "revision": variation.revision, "payload": variation.payload},
            "target_id": str(r.target_id) if r.target_id else None, "target_code": code, "payload": r.payload,
            "status": r.status, "note": r.note, "client_op_id": r.client_op_id,
            "submitted_at": r.submitted_at.isoformat(), "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
            "review_note": r.review_note, "stale": stale,
            # field collection phase 4 (0144): the device's capture time, what the reviewer must look at, history
            "captured_at": r.captured_at.isoformat() if getattr(r, "captured_at", None) else None,
            "flags": getattr(r, "flags", None) or [], "superseded_by": str(r.superseded_by) if getattr(r, "superseded_by", None) else None}


async def _describe(db: AsyncSession, r: Any) -> dict[str, Any]:
    code, stale = None, False
    if r.target_id is not None:
        t = (await db.execute(text(f"SELECT asset_code, updated_at FROM {TABLE[r.target_kind]} WHERE id = :i"),
                              {"i": r.target_id})).first()
        if t is not None:
            code = t.asset_code
            stale = r.status == "SUBMITTED" and r.base_updated_at is not None and t.updated_at != r.base_updated_at
    variation = None
    if r.variation_request_id is not None:
        variation = (await db.execute(text("SELECT id, status, revision, payload FROM approval_requests WHERE id = :v"),
                                      {"v": r.variation_request_id})).first()
    return _out(r, code, stale, variation)


async def submit(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, kind: str, target_id: Any,
                 payload: Any, client_op_id: str | None = None, note: str | None = None) -> dict[str, Any]:
    from app.modules.deployment import service as deployment
    await deployment.require_any_open(db, design)
    op_id = (client_op_id or "").strip()[:100] or None
    if op_id:
        prior = (await db.execute(text("SELECT * FROM field_submissions WHERE tenant_id = :t AND client_op_id = :o"),
                                  {"t": tid, "o": op_id})).first()
        if prior is not None:
            return {**(await _describe(db, prior)), "duplicate": True}
    target, row, clean = await _validate(db, design, kind, target_id, payload)
    dep = await deployment.package_for_target(db, design, TARGET.get(kind), target)     # chunk 4.4: the item's package
    measure, needs = await _measure(db, tid, kind, target, clean)
    r = (await db.execute(text("""
        INSERT INTO field_submissions (tenant_id, deployment_id, design_id, kind, target_kind, target_id, payload,
                                       base_updated_at, client_op_id, note, submitted_by, measure, needs_variation)
        VALUES (:t, :dep, :d, :k, :tk, :ti, CAST(:p AS jsonb), :base, :op, :n, :by, CAST(:m AS jsonb), :nv)
        ON CONFLICT (tenant_id, client_op_id) WHERE client_op_id IS NOT NULL DO NOTHING
        RETURNING *
    """), {"t": tid, "dep": dep.id, "d": design.id, "k": kind, "tk": TARGET.get(kind), "ti": target,
           "p": json.dumps(clean), "base": row.updated_at if row is not None else None, "op": op_id,
           "n": (note or "").strip() or None, "by": getattr(caller, "id", None), "m": json.dumps(measure),
           "nv": needs})).first()
    if r is None:                                            # a concurrent retry with the same op id won the race
        r = (await db.execute(text("SELECT * FROM field_submissions WHERE tenant_id = :t AND client_op_id = :o"),
                              {"t": tid, "o": op_id})).one()
        return {**(await _describe(db, r)), "duplicate": True}
    return {**(await _describe(db, r)), "duplicate": False}


async def listing(db: AsyncSession, design: Design) -> list[dict[str, Any]]:
    rows = (await db.execute(text("""
        SELECT * FROM field_submissions WHERE design_id = :d ORDER BY (status = 'SUBMITTED') DESC, submitted_at DESC LIMIT 200
    """), {"d": design.id})).all()
    return [await _describe(db, r) for r in rows]


async def _locked(db: AsyncSession, design: Design, sid: str) -> Any:
    r = (await db.execute(text("SELECT * FROM field_submissions WHERE id = :s AND design_id = :d FOR UPDATE"),
                          {"s": _uuid(sid, "submission"), "d": design.id})).first()
    if r is None:
        raise _bad("Submission not found", status.HTTP_404_NOT_FOUND)
    if r.status != "SUBMITTED":
        raise _bad(f"This submission is already {r.status.lower()}", status.HTTP_409_CONFLICT)
    return r


async def accept(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, sid: str, note: str | None = None) -> dict[str, Any]:
    from app.modules.deployment import service as deployment
    await deployment.require_any_open(db, design)
    r = await _locked(db, design, sid)
    await deployment.item_package(db, design, r.deployment_id)          # its own package must be in construction
    p = r.payload
    if r.target_id is not None:
        t = (await db.execute(text(f"SELECT updated_at FROM {TABLE[r.target_kind]} WHERE id = :i FOR UPDATE"),
                              {"i": r.target_id})).first()
        if t is None:
            raise _bad("What this submission is about no longer exists; reject it", status.HTTP_409_CONFLICT)
        if r.base_updated_at is not None and t.updated_at != r.base_updated_at:
            raise _bad("It changed since this was captured: reject it and capture it again", status.HTTP_409_CONFLICT)
    # a stale capture is refused first: it must be captured again whatever its variation says (chunk 3.3)
    if r.needs_variation:
        v = None if r.variation_request_id is None else (await db.execute(text(
            "SELECT status FROM approval_requests WHERE id = :v"), {"v": r.variation_request_id})).scalar()
        if v != "APPROVED":
            raise _bad("This is outside tolerance: it needs an approved variation before it can be accepted"
                       + ("" if v is None else f" (its variation is {v.lower()})"), status.HTTP_409_CONFLICT)
    if r.kind in ("ASSET_POSITION", "CABLE_ROUTE"):
        route = ", route_method = 'IMPORTED'" if r.kind == "CABLE_ROUTE" else ""      # surveyed, as-built plant
        await db.execute(text(f"""
            UPDATE {TABLE[r.target_kind]} SET asbuilt_geom = ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326),
                   geom = ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326), updated_at = now(){route}
            WHERE id = :id
        """), {"g": json.dumps(p["geometry"]), "id": r.target_id})
    elif r.kind == "DEVICE_ID":
        await _device_id_clash(db, design, r.target_id, p["device_id"])
        await db.execute(text("""
            UPDATE net_assets SET proposed_code = coalesce(proposed_code, asset_code), asset_code = :c, updated_at = now()
            WHERE id = :id
        """), {"c": p["device_id"], "id": r.target_id})
    elif r.kind == "ASBUILT_CAPTURE":                 # field collection phase 4: one bundle, staged only
        from app.modules.deployment import captures
        await captures.accept_capture(db, design, r)
    elif r.kind == "SUBSTITUTION":
        await db.execute(text("""
            UPDATE net_assets SET
                name = CASE WHEN CAST(:has_name AS boolean) THEN :name ELSE name END,
                capacity = CASE WHEN CAST(:has_cap AS boolean) THEN CAST(:cap AS integer) ELSE capacity END,
                attributes = attributes || CAST(:attrs AS jsonb)
                             || jsonb_build_object('substitution_reason', CAST(:why AS text)),
                updated_at = now()
            WHERE id = :id
        """), {"has_name": "name" in p, "name": p.get("name"), "has_cap": "capacity" in p, "cap": p.get("capacity"),
               "attrs": json.dumps(p.get("attributes") or {}), "why": p.get("reason"), "id": r.target_id})
    else:   # CONNECTION
        src, dst = uuid.UUID(p["source_id"]), uuid.UUID(p["dest_id"])
        if p["change"] == "add":
            state = (await db.execute(text("SELECT lifecycle_status FROM net_assets WHERE id = :a"), {"a": src})).scalar_one()
            await db.execute(text("""
                INSERT INTO net_connections (tenant_id, design_id, source_asset_id, dest_asset_id, connection_type,
                                             lifecycle_status, attributes, created_by)
                VALUES (:t, :d, :s, :e, 'FEED', :st, CAST(:a AS jsonb), :by)
            """), {"t": tid, "d": design.id, "s": src, "e": dst, "st": state,
                   "a": json.dumps({"field_submission": str(r.id)}), "by": getattr(caller, "id", None)})
        else:
            await db.execute(text("""
                UPDATE net_connections SET deleted_at = now(), deleted_by = :by, updated_at = now()
                WHERE design_id = :d AND deleted_at IS NULL AND source_asset_id = :s AND dest_asset_id = :e
            """), {"d": design.id, "s": src, "e": dst, "by": getattr(caller, "id", None)})
    r = (await db.execute(text("""
        UPDATE field_submissions SET status = 'ACCEPTED', reviewed_by = :by, reviewed_at = clock_timestamp(), review_note = :n
        WHERE id = :s RETURNING *
    """), {"s": r.id, "by": getattr(caller, "id", None), "n": (note or "").strip() or None})).one()
    return await _describe(db, r)


async def reject(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, sid: str, note: str | None) -> dict[str, Any]:
    reason = (note or "").strip()
    if not reason:
        raise _bad("Say why it is rejected, so the field can correct it")
    r = await _locked(db, design, sid)
    r = (await db.execute(text("""
        UPDATE field_submissions SET status = 'REJECTED', reviewed_by = :by, reviewed_at = clock_timestamp(), review_note = :n
        WHERE id = :s RETURNING *
    """), {"s": r.id, "by": getattr(caller, "id", None), "n": reason[:2000]})).one()
    return await _describe(db, r)


async def raise_variation(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, sid: str, reason: str | None,
                          cost_impact: Any = None, schedule_impact_days: Any = None) -> dict[str, Any]:
    """Raise a variation for a submission outside tolerance (chunk 3.3): an approval request (VARIATION) with the scope
    (what the field changed and by how much), the cost and the schedule impact. A rejected or withdrawn variation can be
    replaced by a new one (the next revision); a pending or approved one can't."""
    from decimal import Decimal, InvalidOperation

    from app.modules.approval import service as approval
    why = (reason or "").strip()
    if not why:
        raise _bad("Say why the variation is needed")
    cost = None
    if cost_impact not in (None, ""):
        try:
            cost = Decimal(str(cost_impact)).quantize(Decimal("0.01"))
        except InvalidOperation:
            raise _bad("cost_impact must be an amount") from None
    days = None
    if schedule_impact_days not in (None, ""):
        if not isinstance(schedule_impact_days, int):
            raise _bad("schedule_impact_days must be a whole number of days")
        days = schedule_impact_days
    r = await _locked(db, design, sid)
    if not r.needs_variation:
        raise _bad("This is within tolerance: it needs no variation", status.HTTP_409_CONFLICT)
    revision = 1
    if r.variation_request_id is not None:
        prev = (await db.execute(text("SELECT status, revision FROM approval_requests WHERE id = :v"),
                                 {"v": r.variation_request_id})).one()
        if prev.status in ("PENDING", "APPROVED"):
            raise _bad(f"It already has a variation ({prev.status.lower()})", status.HTTP_409_CONFLICT)
        revision = prev.revision + 1
    code = (await _describe(db, r))["target_code"]
    payload = {"submission_id": str(r.id), "kind": r.kind, "target_code": code, "measure": r.measure,
               "change": r.payload, "reason": why, "cost_impact": None if cost is None else str(cost),
               "schedule_impact_days": days}
    req = await approval._create(db, tid, caller, design, "VARIATION", r.id, revision, why, payload, approval.VARIATION_STEPS)
    await db.execute(text("UPDATE field_submissions SET variation_request_id = :v WHERE id = :s"), {"v": req.id, "s": r.id})
    await approval._notify(db, tid, await approval.holders(db, tid, approval.VARIATION_STEPS[0][1]),
                           f"Variation to review: {design.name}",
                           f"{code or r.kind}: {why}", design, caller)
    r = (await db.execute(text("SELECT * FROM field_submissions WHERE id = :s"), {"s": r.id})).one()
    return await _describe(db, r)
