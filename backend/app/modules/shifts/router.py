# ============================================================
# OPSYN SHIFTS ROUTER — app/modules/shifts/router.py
# NOC shift scheduling: shifts, assignments, swap requests
# ============================================================

from __future__ import annotations

import datetime
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies.auth import get_current_user, require_role
from app.modules.staff.models import User
from app.modules.shifts.models import (
    Shift,
    ShiftAssignment,
    ShiftHandoverComment,
    ShiftReassignmentRequest,
    ShiftSwapRequest,
)

router = APIRouter()


# ── Schemas ───────────────────────────────────────────────────

class ShiftCreate(BaseModel):
    name:       str
    shift_type: str = "day"
    start_time: str
    end_time:   str
    color:      str = "#06b6d4"


class AssignmentCreate(BaseModel):
    shift_id: uuid.UUID
    user_id:  uuid.UUID
    date:     str
    notes:    Optional[str] = None


class AssignmentStatusUpdate(BaseModel):
    status: str


class HandoverCommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class SwapRequestCreate(BaseModel):
    from_assignment_id: uuid.UUID
    to_user_id:         uuid.UUID
    reason:             Optional[str] = None


class SwapRequestRespond(BaseModel):
    status: str  # "approved" | "rejected"


class ReassignmentRequestCreate(BaseModel):
    reason: str = Field(min_length=1, max_length=3000)


class ReassignmentDecision(BaseModel):
    status: str
    review_reason: str = Field(min_length=1, max_length=3000)
    new_assignee_id: Optional[uuid.UUID] = None


# ── Serialisers ───────────────────────────────────────────────

def _shift(s: Shift) -> dict:
    return {
        "id":         str(s.id),
        "name":       s.name,
        "shift_type": s.shift_type,
        "start_time": s.start_time.strftime("%H:%M") if s.start_time else None,
        "end_time":   s.end_time.strftime("%H:%M")   if s.end_time   else None,
        "color":      s.color,
        "created_at": s.created_at.isoformat()       if s.created_at else None,
    }


def _parse_shift_time(value: str) -> datetime.time:
    """Accept API time values from HTML time controls and human-entered forms."""
    try:
        return datetime.time.fromisoformat(value.strip())
    except ValueError:
        for time_format in ("%H:%M", "%H:%M:%S", "%I:%M %p"):
            try:
                return datetime.datetime.strptime(value.strip(), time_format).time()
            except ValueError:
                continue
    raise ValueError("unsupported time format")


def _assignment(a: ShiftAssignment) -> dict:
    return {
        "id":         str(a.id),
        "shift_id":   str(a.shift_id),
        "user_id":    str(a.user_id),
        "date":       a.date.isoformat() if a.date else None,
        "status":     a.status,
        "notes":      a.notes,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def _swap(r: ShiftSwapRequest) -> dict:
    return {
        "id":                 str(r.id),
        "from_assignment_id": str(r.from_assignment_id),
        "to_user_id":         str(r.to_user_id),
        "reason":             r.reason,
        "status":             r.status,
        "responded_by":       str(r.responded_by) if r.responded_by else None,
        "responded_at":       r.responded_at.isoformat() if r.responded_at else None,
        "created_at":         r.created_at.isoformat() if r.created_at else None,
    }


def _user_name(user: User) -> str:
    return user.staff_profile.full_name if user.staff_profile else user.email


def _reassignment_request(request: ShiftReassignmentRequest, assignment: ShiftAssignment, shift: Shift, requester: User) -> dict:
    return {
        "id": str(request.id),
        "assignment_id": str(assignment.id),
        "requester_id": str(request.requester_id),
        "requester_name": _user_name(requester),
        "requester_email": requester.email,
        "current_assignee_id": str(assignment.user_id),
        "reason": request.reason,
        "status": request.status,
        "review_reason": request.review_reason,
        "new_assignee_id": str(request.new_assignee_id) if request.new_assignee_id else None,
        "shift_name": shift.name,
        "shift_color": shift.color,
        "date": assignment.date.isoformat() if assignment.date else None,
        "start_time": shift.start_time.strftime("%H:%M") if shift.start_time else None,
        "end_time": shift.end_time.strftime("%H:%M") if shift.end_time else None,
        "created_at": request.created_at.isoformat() if request.created_at else None,
        "reviewed_at": request.reviewed_at.isoformat() if request.reviewed_at else None,
    }


# ── Shift templates ───────────────────────────────────────────

@router.get("/shifts")
async def list_shifts(db: AsyncSession = Depends(get_db), caller: User = Depends(get_current_user)):
    rows = (await db.execute(
        select(Shift).where(Shift.tenant_id == caller.tenant_id).order_by(Shift.name)
    )).scalars().all()
    return {"success": True, "data": [_shift(s) for s in rows]}


@router.post("/shifts", status_code=201)
async def create_shift(
    payload: ShiftCreate,
    db:      AsyncSession = Depends(get_db),
    caller:  User         = Depends(require_role(3)),
):
    try:
        st = _parse_shift_time(payload.start_time)
        et = _parse_shift_time(payload.end_time)
    except ValueError:
        raise HTTPException(400, "Start and end times must use HH:MM, HH:MM:SS, or a 12-hour time such as 8:00 AM.")
    s = Shift(
        tenant_id  = caller.tenant_id,
        name       = payload.name,
        shift_type = payload.shift_type,
        start_time = st,
        end_time   = et,
        color      = payload.color,
        created_by = caller.id,
    )
    db.add(s); await db.flush(); await db.commit()
    return {"success": True, "data": _shift(s)}


@router.delete("/shifts/{sid}", status_code=204)
async def delete_shift(
    sid: uuid.UUID = Path(...),
    db:  AsyncSession = Depends(get_db),
    caller: User = Depends(require_role(3)),
):
    s = (await db.execute(select(Shift).where(Shift.id == sid, Shift.tenant_id == caller.tenant_id))).scalar_one_or_none()
    if not s: raise HTTPException(404, "Shift not found.")
    assigned = (await db.execute(
        select(ShiftAssignment.id).where(
            ShiftAssignment.tenant_id == caller.tenant_id,
            ShiftAssignment.shift_id == sid,
        ).limit(1)
    )).scalar_one_or_none()
    if assigned:
        raise HTTPException(409, "This shift template has assignments. Cancel or remove those assignments before deleting it.")
    await db.delete(s); await db.commit()


# ── Weekly schedule ───────────────────────────────────────────

@router.get("/shifts/weekly")
async def get_weekly_schedule(
    week_start: str  = Query(..., description="ISO date YYYY-MM-DD for Monday of the week"),
    db:         AsyncSession = Depends(get_db),
    caller:     User         = Depends(get_current_user),
):
    try:
        start = datetime.date.fromisoformat(week_start)
    except ValueError:
        raise HTTPException(400, "week_start must be YYYY-MM-DD")
    end = start + datetime.timedelta(days=6)

    assignments = (await db.execute(
        select(ShiftAssignment).where(
            ShiftAssignment.tenant_id == caller.tenant_id,
            ShiftAssignment.date >= start,
            ShiftAssignment.date <= end,
        ).order_by(ShiftAssignment.date, ShiftAssignment.user_id)
    )).scalars().all()

    # Enrich with shift + user info
    shift_ids = {a.shift_id for a in assignments}
    user_ids  = {a.user_id  for a in assignments}

    shifts_map: dict = {}
    if shift_ids:
        for s in (await db.execute(select(Shift).where(Shift.id.in_(shift_ids)))).scalars().all():
            shifts_map[s.id] = _shift(s)

    users_map: dict = {}
    if user_ids:
        from app.modules.staff.models import StaffProfile
        rows = (await db.execute(
            select(User, StaffProfile)
            .join(StaffProfile, StaffProfile.user_id == User.id, isouter=True)
            .where(User.id.in_(user_ids))
        )).all()
        for u, sp in rows:
            users_map[u.id] = {
                "id":         str(u.id),
                "name":       f"{sp.first_name} {sp.last_name}" if sp else u.email,
                "email":      u.email,
                "role_level": getattr(u, "role_level", None),
            }

    result = []
    for a in assignments:
        result.append({
            **_assignment(a),
            "shift": shifts_map.get(a.shift_id),
            "user":  users_map.get(a.user_id),
        })

    return {"success": True, "data": {"assignments": result, "week_start": week_start}}


# ── Assignments ───────────────────────────────────────────────

@router.get("/shifts/assignments")
async def list_assignments(
    date:   Optional[str]  = Query(None),
    user_id:Optional[str]  = Query(None),
    status: Optional[str]  = Query(None),
    db:     AsyncSession   = Depends(get_db),
    caller: User           = Depends(get_current_user),
):
    q = select(ShiftAssignment).where(ShiftAssignment.tenant_id == caller.tenant_id)
    if date:
        try:
            q = q.where(ShiftAssignment.date == datetime.date.fromisoformat(date))
        except ValueError:
            pass
    if user_id:
        try:
            q = q.where(ShiftAssignment.user_id == uuid.UUID(user_id))
        except ValueError:
            pass
    if status:
        q = q.where(ShiftAssignment.status == status)

    rows = (await db.execute(q.order_by(ShiftAssignment.date.desc()))).scalars().all()
    return {"success": True, "data": [_assignment(a) for a in rows]}


@router.post("/shifts/assignments", status_code=201)
async def create_assignment(
    payload: AssignmentCreate,
    db:      AsyncSession = Depends(get_db),
    caller:  User         = Depends(require_role(3)),
):
    try:
        date = datetime.date.fromisoformat(payload.date)
    except ValueError:
        raise HTTPException(400, "date must be YYYY-MM-DD")

    shift = (await db.execute(select(Shift.id).where(
        Shift.id == payload.shift_id, Shift.tenant_id == caller.tenant_id,
    ))).scalar_one_or_none()
    if not shift:
        raise HTTPException(404, "Shift template not found.")
    user = (await db.execute(select(User.id).where(
        User.id == payload.user_id, User.tenant_id == caller.tenant_id,
        User.is_active.is_(True), User.is_deleted.is_(False),
    ))).scalar_one_or_none()
    if not user:
        raise HTTPException(404, "Active staff member not found.")

    # Conflict check: same user + same date + active shift
    existing = (await db.execute(
        select(ShiftAssignment).where(
            ShiftAssignment.tenant_id == caller.tenant_id,
            ShiftAssignment.user_id   == payload.user_id,
            ShiftAssignment.date      == date,
            ShiftAssignment.status.not_in(["cancelled"]),
        )
    )).scalar_one_or_none()
    if existing:
        raise HTTPException(409, f"User already has a shift assigned on {payload.date}.")

    a = ShiftAssignment(
        tenant_id  = caller.tenant_id,
        shift_id   = payload.shift_id,
        user_id    = payload.user_id,
        date       = date,
        notes      = payload.notes,
        status     = "scheduled",
        created_by = caller.id,
    )
    db.add(a); await db.flush(); await db.commit()
    return {"success": True, "data": _assignment(a)}


@router.patch("/shifts/assignments/{aid}/status")
async def update_assignment_status(
    aid:     uuid.UUID          = Path(...),
    payload: AssignmentStatusUpdate = ...,
    db:      AsyncSession       = Depends(get_db),
    caller:  User               = Depends(require_role(3)),
):
    a = (await db.execute(select(ShiftAssignment).where(ShiftAssignment.id == aid, ShiftAssignment.tenant_id == caller.tenant_id))).scalar_one_or_none()
    if not a: raise HTTPException(404, "Assignment not found.")
    if payload.status not in ("scheduled", "confirmed", "cancelled", "swapped"):
        raise HTTPException(400, "Invalid status.")
    a.status = payload.status
    await db.flush(); await db.commit()
    return {"success": True, "data": _assignment(a)}


@router.get("/shifts/assignments/{aid}/comments")
async def list_handover_comments(
    aid: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    caller: User = Depends(get_current_user),
):
    a = (await db.execute(select(ShiftAssignment).where(
        ShiftAssignment.id == aid,
        ShiftAssignment.tenant_id == caller.tenant_id,
    ))).scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Shift assignment not found.")
    from app.modules.staff.models import StaffProfile
    rows = (await db.execute(
        select(ShiftHandoverComment, User, StaffProfile)
        .join(User, User.id == ShiftHandoverComment.author_id)
        .outerjoin(StaffProfile, StaffProfile.user_id == User.id)
        .where(
            ShiftHandoverComment.tenant_id == caller.tenant_id,
            ShiftHandoverComment.assignment_id == aid,
        )
        .order_by(ShiftHandoverComment.created_at, ShiftHandoverComment.id)
    )).all()
    return {"success": True, "data": [{
        "id": str(comment.id),
        "body": comment.body,
        "author_id": str(author.id),
        "author_name": profile.full_name if profile else author.email,
        "created_at": comment.created_at.isoformat() if comment.created_at else None,
    } for comment, author, profile in rows]}


@router.post("/shifts/assignments/{aid}/comments", status_code=201)
async def post_handover_comment(
    aid: uuid.UUID,
    payload: HandoverCommentCreate,
    db: AsyncSession = Depends(get_db),
    caller: User = Depends(get_current_user),
):
    a = (await db.execute(select(ShiftAssignment).where(
        ShiftAssignment.id == aid,
        ShiftAssignment.tenant_id == caller.tenant_id,
    ))).scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Shift assignment not found.")
    if caller.id != a.user_id and (caller.role.level if caller.role else 1) < 3:
        raise HTTPException(403, "Only the assigned staff member, a team lead, a manager, or an admin can post a handover comment.")
    body = payload.body.strip()
    if not body:
        raise HTTPException(422, "Write a handover comment before posting it.")

    comment = ShiftHandoverComment(
        tenant_id=caller.tenant_id,
        assignment_id=aid,
        author_id=caller.id,
        body=body,
    )
    db.add(comment)
    await db.flush()
    await db.commit()
    author_name = caller.staff_profile.full_name if caller.staff_profile else caller.email
    return {"success": True, "data": {
        "id": str(comment.id),
        "body": comment.body,
        "author_id": str(caller.id),
        "author_name": author_name,
        "created_at": comment.created_at.isoformat() if comment.created_at else None,
    }}


@router.get("/shifts/assignments/{aid}/reassignment-requests")
async def list_assignment_reassignment_requests(
    aid: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    caller: User = Depends(get_current_user),
):
    assignment = (await db.execute(select(ShiftAssignment).where(
        ShiftAssignment.id == aid,
        ShiftAssignment.tenant_id == caller.tenant_id,
    ))).scalar_one_or_none()
    if not assignment:
        raise HTTPException(404, "Shift assignment not found.")
    is_manager = (caller.role.level if caller.role else 1) >= 3
    if not is_manager and caller.id != assignment.user_id:
        raise HTTPException(403, "Only the assigned staff member or a shift manager can view reassignment requests.")

    query = (
        select(ShiftReassignmentRequest, ShiftAssignment, Shift, User)
        .join(ShiftAssignment, ShiftAssignment.id == ShiftReassignmentRequest.assignment_id)
        .join(Shift, Shift.id == ShiftAssignment.shift_id)
        .join(User, User.id == ShiftReassignmentRequest.requester_id)
        .where(
            ShiftReassignmentRequest.tenant_id == caller.tenant_id,
            ShiftReassignmentRequest.assignment_id == aid,
        )
        .order_by(ShiftReassignmentRequest.created_at.desc())
    )
    if not is_manager:
        query = query.where(ShiftReassignmentRequest.requester_id == caller.id)
    rows = (await db.execute(query)).all()
    return {"success": True, "data": [
        _reassignment_request(request, assigned, shift, requester)
        for request, assigned, shift, requester in rows
    ]}


@router.post("/shifts/assignments/{aid}/reassignment-requests", status_code=201)
async def create_reassignment_request(
    aid: uuid.UUID,
    payload: ReassignmentRequestCreate,
    db: AsyncSession = Depends(get_db),
    caller: User = Depends(get_current_user),
):
    assignment = (await db.execute(select(ShiftAssignment).where(
        ShiftAssignment.id == aid,
        ShiftAssignment.tenant_id == caller.tenant_id,
    ))).scalar_one_or_none()
    if not assignment:
        raise HTTPException(404, "Shift assignment not found.")
    if caller.id != assignment.user_id:
        raise HTTPException(403, "Only the person assigned to this shift can request reassignment.")
    if assignment.status in ("cancelled", "swapped"):
        raise HTTPException(409, "This shift is no longer active and cannot be reassigned.")
    reason = payload.reason.strip()
    if not reason:
        raise HTTPException(422, "Provide a reason for requesting reassignment.")
    pending = (await db.execute(select(ShiftReassignmentRequest.id).where(
        ShiftReassignmentRequest.assignment_id == aid,
        ShiftReassignmentRequest.status == "pending",
    ))).scalar_one_or_none()
    if pending:
        raise HTTPException(409, "A reassignment request is already awaiting review.")

    request = ShiftReassignmentRequest(
        tenant_id=caller.tenant_id,
        assignment_id=aid,
        requester_id=caller.id,
        reason=reason,
        status="pending",
    )
    db.add(request)
    await db.flush()

    shift = (await db.execute(select(Shift).where(
        Shift.id == assignment.shift_id,
        Shift.tenant_id == caller.tenant_id,
    ))).scalar_one()
    from app.modules.notifications.service import notification_service
    managers = (await db.execute(select(User).where(
        User.tenant_id == caller.tenant_id,
        User.is_active.is_(True),
        User.is_deleted.is_(False),
    ))).scalars().unique().all()
    for manager in managers:
        if manager.id == caller.id or not manager.role or manager.role.level < 3:
            continue
        await notification_service.create_notification(
            db=db,
            recipient_id=str(manager.id),
            notif_type="shift_reassignment_requested",
            title="Shift reassignment needs review",
            body=f"{_user_name(caller)} requested a change to {shift.name} on {assignment.date.isoformat()}: {reason}",
            action_url=f"/notifications?reassignment_request_id={request.id}",
            tenant_id=str(caller.tenant_id),
            notification_category="approval",
            sender_id=str(caller.id),
        )

    await db.commit()
    return {"success": True, "data": _reassignment_request(request, assignment, shift, caller)}


@router.get("/shifts/reassignment-requests/pending")
async def list_pending_reassignment_requests(
    db: AsyncSession = Depends(get_db),
    caller: User = Depends(require_role(3)),
):
    rows = (await db.execute(
        select(ShiftReassignmentRequest, ShiftAssignment, Shift, User)
        .join(ShiftAssignment, ShiftAssignment.id == ShiftReassignmentRequest.assignment_id)
        .join(Shift, Shift.id == ShiftAssignment.shift_id)
        .join(User, User.id == ShiftReassignmentRequest.requester_id)
        .where(
            ShiftReassignmentRequest.tenant_id == caller.tenant_id,
            ShiftReassignmentRequest.status == "pending",
            ShiftReassignmentRequest.requester_id != caller.id,
        )
        .order_by(ShiftReassignmentRequest.created_at.asc())
    )).all()
    return {"success": True, "data": [
        _reassignment_request(request, assignment, shift, requester)
        for request, assignment, shift, requester in rows
    ]}


@router.patch("/shifts/reassignment-requests/{rid}/decision")
async def decide_reassignment_request(
    rid: uuid.UUID,
    payload: ReassignmentDecision,
    db: AsyncSession = Depends(get_db),
    caller: User = Depends(require_role(3)),
):
    request = (await db.execute(select(ShiftReassignmentRequest).where(
        ShiftReassignmentRequest.id == rid,
        ShiftReassignmentRequest.tenant_id == caller.tenant_id,
    ).with_for_update())).scalar_one_or_none()
    if not request:
        raise HTTPException(404, "Reassignment request not found.")
    if request.status != "pending":
        raise HTTPException(409, "This reassignment request has already been reviewed.")
    if payload.status not in ("approved", "rejected"):
        raise HTTPException(422, "Decision must be approved or rejected.")
    review_reason = payload.review_reason.strip()
    if not review_reason:
        raise HTTPException(422, "Provide a reason for the approval or rejection.")

    assignment = (await db.execute(select(ShiftAssignment).where(
        ShiftAssignment.id == request.assignment_id,
        ShiftAssignment.tenant_id == caller.tenant_id,
    ).with_for_update())).scalar_one_or_none()
    if not assignment:
        raise HTTPException(404, "The shift assignment no longer exists.")
    shift = (await db.execute(select(Shift).where(
        Shift.id == assignment.shift_id,
        Shift.tenant_id == caller.tenant_id,
    ))).scalar_one()
    requester = (await db.execute(select(User).where(
        User.id == request.requester_id,
        User.tenant_id == caller.tenant_id,
    ))).scalar_one_or_none()
    if not requester:
        raise HTTPException(404, "The person who requested reassignment no longer exists.")
    if requester.id == caller.id:
        raise HTTPException(403, "You cannot review your own reassignment request.")
    if assignment.user_id != request.requester_id or assignment.status in ("cancelled", "swapped"):
        raise HTTPException(409, "The shift changed after this request was submitted. Review the current rota before deciding.")

    new_assignee: User | None = None
    if payload.status == "approved":
        if not payload.new_assignee_id:
            raise HTTPException(422, "Choose the staff member who will take this shift.")
        if payload.new_assignee_id == assignment.user_id:
            raise HTTPException(422, "Choose someone other than the current assignee.")
        new_assignee = (await db.execute(select(User).where(
            User.id == payload.new_assignee_id,
            User.tenant_id == caller.tenant_id,
            User.is_active.is_(True),
            User.is_deleted.is_(False),
        ))).scalar_one_or_none()
        if not new_assignee:
            raise HTTPException(404, "The selected replacement is not an active staff member in this organisation.")
        conflict = (await db.execute(select(ShiftAssignment.id).where(
            ShiftAssignment.tenant_id == caller.tenant_id,
            ShiftAssignment.user_id == new_assignee.id,
            ShiftAssignment.date == assignment.date,
            ShiftAssignment.status.not_in(["cancelled", "swapped"]),
            ShiftAssignment.id != assignment.id,
        ))).scalar_one_or_none()
        if conflict:
            raise HTTPException(409, f"{_user_name(new_assignee)} already has an active shift on {assignment.date.isoformat()}.")
        assignment.user_id = new_assignee.id

    request.status = payload.status
    request.reviewed_by = caller.id
    request.review_reason = review_reason
    request.new_assignee_id = new_assignee.id if new_assignee else None
    request.reviewed_at = datetime.datetime.now(datetime.timezone.utc)

    from app.modules.notifications.service import notification_service
    approved = payload.status == "approved"
    await notification_service.create_notification(
        db=db,
        recipient_id=str(requester.id),
        notif_type="shift_reassignment_approved" if approved else "shift_reassignment_rejected",
        title="Shift reassignment approved" if approved else "Shift reassignment rejected",
        body=(
            f"{shift.name} on {assignment.date.isoformat()} was reassigned to {_user_name(new_assignee)}. Reason: {review_reason}"
            if approved and new_assignee else
            f"Your request for {shift.name} on {assignment.date.isoformat()} was rejected. Reason: {review_reason}"
        ),
        action_url="/shifts",
        tenant_id=str(caller.tenant_id),
        notification_category="approval",
        sender_id=str(caller.id),
    )
    if new_assignee:
        await notification_service.create_notification(
            db=db,
            recipient_id=str(new_assignee.id),
            notif_type="shift_reassigned",
            title="A shift was assigned to you",
            body=f"You are now assigned to {shift.name} on {assignment.date.isoformat()} ({shift.start_time.strftime('%H:%M')}–{shift.end_time.strftime('%H:%M')}). Reason: {review_reason}",
            action_url="/shifts",
            tenant_id=str(caller.tenant_id),
            notification_category="operations",
            sender_id=str(caller.id),
        )

    await db.flush()
    await db.commit()
    return {"success": True, "data": _reassignment_request(request, assignment, shift, requester)}


@router.delete("/shifts/assignments/{aid}", status_code=204)
async def delete_assignment(
    aid: uuid.UUID    = Path(...),
    db:  AsyncSession = Depends(get_db),
    caller: User = Depends(require_role(3)),
):
    a = (await db.execute(select(ShiftAssignment).where(ShiftAssignment.id == aid, ShiftAssignment.tenant_id == caller.tenant_id))).scalar_one_or_none()
    if not a: raise HTTPException(404, "Assignment not found.")
    await db.delete(a); await db.commit()


# ── Swap requests ─────────────────────────────────────────────

@router.get("/shifts/swap-requests")
async def list_swap_requests(
    status: Optional[str] = Query(None),
    db:     AsyncSession  = Depends(get_db),
    caller: User          = Depends(get_current_user),
):
    q = select(ShiftSwapRequest).where(ShiftSwapRequest.tenant_id == caller.tenant_id)
    if status:
        q = q.where(ShiftSwapRequest.status == status)
    rows = (await db.execute(q.order_by(ShiftSwapRequest.created_at.desc()))).scalars().all()
    return {"success": True, "data": [_swap(r) for r in rows]}


@router.post("/shifts/swap-requests", status_code=201)
async def create_swap_request(
    payload: SwapRequestCreate,
    db:      AsyncSession = Depends(get_db),
    caller:  User         = Depends(get_current_user),
):
    req = ShiftSwapRequest(
        tenant_id          = caller.tenant_id,
        from_assignment_id = payload.from_assignment_id,
        to_user_id         = payload.to_user_id,
        reason             = payload.reason,
        status             = "pending",
        created_by         = caller.id,
    )
    db.add(req); await db.flush(); await db.commit()
    return {"success": True, "data": _swap(req)}


@router.patch("/shifts/swap-requests/{rid}/respond")
async def respond_swap_request(
    rid:     uuid.UUID        = Path(...),
    payload: SwapRequestRespond = ...,
    db:      AsyncSession     = Depends(get_db),
    caller:  User             = Depends(require_role(3)),
):
    req = (await db.execute(select(ShiftSwapRequest).where(ShiftSwapRequest.id == rid, ShiftSwapRequest.tenant_id == caller.tenant_id))).scalar_one_or_none()
    if not req: raise HTTPException(404, "Swap request not found.")
    if req.status != "pending": raise HTTPException(400, "Request already responded.")
    if payload.status not in ("approved", "rejected"):
        raise HTTPException(400, "status must be 'approved' or 'rejected'.")

    req.status       = payload.status
    req.responded_by = caller.id
    req.responded_at = datetime.datetime.utcnow()

    if payload.status == "approved":
        # Execute the swap: cancel original, create new assignment for to_user
        original = (await db.execute(
            select(ShiftAssignment).where(
                ShiftAssignment.id == req.from_assignment_id,
                ShiftAssignment.tenant_id == caller.tenant_id,
            )
        )).scalar_one_or_none()
        if original:
            new_a = ShiftAssignment(
                tenant_id  = original.tenant_id,
                shift_id   = original.shift_id,
                user_id    = req.to_user_id,
                date       = original.date,
                status     = "scheduled",
                notes      = f"Swap from {str(req.from_assignment_id)[:8]}…",
                created_by = caller.id,
            )
            original.status = "swapped"
            db.add(new_a)

    await db.flush(); await db.commit()
    return {"success": True, "data": _swap(req)}
