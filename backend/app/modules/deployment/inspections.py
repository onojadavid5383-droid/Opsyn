# ============================================================
# OPSYN — deployment/inspections.py
# Chunk 4.3 (migration 0129): inspections and defects on a construction package.
#
#   inspections   DC-38: acceptance needs, for every required inspection kind (FINAL by default; a tenant adds kinds in
#                 tenants.settings -> 'required_inspections'), a latest inspection that PASSED, with COMPLETE evidence
#                 (uploaded and hash-verified, as for tests -- quality.py), recorded by someone other than the person
#                 accepting.
#   defects       BLOCKING or MINOR, on the package or one of its devices/cables. OPEN -> FIXED (a note and complete
#                 evidence of the fix) -> VERIFIED by someone other than the fixer; or WAIVED by someone who may accept
#                 as-built (asbuilt.accept), with a written reason. DC-39: an OPEN or FIXED blocking defect blocks
#                 acceptance. Every step is audited on the design and keeps who and when; nothing is deleted.
# Evidence for an inspection or a fix is declared and uploaded with the same two steps as test evidence; it targets
# the package itself (target_kind 'package').
# ============================================================

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.deployment import quality
from app.modules.design import audit
from app.modules.design.models import Design

REQUIRED_INSPECTIONS = ["FINAL"]
SEVERITIES = ("BLOCKING", "MINOR")


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


def _uuid(v: Any, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except (ValueError, TypeError):
        raise _bad(f"{what} is not a valid id") from None


async def required_inspections(db: AsyncSession, tid: Any) -> list[str]:
    own = (await db.execute(text("SELECT settings->'required_inspections' FROM tenants WHERE id = :t"), {"t": tid})).scalar()
    out = list(REQUIRED_INSPECTIONS)
    if isinstance(own, list):
        out += [k for k in own if isinstance(k, str) and quality.TEST_KIND.match(k) and k not in out]
    return out


async def _open(db: AsyncSession, design: Design, package_id: Any = None) -> Any:
    """The package in construction a new inspection or defect is recorded on (named when the design has several)."""
    from app.modules.deployment.service import _require_open
    return await _require_open(db, design, package_id=package_id)


async def _own(db: AsyncSession, design: Design, deployment_id: Any) -> Any:
    """The package an existing inspection or defect belongs to; it must still be in construction."""
    from app.modules.deployment.service import item_package
    return await item_package(db, design, deployment_id)


async def _may(db: AsyncSession, caller: Any, key: str, what: str) -> None:
    from app.modules.approval.service import can
    if not await can(db, caller, key):
        raise _bad(f"{what} needs the '{key}' permission", status.HTTP_403_FORBIDDEN)


# ── Inspections ──────────────────────────────────────────────

async def record_inspection(db: AsyncSession, tid: Any, caller: Any, design: Design, kind: str, result: str,
                            note: str | None = None, package_id: Any = None) -> dict[str, Any]:
    await _may(db, caller, "deployment.verify", "Recording an inspection")
    dep = await _open(db, design, package_id)
    kind = (kind or "").strip().upper()
    if not quality.TEST_KIND.match(kind):
        raise _bad("kind is a short code such as FINAL")
    result = (result or "").upper()
    if result not in ("PASS", "FAIL"):
        raise _bad("result is PASS or FAIL")
    note = (note or "").strip() or None
    if result == "FAIL" and not note:
        raise _bad("Say what failed")
    r = (await db.execute(text("""
        INSERT INTO field_inspections (tenant_id, deployment_id, design_id, kind, result, note, inspected_by)
        VALUES (:t, :dep, :d, :k, :r, :n, :by) RETURNING id, inspected_at
    """), {"t": tid, "dep": dep.id, "d": design.id, "k": kind, "r": result, "n": note, "by": getattr(caller, "id", None)})).one()
    await audit.summary(db, tid, design.id, "inspection_recorded", caller, None,
                        {"package": dep.package_number, "kind": kind, "result": result, "note": note})
    return {"id": str(r.id), "kind": kind, "result": result, "inspected_at": r.inspected_at.isoformat()}


async def declare_evidence(db: AsyncSession, tid: Any, caller: Any, design: Design, filename: str, content_type: str,
                           size_bytes: int, sha256: str, inspection_id: Any = None, defect_id: Any = None) -> dict[str, Any]:
    """Step 1 of an upload for an inspection or a defect fix (step 2 is quality.upload_evidence). The evidence goes
    to the package of that inspection or defect."""
    from app.modules.deployment.service import require_any_open
    await require_any_open(db, design)
    if (inspection_id is None) == (defect_id is None):
        raise _bad("Evidence belongs to one inspection or one defect")
    name, sha = quality.check_file(filename, content_type, size_bytes, sha256)
    if inspection_id is not None:
        found = (await db.execute(text("SELECT id, deployment_id FROM field_inspections WHERE id = :i AND design_id = :d"),
                                  {"i": _uuid(inspection_id, "inspection"), "d": design.id})).first()
        if found is None:
            raise _bad("That inspection is not of this package", status.HTTP_404_NOT_FOUND)
    else:
        found = (await db.execute(text("SELECT id, deployment_id FROM field_defects WHERE id = :i AND design_id = :d"),
                                  {"i": _uuid(defect_id, "defect"), "d": design.id})).first()
        if found is None:
            raise _bad("That defect is not of this package", status.HTTP_404_NOT_FOUND)
    dep = await _own(db, design, found.deployment_id)
    ok = found.id
    r = (await db.execute(text("""
        INSERT INTO field_evidence (tenant_id, deployment_id, design_id, target_kind, target_id, inspection_id, defect_id,
                                    filename, content_type, size_bytes, sha256, uploaded_by)
        VALUES (:t, :dep, :d, 'package', :dep, :ins, :def, :f, :ct, :sz, :sha, :by) RETURNING id
    """), {"t": tid, "dep": dep.id, "d": design.id, "ins": ok if inspection_id is not None else None,
           "def": ok if defect_id is not None else None, "f": name, "ct": content_type, "sz": size_bytes, "sha": sha,
           "by": getattr(caller, "id", None)})).scalar_one()
    return {"id": str(r), "status": "PENDING"}


async def missing_inspections(db: AsyncSession, tid: Any, dep_id: Any, acceptor_id: Any = None) -> list[str]:
    """What stops acceptance on inspections (DC-38). With `acceptor_id`, an inspection recorded by that person doesn't
    count: someone else must inspect."""
    out = []
    for kind in await required_inspections(db, tid):
        last = (await db.execute(text("""
            SELECT id, result, inspected_by FROM field_inspections
            WHERE deployment_id = :dep AND kind = :k ORDER BY inspected_at DESC, id DESC LIMIT 1
        """), {"dep": dep_id, "k": kind})).first()
        if last is None:
            out.append(f"no {kind} inspection")
        elif last.result != "PASS":
            out.append(f"the last {kind} inspection failed")
        elif (await db.execute(text("SELECT 1 FROM field_evidence WHERE inspection_id = :i AND status = 'COMPLETE' LIMIT 1"),
                               {"i": last.id})).first() is None:
            out.append(f"the {kind} inspection has no complete evidence")
        elif acceptor_id is not None and last.inspected_by == acceptor_id:
            out.append(f"the {kind} inspection was recorded by the person accepting; someone else must inspect")
    return out


# ── Defects ──────────────────────────────────────────────────

async def _defect(db: AsyncSession, design: Design, defect_id: Any) -> Any:
    row = (await db.execute(text("SELECT * FROM field_defects WHERE id = :i AND design_id = :d FOR UPDATE"),
                            {"i": _uuid(defect_id, "defect"), "d": design.id})).first()
    if row is None:
        raise _bad("Defect not found", status.HTTP_404_NOT_FOUND)
    return row


async def raise_defect(db: AsyncSession, tid: Any, caller: Any, design: Design, severity: str, description: str,
                       target_kind: str | None = None, target_id: Any = None, package_id: Any = None) -> dict[str, Any]:
    from app.modules.deployment.service import require_any_open
    await require_any_open(db, design)
    severity = (severity or "").upper()
    if severity not in SEVERITIES:
        raise _bad("severity is BLOCKING or MINOR")
    description = (description or "").strip()
    if not description:
        raise _bad("Describe the defect")
    kind, target, code = "package", None, None
    if target_kind not in (None, "", "package"):
        row = await quality._item(db, design, target_kind, target_id)       # a device or cable: its own package
        kind, target, code = target_kind, row.id, row.asset_code
        dep = await _own(db, design, row.deployment_id)
    else:
        dep = await _open(db, design, package_id)
    r = (await db.execute(text("""
        INSERT INTO field_defects (tenant_id, deployment_id, design_id, target_kind, target_id, severity, description, raised_by)
        VALUES (:t, :dep, :d, :k, :i, :s, :desc, :by) RETURNING id
    """), {"t": tid, "dep": dep.id, "d": design.id, "k": kind, "i": target, "s": severity, "desc": description,
           "by": getattr(caller, "id", None)})).scalar_one()
    await audit.summary(db, tid, design.id, "defect_raised", caller, None,
                        {"package": dep.package_number, "severity": severity, "on": code or "the package",
                         "description": description})
    return {"id": str(r), "status": "OPEN", "severity": severity}


async def fix_defect(db: AsyncSession, tid: Any, caller: Any, design: Design, defect_id: Any, note: str) -> dict[str, Any]:
    d = await _defect(db, design, defect_id)
    await _own(db, design, d.deployment_id)
    if d.status != "OPEN":
        raise _bad(f"This defect is {d.status.lower()}", status.HTTP_409_CONFLICT)
    note = (note or "").strip()
    if not note:
        raise _bad("Say how it was fixed")
    if (await db.execute(text("SELECT 1 FROM field_evidence WHERE defect_id = :i AND status = 'COMPLETE' LIMIT 1"),
                         {"i": d.id})).first() is None:
        raise _bad("Attach evidence of the fix (uploaded completely) first", status.HTTP_409_CONFLICT)
    await db.execute(text("""
        UPDATE field_defects SET status = 'FIXED', fix_note = :n, fixed_by = :by, fixed_at = clock_timestamp() WHERE id = :i
    """), {"n": note, "by": getattr(caller, "id", None), "i": d.id})
    await audit.summary(db, tid, design.id, "defect_fixed", caller, None, {"defect": str(d.id), "note": note})
    return {"id": str(d.id), "status": "FIXED"}


async def verify_defect(db: AsyncSession, tid: Any, caller: Any, design: Design, defect_id: Any) -> dict[str, Any]:
    await _may(db, caller, "deployment.verify", "Verifying a fix")
    d = await _defect(db, design, defect_id)
    await _own(db, design, d.deployment_id)
    if d.status != "FIXED":
        raise _bad(f"Only a fixed defect can be verified; this one is {d.status.lower()}", status.HTTP_409_CONFLICT)
    if d.fixed_by is not None and d.fixed_by == getattr(caller, "id", None):
        raise _bad("You recorded the fix, so someone else has to verify it", status.HTTP_403_FORBIDDEN)
    await db.execute(text("""
        UPDATE field_defects SET status = 'VERIFIED', verified_by = :by, verified_at = clock_timestamp() WHERE id = :i
    """), {"by": getattr(caller, "id", None), "i": d.id})
    await audit.summary(db, tid, design.id, "defect_verified", caller, None, {"defect": str(d.id)})
    return {"id": str(d.id), "status": "VERIFIED"}


async def waive_defect(db: AsyncSession, tid: Any, caller: Any, design: Design, defect_id: Any, reason: str) -> dict[str, Any]:
    await _may(db, caller, "asbuilt.accept", "Waiving a defect")
    d = await _defect(db, design, defect_id)
    await _own(db, design, d.deployment_id)
    if d.status not in ("OPEN", "FIXED"):
        raise _bad(f"This defect is {d.status.lower()}", status.HTTP_409_CONFLICT)
    reason = (reason or "").strip()
    if not reason:
        raise _bad("Give the reason for waiving it")
    await db.execute(text("""
        UPDATE field_defects SET status = 'WAIVED', waive_reason = :r, waived_by = :by, waived_at = clock_timestamp() WHERE id = :i
    """), {"r": reason, "by": getattr(caller, "id", None), "i": d.id})
    await audit.summary(db, tid, design.id, "defect_waived", caller, None, {"defect": str(d.id), "reason": reason})
    return {"id": str(d.id), "status": "WAIVED"}


async def open_blocking(db: AsyncSession, dep_id: Any) -> int:
    """Blocking defects that still stop acceptance: open, or fixed but not yet verified (DC-39)."""
    return (await db.execute(text("""
        SELECT count(*) FROM field_defects WHERE deployment_id = :dep AND severity = 'BLOCKING' AND status IN ('OPEN', 'FIXED')
    """), {"dep": dep_id})).scalar_one()


async def overview(db: AsyncSession, tid: Any, dep_id: Any) -> dict[str, Any]:
    """For the Deployment drawer: required inspection kinds, the inspections with their evidence, and the defects."""
    names = """(SELECT coalesce(nullif(trim(sp.first_name || ' ' || sp.last_name), ''), u.username)
                FROM users u LEFT JOIN staff_profiles sp ON sp.user_id = u.id WHERE u.id = {col})"""
    inspections = [dict(r._mapping) for r in (await db.execute(text(f"""
        SELECT i.id::text AS id, i.kind, i.result, i.note, i.inspected_at, {names.format(col='i.inspected_by')} AS inspected_by,
               i.inspected_by::text AS inspected_by_id,
               (SELECT count(*) FROM field_evidence e WHERE e.inspection_id = i.id AND e.status = 'COMPLETE') AS evidence,
               (SELECT coalesce(json_agg(json_build_object('id', e.id::text, 'filename', e.filename, 'size_bytes', e.size_bytes)
                                                ORDER BY e.created_at), '[]'::json)
                        FROM field_evidence e WHERE e.inspection_id = i.id AND e.status = 'COMPLETE') AS files
        FROM field_inspections i WHERE i.deployment_id = :dep ORDER BY i.inspected_at DESC, i.id DESC
    """), {"dep": dep_id})).all()]
    defects = [dict(r._mapping) for r in (await db.execute(text(f"""
        SELECT f.id::text AS id, f.severity, f.status, f.description, f.target_kind,
               coalesce(a.asset_code, c.asset_code, u.asset_code) AS target_code, f.raised_at, {names.format(col='f.raised_by')} AS raised_by,
               f.fix_note, f.fixed_at, {names.format(col='f.fixed_by')} AS fixed_by, f.fixed_by::text AS fixed_by_id,
               f.verified_at, {names.format(col='f.verified_by')} AS verified_by,
               f.waive_reason, f.waived_at, {names.format(col='f.waived_by')} AS waived_by,
               (SELECT count(*) FROM field_evidence e WHERE e.defect_id = f.id AND e.status = 'COMPLETE') AS evidence,
               (SELECT coalesce(json_agg(json_build_object('id', e.id::text, 'filename', e.filename, 'size_bytes', e.size_bytes)
                                                ORDER BY e.created_at), '[]'::json)
                        FROM field_evidence e WHERE e.defect_id = f.id AND e.status = 'COMPLETE') AS files
        FROM field_defects f
        LEFT JOIN net_assets a ON f.target_kind = 'asset' AND a.id = f.target_id
        LEFT JOIN net_cables c ON f.target_kind = 'cable' AND c.id = f.target_id
        LEFT JOIN net_ducts u ON f.target_kind = 'duct' AND u.id = f.target_id
        WHERE f.deployment_id = :dep ORDER BY f.raised_at, f.id
    """), {"dep": dep_id})).all()]
    for row in inspections + defects:
        for k, v in list(row.items()):
            if hasattr(v, "isoformat"):
                row[k] = v.isoformat()
    return {"required": await required_inspections(db, tid), "inspections": inspections, "defects": defects,
            "missing": await missing_inspections(db, tid, dep_id), "open_blocking": await open_blocking(db, dep_id)}
