# ============================================================
# OPSYN DEPLOYMENT CAPTURE REVIEW — app/modules/deployment/capture_review.py
# Field collection & as-built capture, phase 5 (spec: "Review, adjustment, approval and revocation").
# Everyone holding asbuilt.review reviews; nobody reviews their own capture (capturer and reviewer stay separate).
#
#   queue()      a package's captures for the map: designed point, captured point, moved point, distance, status,
#                flags and conflicts grouped by item
#   accept() / reject()   the whole bundle (submissions.accept / reject): no partial acceptance
#   pick()       one of conflicting captures of an item: it is accepted, the other open ones rejected
#   move()       a reviewer moves a captured point before approval: the collector's point stays in the payload,
#                every move is kept in asbuilt_point_adjustments (who, when, why), the status is worked out again
#                (within the threshold INSTALLED, beyond ADJUSTED) and the reroute uses the moved point
#   reroute()    within the threshold cables stay as designed unless the reviewer approves a reroute
# Points lock when the package's as-built is approved (phase 7): its package is then no longer in construction.
# ============================================================

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design.models import Design

REVIEW = "asbuilt.review"


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


async def require_reviewer(db: AsyncSession, caller: Any, submission: Any | None = None) -> None:
    from app.modules.approval.service import can
    if not await can(db, caller, REVIEW):
        raise _bad("Reviewing as-built captures needs the 'asbuilt.review' permission", status.HTTP_403_FORBIDDEN)
    if submission is not None and submission.submitted_by == getattr(caller, "id", None):
        raise _bad("You captured this one: someone else reviews it", status.HTTP_403_FORBIDDEN)


async def _capture(db: AsyncSession, design: Design, sid: Any, lock: bool = False) -> Any:
    try:
        sid = uuid.UUID(str(sid))
    except (ValueError, TypeError):
        raise _bad("Submission not found", status.HTTP_404_NOT_FOUND) from None
    r = (await db.execute(text("SELECT * FROM field_submissions WHERE id = :s AND design_id = :d AND kind = 'ASBUILT_CAPTURE'"
                               + (" FOR UPDATE" if lock else "")), {"s": sid, "d": design.id})).first()
    if r is None:
        raise _bad("Capture not found", status.HTTP_404_NOT_FOUND)
    return r


async def _open_package(db: AsyncSession, r: Any) -> None:
    state = (await db.execute(text("SELECT status, package_number FROM deployments WHERE id = :d"), {"d": r.deployment_id})).one()
    if state.status != "IN_PROGRESS":
        raise _bad(f"{state.package_number}'s as-built is approved: its points are locked", status.HTTP_409_CONFLICT)


def point_of(payload: dict[str, Any]) -> dict[str, Any] | None:
    """The point that counts: the reviewer's move, else the collector's."""
    return payload.get("moved_geometry") or payload.get("geometry")


async def queue(db: AsyncSession, tid: uuid.UUID, design: Design, package_id: Any = None) -> dict[str, Any]:
    rows = (await db.execute(text("""
        SELECT s.id, s.target_id, s.status, s.payload, s.measure, s.flags, s.captured_at, s.submitted_at, s.reroute_approved,
               s.review_note, s.submitted_by, u.username AS collector, s.deployment_id,
               a.asset_code, a.proposed_code, a.asset_type, a.street,
               ST_AsGeoJSON(coalesce(a.design_geom, a.geom)) AS designed
        FROM field_submissions s
        LEFT JOIN users u ON u.id = s.submitted_by
        LEFT JOIN net_assets a ON a.id = s.target_id
        WHERE s.design_id = :d AND s.kind = 'ASBUILT_CAPTURE' AND (CAST(:p AS uuid) IS NULL OR s.deployment_id = :p)
        ORDER BY (s.status = 'SUBMITTED') DESC, s.submitted_at
    """), {"d": design.id, "p": package_id})).all()
    moves = {}
    for m in (await db.execute(text("""
        SELECT m.submission_id, ST_AsGeoJSON(m.original_geom) AS original, ST_AsGeoJSON(m.moved_geom) AS moved, m.reason,
               m.moved_at, u.username AS moved_by
        FROM asbuilt_point_adjustments m LEFT JOIN users u ON u.id = m.moved_by
        WHERE m.design_id = :d ORDER BY m.moved_at
    """), {"d": design.id})).all():
        moves.setdefault(m.submission_id, []).append({"original": json.loads(m.original), "moved": json.loads(m.moved),
                                                      "reason": m.reason, "moved_by": m.moved_by,
                                                      "moved_at": m.moved_at.isoformat()})
    items = []
    for r in rows:
        p = r.payload
        items.append({"id": str(r.id), "item_id": str(r.target_id) if r.target_id else None,
                      "code": r.proposed_code or r.asset_code or p.get("new_type"), "field_id": p.get("field_id"),
                      "type": r.asset_type or p.get("new_type"), "street": r.street or p.get("street"),
                      "capture_status": p.get("status"), "review_status": r.status, "measure": r.measure,
                      "flags": r.flags or [], "collector": r.collector, "submitted_by": str(r.submitted_by) if r.submitted_by else None,
                      "captured_at": r.captured_at.isoformat() if r.captured_at else None,
                      "submitted_at": r.submitted_at.isoformat(), "reroute_approved": r.reroute_approved,
                      "designed": json.loads(r.designed) if r.designed else None, "captured": p.get("geometry"),
                      "moved": p.get("moved_geometry"), "moves": moves.get(r.id, []),
                      "linked_box_id": p.get("linked_box_id"), "recapture_reason": p.get("recapture_reason"),
                      "review_note": r.review_note, "package_id": str(r.deployment_id)})
    conflicts: dict[str, list[str]] = {}
    for i in items:
        if i["item_id"] and i["review_status"] in ("SUBMITTED", "ACCEPTED") and any(
                f.get("code") == "conflicting_capture" for f in i["flags"]):
            conflicts.setdefault(i["item_id"], []).append(i["id"])
    return {"captures": items, "conflicts": [{"item_id": k, "captures": v} for k, v in conflicts.items() if len(v) > 1],
            "waiting": sum(1 for i in items if i["review_status"] == "SUBMITTED")}


async def accept(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, sid: Any, note: str | None = None) -> dict[str, Any]:
    from app.modules.deployment import submissions
    r = await _capture(db, design, sid)
    await require_reviewer(db, caller, r)
    return await submissions.accept(db, tid, caller, design, str(r.id), note)


async def reject(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, sid: Any, note: str | None) -> dict[str, Any]:
    from app.modules.deployment import submissions
    r = await _capture(db, design, sid)
    await require_reviewer(db, caller, r)
    return await submissions.reject(db, tid, caller, design, str(r.id), note)


async def pick(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, sid: Any, note: str | None = None) -> dict[str, Any]:
    """Accept this capture of an item and reject the other open captures of it."""
    from app.modules.deployment import submissions
    from app.modules.deployment import service as deployment
    await deployment.require_any_open(db, design)
    r = await _capture(db, design, sid, lock=True)
    await require_reviewer(db, caller, r)
    if r.target_id is None:
        raise _bad("Only captures of a listed item compete with each other")
    others = (await db.execute(text("""
        SELECT id FROM field_submissions WHERE design_id = :d AND kind = 'ASBUILT_CAPTURE' AND target_id = :t
          AND status = 'SUBMITTED' AND id <> :s ORDER BY id FOR UPDATE
    """), {"d": design.id, "t": r.target_id, "s": r.id})).scalars().all()
    for o in others:
        await submissions.reject(db, tid, caller, design, str(o), "Another capture of this item was picked on the map")
    out = r if r.status == "ACCEPTED" else None
    if out is None:
        return await submissions.accept(db, tid, caller, design, str(r.id), note)
    return await submissions._describe(db, r)


async def move(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, sid: Any, geometry: Any,
               reason: str | None) -> dict[str, Any]:
    from app.modules.deployment import captures, submissions
    from app.modules.deployment import service as deployment
    why = (reason or "").strip()
    if not why:
        raise _bad("Say why the point is moved")
    await deployment.require_any_open(db, design)
    r = await _capture(db, design, sid, lock=True)
    await require_reviewer(db, caller)                       # moving is review work; the collector may not move it
    if r.submitted_by == getattr(caller, "id", None):
        raise _bad("You captured this one: someone else moves its point", status.HTTP_403_FORBIDDEN)
    await _open_package(db, r)
    if r.status not in ("SUBMITTED", "ACCEPTED"):
        raise _bad(f"This capture is {r.status.lower()}: only open or accepted captures are moved", status.HTTP_409_CONFLICT)
    p = dict(r.payload)
    if p.get("status") == "NOT_INSTALLED":
        raise _bad("A not-installed item has no point to move", status.HTTP_409_CONFLICT)
    point = captures._point(geometry)
    before = point_of(p)
    await db.execute(text("""
        INSERT INTO asbuilt_point_adjustments (tenant_id, design_id, submission_id, original_geom, moved_geom, reason, moved_by)
        VALUES (:t, :d, :s, ST_SetSRID(ST_GeomFromGeoJSON(:o), 4326), ST_SetSRID(ST_GeomFromGeoJSON(:m), 4326), :why, :by)
    """), {"t": tid, "d": design.id, "s": r.id, "o": json.dumps(before), "m": json.dumps(point), "why": why[:1000],
           "by": caller.id})
    p["moved_geometry"] = point
    measure = r.measure
    if r.target_id is not None and p.get("status") != "ADDED":       # an added box has no designed point
        p["status"], measure = await captures.status_for(db, tid, r.target_id, point)
    reroute = r.reroute_approved and p["status"] == "INSTALLED"            # an ADJUSTED item reroutes anyway
    await db.execute(text("""
        UPDATE field_submissions SET payload = CAST(:p AS jsonb), measure = CAST(:m AS jsonb), reroute_approved = :rr
        WHERE id = :s
    """), {"p": json.dumps(p), "m": json.dumps(measure), "rr": reroute, "s": r.id})
    if r.status == "ACCEPTED" and r.target_id is not None:                # already staged: the item follows
        await db.execute(text("""
            UPDATE net_assets SET asbuilt_geom = ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326), capture_status = :st,
                   updated_at = now() WHERE id = :i
        """), {"g": json.dumps(point), "st": p["status"], "i": r.target_id})
    r = (await db.execute(text("SELECT * FROM field_submissions WHERE id = :s"), {"s": r.id})).one()
    return await submissions._describe(db, r)


async def reroute(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, sid: Any, approved: bool) -> dict[str, Any]:
    """Approve (or withdraw) a reroute for an item installed within the threshold; ADJUSTED items always reroute."""
    from app.modules.deployment import submissions
    from app.modules.deployment import service as deployment
    await deployment.require_any_open(db, design)
    r = await _capture(db, design, sid, lock=True)
    await require_reviewer(db, caller, r)
    await _open_package(db, r)
    if r.payload.get("status") != "INSTALLED" or r.status not in ("SUBMITTED", "ACCEPTED"):
        raise _bad("A reroute is approved only for an item installed within the threshold", status.HTTP_409_CONFLICT)
    await db.execute(text("UPDATE field_submissions SET reroute_approved = :a WHERE id = :s"), {"a": bool(approved), "s": r.id})
    r = (await db.execute(text("SELECT * FROM field_submissions WHERE id = :s"), {"s": r.id})).one()
    return await submissions._describe(db, r)
