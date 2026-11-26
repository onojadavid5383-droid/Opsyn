# ============================================================
# OPSYN DEPLOYMENT ROUTER — app/modules/deployment/router.py (Network GIS Phase 10)
#
#   POST   /designs/{id}/deploy                 approved design → construction   deployment.update
#   GET    /designs/{id}/deployment             progress, roll-ups, variance     network.view
#   GET    /designs/{id}/deployment/quantities  per-line reported/verified/accepted  network.view   (chunk 4.1)
#   GET    /designs/{id}/deployment/proposals   suggested packages (DC-40)        network.view   (chunk 4.4)
#   POST   /designs/{id}/deployment/dependencies  a dependency by hand (DC-41)    deployment.update (chunk 4.4)
#   ?package=<id> names one of a design's packages on deployment, quantities, materials, inspections, defects,
#   progress, accept and promote (chunk 4.4); a design with one package never needs it
#   POST   /designs/{id}/deployment/materials   material issued / returned       deployment.update (chunk 4.2)
#   GET    /designs/{id}/deployment/materials   the package's movements          network.view   (chunk 4.2)
#   GET    /designs/{id}/deployment/evidence/{eid}/content  download (U14)   assigned department/people, uploader, admin
#   POST   /designs/{id}/deployment/inspections inspection (DC-38)               deployment.update + verify (4.3)
#   POST   /designs/{id}/deployment/check-evidence  evidence for an inspection / a fix  deployment.update (4.3)
#   POST   /designs/{id}/deployment/defects     raise a defect                    deployment.update (4.3)
#   POST   /designs/{id}/deployment/defects/{did}/fix|verify|waive  (DC-39)       deployment.update (+verify / asbuilt.accept)
#   POST   /designs/{id}/deployment/progress    install / test / verify / fail   deployment.update
#   POST   /designs/{id}/deployment/asbuilt     where it was really installed    asbuilt.capture
#   POST   /designs/{id}/promote                verified → the live network      network.promote
# ============================================================

from __future__ import annotations

from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies.permissions import check_permission
from app.modules.deployment import service
from app.modules.design import service as design_service
from app.modules.design.audit import audited
from app.modules.staff.models import User

router = APIRouter()


class DeployRequest(BaseModel):
    note: Optional[str] = Field(None, max_length=2000)
    # chunk 3.1: what the user was shown as released; a change meanwhile refuses the release (409)
    expected_version_id: Optional[str] = None
    expected_boq_id: Optional[str] = None
    # chunk 4.4 (DC-40, DC-41): the items of this package (none: everything not released yet), its name, and
    # dependencies added by hand
    items: Optional[list["PackageItem"]] = Field(None, max_length=20000)
    label: Optional[str] = Field(None, max_length=120)
    depends_on: Optional[list["ManualDependency"]] = Field(None, max_length=50)


class PackageItem(BaseModel):
    kind: Literal["asset", "cable", "duct", "change"]                 # duct: chunk 5.2
    id: str


class ManualDependency(BaseModel):
    package_id: str = Field(..., max_length=64)
    reason: str = Field(..., max_length=1000)


class DependencyRequest(BaseModel):
    package_id: str = Field(..., max_length=64)
    depends_on_id: str = Field(..., max_length=64)
    reason: str = Field(..., max_length=1000)


DeployRequest.model_rebuild()


class Item(BaseModel):
    kind: Literal["asset", "cable", "duct"]                           # duct: chunk 5.2
    id: str


class ProgressRequest(BaseModel):
    items: list[Item] = Field(min_length=1, max_length=2000)
    action: Literal["install", "test", "verify", "fail"]
    note: Optional[str] = Field(None, max_length=2000)
    # chunk 3.4: an administrator verifying their own installation must say why (recorded)
    override_reason: Optional[str] = Field(None, max_length=1000)


class TestRequest(BaseModel):
    kind: Literal["asset", "cable", "duct"]
    id: str
    test_kind: str = Field(max_length=40)
    result: Literal["PASS", "FAIL"]
    reading: Optional[dict[str, Any]] = None
    note: Optional[str] = Field(None, max_length=2000)


class EvidenceRequest(BaseModel):
    kind: Literal["asset", "cable", "duct"]
    id: str
    filename: str = Field(max_length=200)
    content_type: str = Field(max_length=100)
    size_bytes: int
    sha256: str = Field(min_length=64, max_length=64)
    test_id: Optional[str] = None


class AsBuiltRequest(BaseModel):
    kind: Literal["asset", "cable"]
    id: str
    geometry: dict[str, Any]
    client_op_id: Optional[str] = Field(None, max_length=100)


class SubmissionRequest(BaseModel):
    """chunk 3.2: a field submission -- ASSET_POSITION, CABLE_ROUTE, SUBSTITUTION, CONNECTION or (chunk C.9) DEVICE_ID"""
    kind: Literal["ASSET_POSITION", "CABLE_ROUTE", "SUBSTITUTION", "CONNECTION", "DEVICE_ID"]
    target_id: Optional[str] = None
    payload: dict[str, Any]
    client_op_id: Optional[str] = Field(None, max_length=100)
    note: Optional[str] = Field(None, max_length=2000)


class ReviewRequest(BaseModel):
    note: Optional[str] = Field(None, max_length=2000)


class VariationRequest(BaseModel):
    """chunk 3.3: why, and the cost and schedule impact"""
    reason: str = Field(max_length=2000)
    cost_impact: Optional[str] = Field(None, max_length=30)
    schedule_impact_days: Optional[int] = Field(None, ge=0, le=3650)


@router.post("/designs/{design_id}/deploy", status_code=201)
async def deploy(design_id: str, body: DeployRequest, db: AsyncSession = Depends(get_db),
                 caller: User = Depends(audited("deployment.update"))):
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.deploy(
        db, caller.tenant_id, caller, design, body.note, body.expected_version_id, body.expected_boq_id,
        items=None if body.items is None else [i.model_dump() for i in body.items], label=body.label,
        depends_on=None if body.depends_on is None else [x.model_dump() for x in body.depends_on])}


@router.get("/designs/{design_id}/deployment/proposals")
async def package_proposals(design_id: str, db: AsyncSession = Depends(get_db),
                            caller: User = Depends(check_permission("network.view"))):
    """Chunk 4.4 (DC-40): packages suggested for what is not released yet -- the feeder side, then one per FDT area."""
    from app.modules.deployment import packages
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await packages.propose(db, design.id)}


@router.post("/designs/{design_id}/deployment/dependencies", status_code=201)
async def add_package_dependency(design_id: str, body: DependencyRequest, db: AsyncSession = Depends(get_db),
                                 caller: User = Depends(audited("deployment.update"))):
    """Chunk 4.4 (DC-41): a dependency added by hand, with its reason."""
    from app.modules.deployment import packages
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await packages.add_dependency(db, caller.tenant_id, caller, design, body.package_id,
                                                                    body.depends_on_id, body.reason)}


@router.get("/designs/{design_id}/deployment")
async def deployment(design_id: str, package: Optional[str] = Query(None, max_length=64), db: AsyncSession = Depends(get_db),
                     caller: User = Depends(check_permission("network.view"))):
    """`package` (chunk 4.4) names one of the design's packages; without it see service.open_deployment."""
    from app.modules.deployment import quality
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    data = await service.progress(db, caller.tenant_id, design, package)
    # U14: whether this person may download evidence (the project's assigned department and people)
    data["can_download_evidence"] = await quality.may_read_evidence(db, caller.tenant_id, caller, design.project_id)
    return {"success": True, "data": data}


@router.get("/designs/{design_id}/deployment/quantities")
async def quantities(design_id: str, package: Optional[str] = Query(None, max_length=64), db: AsyncSession = Depends(get_db),
                     caller: User = Depends(check_permission("network.view"))):
    """Chunk 4.1: per baseline line, the reported, verified and accepted quantities (deployment/quantities.py)."""
    from app.modules.deployment import quantities as q
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await q.reconcile(db, caller.tenant_id, design, package)}


class MaterialRequest(BaseModel):
    boq_item_id: str = Field(..., max_length=64)
    kind: Literal["ISSUE", "RETURN"]
    quantity: str = Field(..., max_length=32)          # an exact decimal, as a string
    note: Optional[str] = Field(None, max_length=2000)
    client_op_id: Optional[str] = Field(None, max_length=100)


@router.post("/designs/{design_id}/deployment/materials", status_code=201)
async def record_material(design_id: str, body: MaterialRequest, package: Optional[str] = Query(None, max_length=64), db: AsyncSession = Depends(get_db),
                          caller: User = Depends(audited("deployment.update"))):
    """Chunk 4.2 (DC-36): material issued to the package, or returned from it, for one released BOQ line."""
    from app.modules.deployment import materials
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await materials.record(db, caller.tenant_id, caller, design, body.boq_item_id,
                                                            body.kind, body.quantity, body.note, body.client_op_id,
                                                            package)}


@router.get("/designs/{design_id}/deployment/materials")
async def list_materials(design_id: str, package: Optional[str] = Query(None, max_length=64), db: AsyncSession = Depends(get_db),
                         caller: User = Depends(check_permission("network.view"))):
    from app.modules.deployment import materials
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await materials.listing(db, caller.tenant_id, design, package)}


class InspectionRequest(BaseModel):
    kind: str = Field("FINAL", max_length=40)
    result: Literal["PASS", "FAIL"]
    note: Optional[str] = Field(None, max_length=2000)


class CheckEvidenceRequest(BaseModel):
    filename: str = Field(..., max_length=200)
    content_type: str = Field(..., max_length=100)
    size_bytes: int
    sha256: str = Field(..., max_length=64)
    inspection_id: Optional[str] = None
    defect_id: Optional[str] = None


class DefectRequest(BaseModel):
    severity: Literal["BLOCKING", "MINOR"]
    description: str = Field(..., max_length=4000)
    target_kind: Optional[Literal["package", "asset", "cable", "duct"]] = None      # duct: chunk 5.2
    target_id: Optional[str] = None


class DefectNote(BaseModel):
    note: Optional[str] = Field(None, max_length=4000)


@router.post("/designs/{design_id}/deployment/inspections", status_code=201)
async def record_inspection(design_id: str, body: InspectionRequest, package: Optional[str] = Query(None, max_length=64), db: AsyncSession = Depends(get_db),
                            caller: User = Depends(audited("deployment.update"))):
    """Chunk 4.3 (DC-38): an inspection of the package; recording it also needs deployment.verify."""
    from app.modules.deployment import inspections
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await inspections.record_inspection(db, caller.tenant_id, caller, design, body.kind,
                                                                          body.result, body.note, package)}


@router.post("/designs/{design_id}/deployment/check-evidence", status_code=201)
async def declare_check_evidence(design_id: str, body: CheckEvidenceRequest, db: AsyncSession = Depends(get_db),
                                 caller: User = Depends(audited("deployment.update"))):
    """Step 1 of evidence for an inspection or a defect fix; step 2 is PUT .../deployment/evidence/{id}/content."""
    from app.modules.deployment import inspections
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await inspections.declare_evidence(
        db, caller.tenant_id, caller, design, body.filename, body.content_type, body.size_bytes, body.sha256,
        body.inspection_id, body.defect_id)}


@router.post("/designs/{design_id}/deployment/defects", status_code=201)
async def raise_defect(design_id: str, body: DefectRequest, package: Optional[str] = Query(None, max_length=64), db: AsyncSession = Depends(get_db),
                       caller: User = Depends(audited("deployment.update"))):
    from app.modules.deployment import inspections
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await inspections.raise_defect(db, caller.tenant_id, caller, design, body.severity,
                                                                     body.description, body.target_kind, body.target_id,
                                                                     package)}


@router.post("/designs/{design_id}/deployment/defects/{defect_id}/{action}")
async def defect_action(design_id: str, defect_id: str, action: Literal["fix", "verify", "waive"], body: DefectNote,
                        db: AsyncSession = Depends(get_db), caller: User = Depends(audited("deployment.update"))):
    """fix (note; complete evidence attached first), verify (not by the fixer; deployment.verify), waive (reason;
    asbuilt.accept) -- DC-39."""
    from app.modules.deployment import inspections
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    t = caller.tenant_id
    if action == "fix":
        out = await inspections.fix_defect(db, t, caller, design, defect_id, body.note or "")
    elif action == "verify":
        out = await inspections.verify_defect(db, t, caller, design, defect_id)
    else:
        out = await inspections.waive_defect(db, t, caller, design, defect_id, body.note or "")
    return {"success": True, "data": out}


@router.post("/designs/{design_id}/deployment/progress")
async def advance(design_id: str, body: ProgressRequest, package: Optional[str] = Query(None, max_length=64), db: AsyncSession = Depends(get_db),
                  caller: User = Depends(audited("deployment.update"))):
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    items = [i.model_dump() for i in body.items]
    return {"success": True, "data": await service.advance(db, caller.tenant_id, caller, design, items, body.action, body.note, body.override_reason, package)}


@router.post("/designs/{design_id}/deployment/asbuilt")
async def asbuilt(design_id: str, body: AsBuiltRequest, db: AsyncSession = Depends(get_db),
                  caller: User = Depends(audited("asbuilt.capture"))):
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.capture_asbuilt(db, caller.tenant_id, caller, design, body.kind, body.id,
                                                                    body.geometry, body.client_op_id)}


# ── Field submissions (chunk 3.2): recorded, then reviewed; nothing changes before acceptance ──

@router.post("/designs/{design_id}/deployment/submissions", status_code=201)
async def submit(design_id: str, body: SubmissionRequest, db: AsyncSession = Depends(get_db),
                 caller: User = Depends(audited("asbuilt.capture"))):
    from app.modules.deployment import submissions
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await submissions.submit(db, caller.tenant_id, caller, design, body.kind, body.target_id,
                                                               body.payload, body.client_op_id, body.note)}


@router.get("/designs/{design_id}/deployment/submissions")
async def list_submissions(design_id: str, db: AsyncSession = Depends(get_db),
                           caller: User = Depends(check_permission("network.view"))):
    from app.modules.deployment import submissions
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await submissions.listing(db, design)}


@router.post("/designs/{design_id}/deployment/submissions/{submission_id}/accept")
async def accept_submission(design_id: str, submission_id: str, body: ReviewRequest, db: AsyncSession = Depends(get_db),
                            caller: User = Depends(audited("deployment.update"))):
    from app.modules.deployment import submissions
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await submissions.accept(db, caller.tenant_id, caller, design, submission_id, body.note)}


@router.post("/designs/{design_id}/deployment/submissions/{submission_id}/variation", status_code=201)
async def raise_variation(design_id: str, submission_id: str, body: VariationRequest, db: AsyncSession = Depends(get_db),
                          caller: User = Depends(audited("asbuilt.capture"))):
    from app.modules.deployment import submissions
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await submissions.raise_variation(db, caller.tenant_id, caller, design, submission_id,
                                                                        body.reason, body.cost_impact, body.schedule_impact_days)}


@router.post("/designs/{design_id}/deployment/submissions/{submission_id}/reject")
async def reject_submission(design_id: str, submission_id: str, body: ReviewRequest, db: AsyncSession = Depends(get_db),
                            caller: User = Depends(audited("deployment.update"))):
    from app.modules.deployment import submissions
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await submissions.reject(db, caller.tenant_id, caller, design, submission_id, body.note)}


# ── As-built capture review (field collection phase 5; /move and /reroute register before /{action}): asbuilt.review; never one's own capture ──

class CaptureMoveRequest(BaseModel):
    geometry: dict[str, Any]
    reason: str = Field(min_length=1, max_length=1000)


class RerouteRequest(BaseModel):
    approved: bool


@router.get("/designs/{design_id}/deployment/captures")
async def capture_queue(design_id: str, package: Optional[str] = Query(None, max_length=64), db: AsyncSession = Depends(get_db),
                        caller: User = Depends(check_permission("network.view"))):
    from app.modules.deployment import capture_review
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await capture_review.queue(db, caller.tenant_id, design, package)}


@router.get("/designs/{design_id}/deployment/captures/{submission_id}/placement")
async def capture_placement(design_id: str, submission_id: str, db: AsyncSession = Depends(get_db),
                            caller: User = Depends(check_permission("network.view"))):
    """Phase 6: where an added box would go in its wing, and what it would flag (nothing is changed)."""
    from app.modules.deployment import capture_review
    from app.modules.design import asbuilt_chain
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    capture = await capture_review._capture(db, design, submission_id)
    if capture.payload.get("status") != "ADDED":
        return {"success": True, "data": None}
    return {"success": True, "data": await asbuilt_chain.plan(db, design, capture)}


@router.post("/designs/{design_id}/deployment/captures/{submission_id}/move")
async def capture_move(design_id: str, submission_id: str, body: CaptureMoveRequest, db: AsyncSession = Depends(get_db),
                       caller: User = Depends(audited("asbuilt.review"))):
    from app.modules.deployment import capture_review
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await capture_review.move(db, caller.tenant_id, caller, design, submission_id,
                                                                body.geometry, body.reason)}


@router.post("/designs/{design_id}/deployment/captures/{submission_id}/reroute")
async def capture_reroute(design_id: str, submission_id: str, body: RerouteRequest, db: AsyncSession = Depends(get_db),
                          caller: User = Depends(audited("asbuilt.review"))):
    from app.modules.deployment import capture_review
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await capture_review.reroute(db, caller.tenant_id, caller, design, submission_id,
                                                                   body.approved)}


@router.post("/designs/{design_id}/deployment/captures/{submission_id}/{action}")
async def capture_decide(design_id: str, submission_id: str, action: Literal["accept", "reject", "pick"], body: ReviewRequest,
                         db: AsyncSession = Depends(get_db), caller: User = Depends(audited("asbuilt.review"))):
    from app.modules.deployment import capture_review
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    method = {"accept": capture_review.accept, "reject": capture_review.reject, "pick": capture_review.pick}[action]
    return {"success": True, "data": await method(db, caller.tenant_id, caller, design, submission_id, body.note)}


# ── As-built approval (field collection phase 7): submit, then decide through the approval routes; revoke ──

class RevokeRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


@router.get("/designs/{design_id}/deployment/asbuilt-approvals")
async def asbuilt_approvals(design_id: str, package: Optional[str] = Query(None, max_length=64),
                            db: AsyncSession = Depends(get_db), caller: User = Depends(check_permission("network.view"))):
    from app.modules.deployment import asbuilt_approval
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    dep = await service.open_deployment(db, design.id, package)
    return {"success": True, "data": [] if dep is None else await asbuilt_approval.history(db, design, dep.id)}


@router.post("/designs/{design_id}/deployment/asbuilt-approvals", status_code=201)
async def asbuilt_submit(design_id: str, body: ReviewRequest, package: Optional[str] = Query(None, max_length=64),
                         db: AsyncSession = Depends(get_db), caller: User = Depends(audited("asbuilt.review"))):
    from app.modules.deployment import asbuilt_approval
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await asbuilt_approval.submit(db, caller.tenant_id, caller, design, package, body.note)}


@router.post("/designs/{design_id}/deployment/asbuilt-approvals/{request_id}/revoke")
async def asbuilt_revoke(design_id: str, request_id: str, body: RevokeRequest, db: AsyncSession = Depends(get_db),
                         caller: User = Depends(audited("asbuilt.revoke"))):
    from app.modules.deployment import asbuilt_approval
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await asbuilt_approval.revoke(db, caller.tenant_id, caller, design, request_id, body.reason)}


@router.get("/designs/{design_id}/deployment/asbuilt-boq")
async def asbuilt_boq_comparison(design_id: str, package: Optional[str] = Query(None, max_length=64),
                                 db: AsyncSession = Depends(get_db), caller: User = Depends(check_permission("network.view"))):
    """Phase 8: the package's proposed / as-built / difference, per line, per street and per changed cable."""
    from app.modules.design import asbuilt_boq
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    dep = await service.open_deployment(db, design.id, package)
    if dep is None:
        return {"success": True, "data": None}
    return {"success": True, "data": await asbuilt_boq.for_package(db, caller.tenant_id, design, dep.id)}


@router.post("/designs/{design_id}/deployment/asbuilt-boq", status_code=201)
async def asbuilt_boq_resubmit(design_id: str, body: ReviewRequest, package: Optional[str] = Query(None, max_length=64),
                               db: AsyncSession = Depends(get_db), caller: User = Depends(audited("asbuilt.review"))):
    from app.modules.deployment import asbuilt_approval
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await asbuilt_approval.resubmit_boq(db, caller.tenant_id, caller, design, package, body.note)}


@router.post("/designs/{design_id}/promote")
async def promote(design_id: str, package: Optional[str] = Query(None, max_length=64), db: AsyncSession = Depends(get_db),
                  caller: User = Depends(audited("network.promote"))):
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.promote(db, caller.tenant_id, caller, design, package)}



# ── Tests and evidence (chunk 3.4) ──

@router.post("/designs/{design_id}/deployment/tests", status_code=201)
async def record_test(design_id: str, body: TestRequest, db: AsyncSession = Depends(get_db),
                      caller: User = Depends(audited("deployment.update"))):
    from app.modules.deployment import quality
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await quality.record_test(db, caller.tenant_id, caller, design, body.kind, body.id,
                                                                body.test_kind, body.result, body.reading, body.note)}


@router.post("/designs/{design_id}/deployment/evidence", status_code=201)
async def declare_evidence(design_id: str, body: EvidenceRequest, db: AsyncSession = Depends(get_db),
                           caller: User = Depends(audited("deployment.update"))):
    from app.modules.deployment import quality
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await quality.declare_evidence(db, caller.tenant_id, caller, design, body.kind, body.id,
                                                                     body.filename, body.content_type, body.size_bytes,
                                                                     body.sha256, body.test_id)}


@router.get("/designs/{design_id}/deployment/evidence/{evidence_id}/content")
async def download_evidence(design_id: str, evidence_id: str, db: AsyncSession = Depends(get_db),
                            caller: User = Depends(check_permission("network.view"))):
    """U14: download one complete evidence file. Allowed for the project's assigned department and people, the
    uploader and administrators (quality.may_read_evidence); always sent as an attachment, never rendered inline."""
    from urllib.parse import quote

    from fastapi import Response

    from app.modules.deployment import quality
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    f = await quality.read_evidence(db, caller.tenant_id, caller, design, evidence_id)
    return Response(content=f["data"], media_type=f["content_type"], headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f['filename'], safe='')}",
        "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@router.put("/designs/{design_id}/deployment/evidence/{evidence_id}/content")
async def upload_evidence(design_id: str, evidence_id: str, request: Request, db: AsyncSession = Depends(get_db),
                          caller: User = Depends(audited("deployment.update"))):
    from app.modules.deployment import quality
    data = await request.body()
    if len(data) > quality.MAX_BYTES:
        from fastapi import HTTPException
        raise HTTPException(413, "The file is too large")
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await quality.upload_evidence(db, caller.tenant_id, design, evidence_id, data)}



# ── As-built acceptance (chunk 3.5) ──

@router.post("/designs/{design_id}/deployment/accept")
async def accept_asbuilt(design_id: str, body: ReviewRequest, package: Optional[str] = Query(None, max_length=64), db: AsyncSession = Depends(get_db),
                         caller: User = Depends(audited("asbuilt.accept"))):
    design = await design_service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.accept_asbuilt(db, caller.tenant_id, caller, design, body.note, package)}
