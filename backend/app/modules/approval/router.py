# ============================================================
# OPSYN APPROVAL ROUTER — app/modules/approval/router.py (Network GIS Phase 9)
#
#   GET    /designs/{id}/approvals            requests, steps, comments, gate   network.view
#   POST   /designs/{id}/submit               submit the design version         design.edit
#   POST   /designs/{id}/boq/submit           submit its BOQ (approved design)  design.edit
#   POST   /designs/{id}/reopen               approved design back to editing   design.edit
#   POST   /approvals/{id}/decide             approve / reject the open step    the step's key
#   POST   /approvals/{id}/withdraw           the submitter takes it back       network.view
#   POST   /approvals/{id}/comments           a review comment (asset / point)  network.view
#   PATCH  /approval-comments/{id}            resolve / reopen a comment        network.view
#   GET    /approvals/{id}/boq-diff           BOQ revision vs the previous one  network.view
#   GET    /approvals/{id}/baseline           the relational BOQ baseline (2.1) network.view
#   GET    /boqs?status=&q=&project_id=       the BOQ Manager list (2.5)        network.view
#   GET    /boqs/{request_id}                 one BOQ: baseline, request, diff  network.view
# Deciding checks the open step's own feature key (design.review,
# design.approve, boq.review, boq.approve) in the service.
# ============================================================

from __future__ import annotations

import re
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies.permissions import check_permission
from app.modules.approval import service
from app.modules.design import service as design_service
from app.modules.design.audit import audited
from app.modules.staff.models import User

router = APIRouter()


class SubmitRequest(BaseModel):
    note: Optional[str] = Field(None, max_length=2000)


class DecideRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT", "approve", "reject"]
    comment: Optional[str] = Field(None, max_length=4000)
    # The step the reviewer was looking at (optimistic check, chunk 1.2); optional for older clients
    step_no: Optional[int] = Field(None, ge=1)


class CommentRequest(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    asset_id: Optional[str] = None
    cable_id: Optional[str] = None
    lng: Optional[float] = Field(None, ge=-180, le=180)
    lat: Optional[float] = Field(None, ge=-90, le=90)


class ResolveRequest(BaseModel):
    resolved: bool = True


@router.get("/designs/{design_id}/approvals")
async def approvals(design_id: str, db: AsyncSession = Depends(get_db),
                    caller: User = Depends(check_permission("network.view"))):
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.list_for_design(db, caller.tenant_id, caller, design)}


@router.post("/designs/{design_id}/submit", status_code=201)
async def submit_design(design_id: str, body: SubmitRequest, db: AsyncSession = Depends(get_db),
                        caller: User = Depends(audited("design.edit"))):
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.submit_design(db, caller.tenant_id, caller, design, body.note)}


@router.post("/designs/{design_id}/boq/submit", status_code=201)
async def submit_boq(design_id: str, body: SubmitRequest, db: AsyncSession = Depends(get_db),
                     caller: User = Depends(audited("design.edit"))):
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.submit_boq(db, caller.tenant_id, caller, design, body.note)}


@router.post("/designs/{design_id}/reopen")
async def reopen(design_id: str, db: AsyncSession = Depends(get_db), caller: User = Depends(audited("design.edit"))):
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.reopen(db, caller.tenant_id, caller, design)}


@router.post("/approvals/{request_id}/decide")
async def decide(request_id: str, body: DecideRequest, db: AsyncSession = Depends(get_db),
                 caller: User = Depends(audited("network.view"))):
    return {"success": True, "data": await service.decide(db, caller.tenant_id, caller, request_id, body.decision, body.comment, body.step_no)}


@router.post("/approvals/{request_id}/withdraw")
async def withdraw(request_id: str, db: AsyncSession = Depends(get_db), caller: User = Depends(audited("network.view"))):
    return {"success": True, "data": await service.withdraw(db, caller.tenant_id, caller, request_id)}


@router.post("/approvals/{request_id}/comments", status_code=201)
async def comment(request_id: str, body: CommentRequest, db: AsyncSession = Depends(get_db),
                  caller: User = Depends(check_permission("network.view"))):
    return {"success": True, "data": await service.add_comment(db, caller.tenant_id, caller, request_id, body.body,
                                                               body.asset_id, body.cable_id, body.lng, body.lat)}


@router.patch("/approval-comments/{comment_id}")
async def resolve(comment_id: str, body: ResolveRequest, db: AsyncSession = Depends(get_db),
                  caller: User = Depends(check_permission("network.view"))):
    return {"success": True, "data": await service.resolve_comment(db, caller.tenant_id, caller, comment_id, body.resolved)}


@router.get("/approvals/{request_id}/boq-diff")
async def boq_diff(request_id: str, db: AsyncSession = Depends(get_db),
                   caller: User = Depends(check_permission("network.view"))):
    return {"success": True, "data": await service.boq_diff(db, caller.tenant_id, request_id)}


@router.get("/boqs")
async def list_boqs(status: str | None = None, q: str | None = None, project_id: str | None = None,
                    db: AsyncSession = Depends(get_db), caller: User = Depends(check_permission("network.view"))):
    """The BOQ Manager list (chunk 2.5)."""
    from app.modules.design import boq_baseline as baseline
    return {"success": True, "data": await baseline.list_baselines(db, caller.tenant_id, status, q, project_id)}


@router.get("/boqs/{request_id}")
async def get_boq(request_id: str, db: AsyncSession = Depends(get_db),
                  caller: User = Depends(check_permission("network.view"))):
    """One BOQ for the BOQ Manager: the baseline (lines, sources, rates), its approval request (steps, trail), the
    design and project, and the changes against the previous revision."""
    from fastapi import HTTPException
    from sqlalchemy import text as sql

    from app.modules.design import boq_baseline as baseline
    r = await service._request(db, caller.tenant_id, request_id)
    base = await baseline.baseline(db, caller.tenant_id, r.id)
    if base is None:
        raise HTTPException(404, "This request has no BOQ baseline")
    d = (await db.execute(sql("""
        SELECT d.id::text AS id, d.name, d.status, p.id::text AS project_id, p.name AS project_name, v.version_no
        FROM designs d JOIN projects p ON p.id = d.project_id
        LEFT JOIN design_versions v ON v.id = CAST(:v AS uuid) WHERE d.id = :d
    """), {"d": r.design_id, "v": base["design_version_id"]})).one()
    return {"success": True, "data": {"baseline": base, "request": await service.request_out(db, r, caller),
                                      "design": dict(d._mapping), "diff": await service.boq_diff(db, caller.tenant_id, str(r.id)),
                                      "chain": await baseline.chain(db, caller.tenant_id, base["id"])}}


@router.get("/boqs/{request_id}/pdf")
async def get_boq_pdf(request_id: str, db: AsyncSession = Depends(get_db),
                      caller: User = Depends(check_permission("network.view"))):
    """Chunk 2.7 (DC-25): the BOQ as a PDF, from its frozen record, with the tenant's name and logo. Deterministic:
    two downloads of one BOQ are byte-identical."""
    from fastapi import HTTPException, Response
    from sqlalchemy import text as sql

    from app.modules.design import boq_baseline as baseline
    from app.modules.design import boq_pdf
    r = await service._request(db, caller.tenant_id, request_id)
    base = await baseline.baseline(db, caller.tenant_id, r.id)
    if base is None:
        raise HTTPException(404, "This request has no BOQ baseline")
    d = (await db.execute(sql("""
        SELECT d.name, p.name AS project_name, v.version_no
        FROM designs d JOIN projects p ON p.id = d.project_id
        LEFT JOIN design_versions v ON v.id = CAST(:v AS uuid) WHERE d.id = :d
    """), {"d": r.design_id, "v": base["design_version_id"]})).one()
    t = (await db.execute(sql("SELECT name, settings->'brand'->>'logo_url' AS logo FROM tenants WHERE id = :t"),
                          {"t": caller.tenant_id})).one()
    req = await service.request_out(db, r, caller)
    pdf = boq_pdf.render({
        "tenant": {"name": t.name, "logo": boq_pdf.logo_bytes(t.logo)},
        "baseline": base, "design": dict(d._mapping),
        "request": {"submitted_by": req.get("submitted_by"), "submitted_at": req.get("submitted_at"), "steps": req.get("steps")},
        "chain": await baseline.chain(db, caller.tenant_id, base["id"]),
    })
    name = re.sub(r"[^A-Za-z0-9._-]", "_", base.get("boq_number") or "boq")
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})


@router.get("/approvals/{request_id}/baseline")
async def boq_baseline(request_id: str, db: AsyncSession = Depends(get_db),
                       caller: User = Depends(check_permission("network.view"))):
    """The relational BOQ baseline of a BOQ request (chunk 2.1): its design version, lines and their source features."""
    from fastapi import HTTPException

    from app.modules.design import boq_baseline as baseline
    r = await service._request(db, caller.tenant_id, request_id)
    data = await baseline.baseline(db, caller.tenant_id, r.id)
    if data is None:
        raise HTTPException(404, "This request has no BOQ baseline")
    return {"success": True, "data": data}
