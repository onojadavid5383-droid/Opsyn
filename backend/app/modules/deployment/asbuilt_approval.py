# ============================================================
# OPSYN DEPLOYMENT AS-BUILT APPROVAL — app/modules/deployment/asbuilt_approval.py
# Field collection & as-built capture, phase 7 (spec: "Approval", "Revocation", "As-built output").
#
#   submit()      the reviewer submits a package's as-built design for approval (asbuilt.review), once every box of the
#                 package has a reviewed capture and every accepted added box can be placed. An approval request
#                 (ASBUILT_DESIGN, its subject the package) waits for asbuilt.approve_design; the reviewer may also
#                 approve it (decision D1).
#   on_design_approved()   (approval.decide, last step approved) in one transaction:
#                 1. added boxes are placed in their wings (design/asbuilt_chain); they and their new cables are
#                    VERIFIED, the accepted capture their evidence (decision 2026-11-25)
#                 2. captured points become the geometry: INSTALLED / ADJUSTED boxes move to their staged point
#                 3. cables are rerouted (design/recalc.reroute) at ADJUSTED boxes and where a reviewer approved one;
#                    other cables stay as designed. Lengths come from the new lines.
#                 4. the package is accepted as built (deployment.accept_asbuilt, capture flow): built items still need
#                    their tests, evidence and inspections; NOT_INSTALLED items and their cables are left out; revision B
#                    is frozen (revision A untouched) and the as-built BOQ waits for asbuilt.approve_boq.
#                 Points are then locked: the package is no longer in construction.
#   revoke()      an approval, with a reason (asbuilt.revoke). Revoking the design also revokes its BOQ approval and
#                 sends the package back to review (in construction again); revoking only the BOQ leaves the design
#                 approved. The revoked request stays, with who, when and why.
#   resubmit_boq()  after a BOQ-only revocation, the as-built BOQ again (asbuilt.review).
# ============================================================

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design.models import Design

BOX_TYPES = ("FDT", "FAT", "CLOSURE", "POLE", "HANDHOLE")


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


async def _may(db: AsyncSession, caller: Any, feature: str, what: str) -> None:
    from app.modules.approval.service import can
    if not await can(db, caller, feature):
        raise _bad(f"{what} needs the '{feature}' permission", status.HTTP_403_FORBIDDEN)


async def blockers(db: AsyncSession, design: Design, dep: Any) -> list[str]:
    """What stops a package's as-built design from going to approval (the acceptance checks come on approval)."""
    from app.modules.design import asbuilt_chain
    out = []
    waiting = (await db.execute(text("""
        SELECT count(*) FROM field_submissions WHERE deployment_id = :p AND kind = 'ASBUILT_CAPTURE' AND status = 'SUBMITTED'
    """), {"p": dep.id})).scalar_one()
    if waiting:
        out.append(f"{waiting} captures await review")
    missing = (await db.execute(text("""
        SELECT coalesce(proposed_code, asset_code) FROM net_assets
        WHERE design_id = :d AND deployment_id = :p AND deleted_at IS NULL AND asset_type = ANY(:t) AND capture_status IS NULL
        ORDER BY 1
    """), {"d": design.id, "p": dep.id, "t": list(BOX_TYPES)})).scalars().all()
    if missing:
        out.append(f"{len(missing)} items have no accepted capture: {', '.join(missing[:8])}{' …' if len(missing) > 8 else ''}")
    for capture in await asbuilt_chain.pending(db, design, dep.id):
        planned = await asbuilt_chain.plan(db, design, capture)
        if not planned["applicable"]:
            out.append(f"added {capture.payload.get('new_type')} {capture.payload.get('field_id')} can't be placed: "
                       + "; ".join(f["message"] for f in planned["flags"]) + " -- reject it or correct its wing")
    return out


async def _package(db: AsyncSession, design: Design, package_id: Any) -> Any:
    from app.modules.deployment import service as deployment
    return await deployment.open_deployment(db, design.id, package_id)


async def submit(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, package_id: Any,
                 note: str | None = None) -> dict[str, Any]:
    from app.modules.approval import service as approval
    await _may(db, caller, "asbuilt.review", "Submitting an as-built design")
    await db.execute(text("SELECT id FROM designs WHERE id = :d FOR UPDATE"), {"d": design.id})
    dep = await _package(db, design, package_id)
    if dep is None or dep.status != "IN_PROGRESS":
        raise _bad("Only a package in construction is submitted for as-built approval", status.HTTP_409_CONFLICT)
    open_one = (await db.execute(text("""
        SELECT 1 FROM approval_requests WHERE design_id = :d AND subject_type = 'ASBUILT_DESIGN' AND subject_id = :p
          AND status = 'PENDING'
    """), {"d": design.id, "p": dep.id})).first()
    if open_one:
        raise _bad(f"{dep.package_number}'s as-built design is already waiting for approval", status.HTTP_409_CONFLICT)
    stop = await blockers(db, design, dep)
    if stop:
        raise _bad("Not ready for approval: " + "; ".join(stop), status.HTTP_409_CONFLICT)
    revision = (await db.execute(text("""
        SELECT coalesce(max(revision), 0) + 1 FROM approval_requests WHERE subject_type = 'ASBUILT_DESIGN' AND subject_id = :p
    """), {"p": dep.id})).scalar_one()
    counts = dict((await db.execute(text("""
        SELECT capture_status, count(*) FROM net_assets WHERE design_id = :d AND deployment_id = :p AND deleted_at IS NULL
          AND capture_status IS NOT NULL GROUP BY 1
    """), {"d": design.id, "p": dep.id})).all())
    req = await approval._create(db, tid, caller, design, "ASBUILT_DESIGN", dep.id, revision, note,
                                 {"deployment_id": str(dep.id), "package_number": dep.package_number, "captures": counts},
                                 approval.ASBUILT_DESIGN_STEPS)
    await approval._notify(db, tid, await approval.holders(db, tid, "asbuilt.approve_design"),
                           f"As-built design to approve: {dep.package_number}",
                           f"{design.name}: {dep.package_number}'s as-built design waits for approval.", design, caller)
    return await approval.request_out(db, req, caller)


async def on_design_approved(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, request: Any) -> None:
    from app.modules.deployment import service as deployment
    from app.modules.design import asbuilt_chain, recalc
    from app.modules.design.operations import Tracker
    dep = await _package(db, design, request.subject_id)
    if dep is None or dep.status != "IN_PROGRESS":
        raise _bad("This package is no longer in construction", status.HTTP_409_CONFLICT)
    stop = await blockers(db, design, dep)
    if stop:
        raise _bad("Not ready to approve: " + "; ".join(stop), status.HTTP_409_CONFLICT)
    # 1. added boxes, verified by their accepted capture
    placed = await asbuilt_chain.apply_package(db, design, dep.id, caller)
    made = [p["placed"] for p in placed if p.get("placed") and not p.get("reused")]
    assets = [uuid.UUID(m["asset_id"]) for m in made]
    cables = [uuid.UUID(c["id"]) for m in made for c in m["cables"]]
    for table, ids in (("net_assets", assets), ("net_cables", cables)):
        if ids:
            await db.execute(text(f"""
                UPDATE {table} SET lifecycle_status = 'VERIFIED', updated_at = now(),
                       attributes = attributes || jsonb_build_object('verified_by_capture', true)
                WHERE id = ANY(:ids)
            """), {"ids": ids})
    # 2. captured (or reviewer-moved) points become the geometry
    moved = list((await db.execute(text("""
        UPDATE net_assets SET geom = asbuilt_geom, updated_at = now()
        WHERE design_id = :d AND deployment_id = :p AND deleted_at IS NULL AND asbuilt_geom IS NOT NULL
          AND capture_status IN ('INSTALLED', 'ADJUSTED', 'ADDED') AND NOT ST_Equals(geom, asbuilt_geom)
        RETURNING id, capture_status
    """), {"d": design.id, "p": dep.id})).all())
    # 3. reroute at ADJUSTED boxes and where the reviewer approved one
    approved = set((await db.execute(text("""
        SELECT target_id FROM field_submissions WHERE deployment_id = :p AND kind = 'ASBUILT_CAPTURE'
          AND status = 'ACCEPTED' AND reroute_approved
    """), {"p": dep.id})).scalars())
    reroute_ids = [r.id for r in moved if r.capture_status in ("ADJUSTED", "ADDED") or r.id in approved]
    rerouted = await recalc.reroute(db, design, Tracker(db), reroute_ids) if reroute_ids else []
    await db.execute(text("""
        UPDATE approval_requests SET payload = payload || CAST(:p AS jsonb) WHERE id = :r
    """), {"r": request.id, "p": json.dumps({"applied": {"moved": len(moved), "placed": [m["asset_id"] for m in made],
                                                          "rerouted": rerouted}}, default=str)})
    # 4. accepted as built: revision B, the as-built BOQ for its own approval
    await deployment.accept_asbuilt(db, tid, caller, design, request.note, dep.id, capture_flow=True)


async def revoke(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, request_id: Any,
                 reason: str | None) -> dict[str, Any]:
    from app.modules.approval import service as approval
    from app.modules.design import audit, boq_baseline
    await _may(db, caller, "asbuilt.revoke", "Revoking an as-built approval")
    why = (reason or "").strip()
    if not why:
        raise _bad("Say why the approval is revoked")
    await db.execute(text("SELECT id FROM designs WHERE id = :d FOR UPDATE"), {"d": design.id})
    try:
        rid = uuid.UUID(str(request_id))
    except (ValueError, TypeError):
        raise _bad("Approval not found", status.HTTP_404_NOT_FOUND) from None
    r = (await db.execute(text("SELECT * FROM approval_requests WHERE id = :r AND design_id = :d FOR UPDATE"),
                          {"r": rid, "d": design.id})).first()
    as_built_boq = r is not None and r.subject_type == "BOQ" and (r.payload or {}).get("as_built")
    if r is None or not (r.subject_type == "ASBUILT_DESIGN" or as_built_boq):
        raise _bad("As-built approval not found", status.HTTP_404_NOT_FOUND)
    if r.status != "APPROVED":
        raise _bad(f"Only an approval is revoked; this one is {r.status.lower()}", status.HTTP_409_CONFLICT)
    dep_id = r.subject_id if r.subject_type == "ASBUILT_DESIGN" else uuid.UUID(r.payload["deployment_id"])
    dep = (await db.execute(text("SELECT id, status, package_number FROM deployments WHERE id = :p FOR UPDATE"),
                            {"p": dep_id})).one()
    if dep.status == "PROMOTED":
        raise _bad(f"{dep.package_number} is handed over to the live network: its approvals stand", status.HTTP_409_CONFLICT)
    revoked = [r.id]
    if r.subject_type == "ASBUILT_DESIGN":
        # its BOQ goes with it: approved or still waiting
        boqs = (await db.execute(text("""
            SELECT id, status FROM approval_requests WHERE design_id = :d AND subject_type = 'BOQ'
              AND payload->>'as_built' = 'true' AND payload->>'deployment_id' = :p AND status IN ('APPROVED', 'PENDING')
            FOR UPDATE
        """), {"d": design.id, "p": str(dep.id)})).all()
        for b in boqs:
            if b.status == "PENDING":
                await db.execute(text("UPDATE approval_steps SET status = 'CANCELLED' WHERE request_id = :r "
                                      "AND status IN ('WAITING', 'PENDING')"), {"r": b.id})
            revoked.append(b.id)
        await db.execute(text("""
            UPDATE deployments SET status = 'IN_PROGRESS', asbuilt_version_id = NULL, accepted_by = NULL, accepted_at = NULL
            WHERE id = :p
        """), {"p": dep.id})
    for x in revoked:
        await db.execute(text("""
            UPDATE approval_requests SET status = 'REVOKED', revoked_by = :by, revoked_at = clock_timestamp(),
                   revoke_reason = :why WHERE id = :r
        """), {"r": x, "by": caller.id, "why": why[:2000] if x == r.id else f"With the as-built design: {why[:1900]}"})
        await boq_baseline.set_status(db, x, "REVOKED", caller.id)
    await audit.summary(db, tid, design.id, "asbuilt_approval_revoked", caller, None,
                        {"package": dep.package_number, "requests": [str(x) for x in revoked], "reason": why[:2000]})
    await approval._notify(db, tid, await approval.holders(db, tid, "asbuilt.review"),
                           f"As-built approval revoked: {dep.package_number}",
                           f"{design.name}: {why[:500]}", design, caller)
    return {"package_id": str(dep.id), "package_status": "IN_PROGRESS" if r.subject_type == "ASBUILT_DESIGN" else dep.status,
            "revoked": [str(x) for x in revoked]}


async def resubmit_boq(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, package_id: Any,
                       note: str | None = None) -> dict[str, Any]:
    from app.modules.approval import service as approval
    await _may(db, caller, "asbuilt.review", "Submitting an as-built BOQ")
    dep = await _package(db, design, package_id)
    if dep is None or dep.status != "ACCEPTED":
        raise _bad("The as-built BOQ follows an approved as-built design", status.HTTP_409_CONFLICT)
    live = (await db.execute(text("""
        SELECT 1 FROM approval_requests WHERE design_id = :d AND subject_type = 'BOQ' AND payload->>'as_built' = 'true'
          AND payload->>'deployment_id' = :p AND status IN ('PENDING', 'APPROVED')
    """), {"d": design.id, "p": str(dep.id)})).first()
    if live:
        raise _bad(f"{dep.package_number} already has an as-built BOQ waiting or approved", status.HTTP_409_CONFLICT)
    return await approval.submit_asbuilt_boq(db, tid, caller, design, dep, note, steps=approval.ASBUILT_BOQ_STEPS)


async def history(db: AsyncSession, design: Design, package_id: Any) -> list[dict[str, Any]]:
    """The package's as-built design and BOQ approvals, revoked ones included, newest first."""
    rows = (await db.execute(text("""
        SELECT r.id, r.subject_type, r.revision, r.status, r.submitted_at, r.decided_at, r.revoked_at, r.revoke_reason,
               r.payload, s.username AS submitted_by, v.username AS revoked_by
        FROM approval_requests r LEFT JOIN users s ON s.id = r.submitted_by LEFT JOIN users v ON v.id = r.revoked_by
        WHERE r.design_id = :d AND ((r.subject_type = 'ASBUILT_DESIGN' AND r.subject_id = :p)
           OR (r.subject_type = 'BOQ' AND r.payload->>'as_built' = 'true' AND r.payload->>'deployment_id' = CAST(:p AS text)))
        ORDER BY r.submitted_at DESC
    """), {"d": design.id, "p": package_id})).all()
    return [{"id": str(x.id), "kind": "design" if x.subject_type == "ASBUILT_DESIGN" else "boq", "revision": x.revision,
             "status": x.status, "submitted_by": x.submitted_by, "submitted_at": x.submitted_at.isoformat(),
             "decided_at": x.decided_at.isoformat() if x.decided_at else None,
             "revoked_at": x.revoked_at.isoformat() if x.revoked_at else None, "revoke_reason": x.revoke_reason,
             "revoked_by": x.revoked_by, "applied": (x.payload or {}).get("applied")} for x in rows]
