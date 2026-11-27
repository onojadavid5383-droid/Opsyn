# ============================================================
# OPSYN DEPLOYMENT CAPTURES — app/modules/deployment/captures.py
# Field collection & as-built capture, phase 4 (spec: "Capture statuses and form behaviour", "Duplicates and
# recapture"). One capture from the field is ONE submission (kind ASBUILT_CAPTURE): status, field id, point and linked
# box together, accepted or rejected as one (no partial acceptance).
#
#   status   NOT_INSTALLED   the collector answered "Installed? no"; nothing else is recorded
#            INSTALLED       within ADJUSTED_M of the proposed point (tenant setting field_tolerances.capture_adjusted_m)
#            ADJUSTED        beyond it; the as-built design approval covers it (decision D2): never a variation
#            ADDED           no proposed item: type, field id, point and the box it connects to
#   Installed vs Adjusted is Opsyn's, from the distance to the designed point, never the collector's.
#   flags    what the reviewer must look at: cables at a not-installed box, a capture outside the topology,
#            conflicting captures (different collectors not in one team), a submission after reassignment
#   refusals an item outside the collector's packages (403), a recapture without a reason (422), a field id already
#            used by another device of the type (409)
#
# accept() stages (decision D4): asbuilt_geom and capture_status only; geom moves on the as-built design approval
# (phase 7). The field id replaces asset_code and proposed_code keeps the design code (chunk C.9, kept 2026-11-25).
# A later accepted capture of the same item supersedes the earlier one, which is kept as history. An ADDED capture
# changes no row yet: phase 6 places the box in its chain when the design is approved.
# ============================================================

from __future__ import annotations

import datetime
import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design.models import Design

ADJUSTED_M = 7.0
STATUSES = ("INSTALLED", "ADJUSTED", "ADDED", "NOT_INSTALLED")
ADD_TYPES = ("FAT", "FDT", "CLOSURE", "POLE", "HANDHOLE")
UNLINKED_TYPES = ("POLE", "HANDHOLE")
BOX_TYPES = ("FDT", "FAT", "CLOSURE", "POLE", "HANDHOLE")
KIND = "ASBUILT_CAPTURE"


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


def _uuid(v: Any, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except (ValueError, TypeError):
        raise _bad(f"{what} is not a valid id") from None


async def adjusted_m(db: AsyncSession, tid: uuid.UUID) -> float:
    own = (await db.execute(text("SELECT settings->'field_tolerances'->'capture_adjusted_m' FROM tenants WHERE id = :t"),
                            {"t": tid})).scalar()
    return float(own) if isinstance(own, (int, float)) and own > 0 else ADJUSTED_M


def _point(geometry: Any) -> dict[str, Any]:
    if not isinstance(geometry, dict) or geometry.get("type") != "Point":
        raise _bad("A capture's position is a Point")
    c = geometry.get("coordinates") or []
    if (len(c) < 2 or not all(isinstance(v, (int, float)) for v in c[:2])
            or not -180 <= c[0] <= 180 or not -90 <= c[1] <= 90):
        raise _bad("A capture's position needs a longitude and a latitude")
    return {"type": "Point", "coordinates": [float(c[0]), float(c[1])]}


def _time(value: Any) -> datetime.datetime | None:
    """The device's capture time (ODK dateTime, ISO 8601 with an offset), or None when the form sent none."""
    if value in (None, ""):
        return None
    try:
        t = datetime.datetime.fromisoformat(str(value))
    except ValueError:
        raise _bad("captured_at is not a date and time") from None
    if t.tzinfo is None:
        raise _bad("captured_at needs a time zone offset")
    return t


async def _team(db: AsyncSession, user_id: Any) -> Any:
    return (await db.execute(text("SELECT team_id FROM staff_profiles WHERE user_id = :u"), {"u": user_id})).scalar()


async def status_for(db: AsyncSession, tid: uuid.UUID, asset_id: Any, point: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """INSTALLED or ADJUSTED from the distance to the designed point, and the measure behind it."""
    limit = await adjusted_m(db, tid)
    moved = (await db.execute(text("""
        SELECT ST_Distance(coalesce(design_geom, geom)::geography, ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326)::geography)
        FROM net_assets WHERE id = :i
    """), {"g": json.dumps(point), "i": asset_id})).scalar_one()
    value = round(float(moved), 2)
    return ("ADJUSTED" if value > limit else "INSTALLED"), {"measure": "moved_m", "value": value, "limit": limit}


async def _topology_flags(db: AsyncSession, design: Design, new_type: str, linked: Any) -> list[dict[str, Any]]:
    """What the cascade rules say about an added box, before phase 6 places it: a reverse feed, a full wing."""
    from app.modules.fttx_designer.engine.config import MAX_FAT_PER_WING
    if linked is None:
        return []
    flags = []
    if new_type == "FDT" and linked.asset_type == "FAT":
        flags.append({"code": "outside_topology", "message": "An FDT fed from a FAT reverses the feed (1:2 → 1:9 → 1:8 only)"})
    if new_type == "FAT" and linked.asset_type == "FAT":
        attrs = linked.attributes or {}
        if attrs.get("parent_fdt_code") and attrs.get("wing"):
            n = (await db.execute(text("""
                SELECT count(*) FROM net_assets WHERE design_id = :d AND deleted_at IS NULL AND asset_type = 'FAT'
                  AND attributes->>'parent_fdt_code' = :f AND attributes->>'wing' = :w
            """), {"d": design.id, "f": attrs["parent_fdt_code"], "w": attrs["wing"]})).scalar_one()
            if n >= MAX_FAT_PER_WING:
                flags.append({"code": "wing_over_limit",
                              "message": f"Wing {attrs['wing']} of {attrs['parent_fdt_code']} already holds {n} FATs "
                                         f"(at most three 1:9s and one 1:8)"})
    return flags


async def _open_captures(db: AsyncSession, design: Design, target: Any) -> list[Any]:
    return (await db.execute(text("""
        SELECT id, submitted_by, status FROM field_submissions
        WHERE design_id = :d AND kind = 'ASBUILT_CAPTURE' AND target_id = :t AND status IN ('SUBMITTED', 'ACCEPTED')
        ORDER BY submitted_at
    """), {"d": design.id, "t": target})).all()


async def submit_capture(db: AsyncSession, tid: uuid.UUID, collector: Any, design: Design, capture: dict[str, Any],
                         client_op_id: str | None = None, note: str | None = None) -> dict[str, Any]:
    """Record one capture for review. `capture`: item_id (a listed item) or added {new_type, linked_box_id};
    installed (bool, listed items); field_id and position (unless not installed); recapture_reason; captured_at;
    package_id (the form's package, required for an added item)."""
    from app.modules.deployment import assignments, submissions
    from app.modules.deployment import service as deployment
    await deployment.require_any_open(db, design)
    op_id = (client_op_id or "").strip()[:100] or None
    if op_id:
        prior = (await db.execute(text("SELECT * FROM field_submissions WHERE tenant_id = :t AND client_op_id = :o"),
                                  {"t": tid, "o": op_id})).first()
        if prior is not None:
            return {**(await submissions._describe(db, prior)), "duplicate": True}
    if not isinstance(capture, dict):
        raise _bad("A capture is an object")
    captured_at = _time(capture.get("captured_at"))
    flags: list[dict[str, Any]] = []
    added = capture["action"] == "add" if "action" in capture else capture.get("item_id") in (None, "")
    payload: dict[str, Any] = {"captured_at": capture.get("captured_at"), "street": capture.get("street")}
    measure: dict[str, Any] = {"measure": "capture"}
    target = row = None
    if added:
        new_type = str(capture.get("new_type") or "").upper()
        if new_type not in ADD_TYPES:
            raise _bad(f"An added item is one of {', '.join(ADD_TYPES)}")
        package_id = _uuid(capture.get("package_id"), "package_id")
        if (await db.execute(text("SELECT 1 FROM deployments WHERE id = :p AND design_id = :d AND status = 'IN_PROGRESS'"),
                             {"p": package_id, "d": design.id})).first() is None:
            raise _bad("That package is not in construction in this design", status.HTTP_409_CONFLICT)
        standing = await assignments.standing(db, collector.id, package_id)
        if standing["standing"] == assignments.NONE:
            raise _bad("That package is not assigned to you", status.HTTP_403_FORBIDDEN)
        linked = None
        if new_type not in UNLINKED_TYPES or capture.get("linked_box_id"):
            lid = _uuid(capture.get("linked_box_id"), "linked_box_id")
            linked = (await db.execute(text("""
                SELECT id, asset_code, asset_type, attributes FROM net_assets
                WHERE id = :i AND design_id = :d AND deleted_at IS NULL AND asset_type = ANY(:types)
            """), {"i": lid, "d": design.id, "types": list(BOX_TYPES)})).first()
            if linked is None:
                raise _bad("The box it connects to is not in this design", status.HTTP_404_NOT_FOUND)
        flags += await _topology_flags(db, design, new_type, linked)
        payload |= {"status": "ADDED", "new_type": new_type, "linked_box_id": str(linked.id) if linked else None,
                    "field_id": capture.get("field_id"), "geometry": _point(capture.get("position"))}
    else:
        target = _uuid(capture.get("item_id"), "item_id")
        row = (await db.execute(text("""
            SELECT id, asset_code, asset_type, lifecycle_status, updated_at FROM net_assets
            WHERE id = :i AND design_id = :d AND deleted_at IS NULL
        """), {"i": target, "d": design.id})).first()
        if row is None:
            raise _bad("That item is not part of this deployment", status.HTTP_404_NOT_FOUND)
        standing = await assignments.item_standing(db, collector.id, design.id, target)
        package_id = standing["package_id"]
        if capture.get("installed") is not True:
            payload |= {"status": "NOT_INSTALLED"}
            cables = (await db.execute(text("""
                SELECT count(*) FROM net_cables WHERE design_id = :d AND deleted_at IS NULL
                  AND (source_asset_id = :a OR dest_asset_id = :a)
            """), {"d": design.id, "a": target})).scalar_one()
            if cables:
                flags.append({"code": "cables_at_not_installed_box",
                              "message": f"{cables} cable(s) end at {row.asset_code}, reported not installed"})
        else:
            point = _point(capture.get("position"))
            state, measure = await status_for(db, tid, target, point)
            payload |= {"status": state, "field_id": capture.get("field_id"), "geometry": point}
        # recapture and conflict (spec "Duplicates and recapture")
        earlier = await _open_captures(db, design, target)
        if earlier:
            if not str(capture.get("recapture_reason") or "").strip():
                raise _bad(f"{row.asset_code} was captured before: a recapture needs a reason")
            payload["recapture_reason"] = str(capture["recapture_reason"]).strip()[:1000]
            mine = await _team(db, collector.id)
            for e in earlier:
                theirs = await _team(db, e.submitted_by) if e.submitted_by else None
                if e.submitted_by != collector.id and (mine is None or mine != theirs):
                    flags.append({"code": "conflicting_capture", "submission_id": str(e.id),
                                  "message": f"{row.asset_code} was also captured by another collector"})
    if payload.get("status") != "NOT_INSTALLED":
        fid = str(payload.get("field_id") or "").strip()
        if not submissions.DEVICE_ID.match(fid):
            raise _bad("The field id is 1 to 100 letters, digits, dots, dashes, underscores or slashes")
        payload["field_id"] = fid
        if target is not None:
            await submissions._device_id_clash(db, design, target, fid)
    if standing["standing"] == assignments.GRACE:
        # phone clocks can be changed: every arrival after the reassignment is flagged, whatever its capture time
        flags.append({"code": "submitted_after_reassignment",
                      "message": "Arrived after the package was reassigned; check its capture time"})
        ended = standing["ended_at"]
        if captured_at is None:
            flags.append({"code": "capture_time_missing", "message": "The phone sent no capture time"})
        elif captured_at > ended:
            flags.append({"code": "captured_after_reassignment",
                          "message": f"Captured {captured_at.isoformat()}, after the reassignment at {ended.isoformat()}"})
    r = (await db.execute(text("""
        INSERT INTO field_submissions (tenant_id, deployment_id, design_id, kind, target_kind, target_id, payload,
                                       base_updated_at, client_op_id, note, submitted_by, measure, needs_variation,
                                       captured_at, flags)
        VALUES (:t, :dep, :d, 'ASBUILT_CAPTURE', :tk, :ti, CAST(:p AS jsonb), :base, :op, :n, :by, CAST(:m AS jsonb), false,
                CAST(:at AS timestamptz), CAST(:f AS jsonb))
        ON CONFLICT (tenant_id, client_op_id) WHERE client_op_id IS NOT NULL DO NOTHING
        RETURNING *
    """), {"t": tid, "dep": package_id, "d": design.id, "tk": "asset" if target else None, "ti": target,
           "p": json.dumps(payload), "base": row.updated_at if row is not None else None, "op": op_id,
           "n": (note or "").strip() or None, "by": collector.id, "m": json.dumps(measure),
           "at": captured_at, "f": json.dumps(flags)})).first()
    if r is None:                                             # a concurrent retry with the same op id won
        r = (await db.execute(text("SELECT * FROM field_submissions WHERE tenant_id = :t AND client_op_id = :o"),
                              {"t": tid, "o": op_id})).one()
        return {**(await submissions._describe(db, r)), "duplicate": True}
    for f in flags:                                           # the other side of a conflict is flagged too
        if f["code"] == "conflicting_capture":
            await db.execute(text("""
                UPDATE field_submissions SET flags = flags || CAST(:f AS jsonb) WHERE id = :s
            """), {"s": f["submission_id"], "f": json.dumps([{"code": "conflicting_capture", "submission_id": str(r.id),
                                                              "message": "Also captured by another collector"}])})
    return {**(await submissions._describe(db, r)), "duplicate": False}


async def accept_capture(db: AsyncSession, design: Design, r: Any) -> None:
    """Stage an accepted capture on its item (called by submissions.accept inside its locks)."""
    from app.modules.deployment import submissions
    p = r.payload
    if r.target_id is None:                       # ADDED: placed in its chain when the design is approved (phase 6)
        return
    if p["status"] == "NOT_INSTALLED":
        await db.execute(text("""
            UPDATE net_assets SET capture_status = 'NOT_INSTALLED', asbuilt_geom = NULL, updated_at = now() WHERE id = :i
        """), {"i": r.target_id})
    else:
        await submissions._device_id_clash(db, design, r.target_id, p["field_id"])
        await db.execute(text("""
            UPDATE net_assets SET capture_status = :s, asbuilt_geom = ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326),
                   proposed_code = coalesce(proposed_code, asset_code), asset_code = :c, updated_at = now()
            WHERE id = :i
        """), {"s": p["status"], "g": json.dumps(p.get("moved_geometry") or p["geometry"]),   # a reviewer's move wins
               "c": p["field_id"], "i": r.target_id})
    # the latest accepted capture wins; earlier accepted ones stay as history
    await db.execute(text("""
        UPDATE field_submissions SET status = 'SUPERSEDED', superseded_by = :s
        WHERE design_id = :d AND kind = 'ASBUILT_CAPTURE' AND target_id = :t AND status = 'ACCEPTED' AND id <> :s
    """), {"s": r.id, "d": design.id, "t": r.target_id})
