# ============================================================
# OPSYN CUSTOMER API — app/modules/customers/router.py
# Registered at prefix /api/v1/customers in main.py
#
# Endpoints:
#   POST   /                  — create customer (atomic: customer + payment)
#   GET    /                  — list customers (filters: status, source_app, date)
#   GET    /{id}              — get customer detail (fields + pipeline state)
#   PATCH  /{id}/fields       — submit/update field values for a stage
#   GET    /{id}/fields       — get visible fields with current values
#   POST   /import            — bulk import via JSON (or CSV via Content-Type)
#   GET    /export            — export CSV (respects role field visibility)
# ============================================================

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, field_validator
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.config import settings
from app.core.export_security import (export_guard, leased_response, stream_csv,
                                      reject_unknown_query_params, set_export_statement_timeout)
from app.dependencies.auth import get_current_user
from app.dependencies.permissions import check_permission
from app.modules.customers.models import (
    Customer, PaymentRequest,
)
from app.modules.customers.service import customer_service
from app.modules.projects.models import Project
from app.modules.staff.models import User

router = APIRouter()

VALID_STATUSES   = {'pending', 'active', 'suspended', 'churned'}
VALID_SOURCE_APPS = {'field_tech', 'hr', 'sales', 'coverage_checker', 'manual'}


# ── Serializers ───────────────────────────────────────────────

def _payment_dict(pr: PaymentRequest) -> dict:
    return {
        "id":                str(pr.id),
        "amount":            float(pr.amount) if pr.amount is not None else 0.0,
        "currency":          pr.currency,
        "payment_link":      pr.payment_link,
        "status":            pr.status,
        "expires_at":        pr.expires_at.isoformat() if pr.expires_at else None,
        "provider_reference": pr.provider_reference,
    }


def _customer_dict(c: Customer, *, include_payment: bool = False, payment: Optional[PaymentRequest] = None) -> dict:
    d: dict = {
        "id":                    str(c.id),
        "tenant_id":             str(c.tenant_id),
        "first_name":            c.first_name,
        "last_name":             c.last_name,
        "full_name":             f"{c.first_name} {c.last_name}",
        "email":                 c.email,
        "phone":                 c.phone,
        "address":               c.address,
        "status":                c.status,
        "source_app":            c.source_app,
        "external_ref_id":       c.external_ref_id,
        "assigned_department_id": str(c.assigned_department_id) if c.assigned_department_id else None,
        "created_by":            str(c.created_by) if c.created_by else None,
        "created_at":            c.created_at.isoformat() if c.created_at else None,
        "updated_at":            c.updated_at.isoformat() if c.updated_at else None,
    }
    if include_payment and payment:
        d["payment"] = _payment_dict(payment)
    return d


# ── Pydantic schemas ──────────────────────────────────────────

class CustomerCreate(BaseModel):
    first_name:             str
    last_name:              str
    email:                  Optional[str] = None
    phone:                  Optional[str] = None
    address:                Optional[str] = None
    source_app:             str           = 'manual'
    external_ref_id:        Optional[str] = None
    assigned_department_id: Optional[uuid.UUID] = None
    amount:                 float         = 0.0
    currency:               str           = 'NGN'

    @field_validator('source_app')
    @classmethod
    def check_source(cls, v: str) -> str:
        if v not in VALID_SOURCE_APPS:
            raise ValueError(f"source_app must be one of: {', '.join(sorted(VALID_SOURCE_APPS))}")
        return v

    @field_validator('first_name', 'last_name')
    @classmethod
    def check_name(cls, v: str) -> str:
        if len(v.strip()) < 1:
            raise ValueError("Name must not be blank.")
        return v.strip()


class FieldSubmission(BaseModel):
    fields:      dict[str, Any]
    stage_order: int = 1


# ══════════════════════════════════════════════════════════════
# POST / — create customer (atomic)
# ══════════════════════════════════════════════════════════════

@router.post("/", status_code=201)
async def create_customer(
    body:   CustomerCreate = ...,
    db:     AsyncSession   = Depends(get_db),
    caller: User           = Depends(get_current_user),
):
    customer, pr = await customer_service.create_customer(
        db                     = db,
        tenant_id              = caller.tenant_id,
        caller                 = caller,
        first_name             = body.first_name,
        last_name              = body.last_name,
        email                  = body.email,
        phone                  = body.phone,
        address                = body.address,
        source_app             = body.source_app,
        external_ref_id        = body.external_ref_id,
        assigned_department_id = body.assigned_department_id,
        amount                 = body.amount,
        currency               = body.currency,
    )
    await db.commit()
    await db.refresh(customer)
    await db.refresh(pr)
    return {
        "success": True,
        "data":    _customer_dict(customer, include_payment=True, payment=pr),
    }


# ══════════════════════════════════════════════════════════════
# GET / — list customers (with filters)
# ══════════════════════════════════════════════════════════════

@router.get("/")
async def list_customers(
    status:     Optional[str]  = Query(None),
    source_app: Optional[str]  = Query(None),
    date_from:  Optional[date] = Query(None),
    date_to:    Optional[date] = Query(None),
    department_id: Optional[uuid.UUID] = Query(None),
    page:       int            = Query(1, ge=1),
    page_size:  int            = Query(50, ge=1, le=200),
    db:         AsyncSession   = Depends(get_db),
    caller:     User           = Depends(get_current_user),
):
    filters = [
        Customer.tenant_id  == caller.tenant_id,
        Customer.is_deleted == False,  # noqa: E712
    ]
    if status:
        if status not in VALID_STATUSES:
            raise HTTPException(400, f"Invalid status. Must be one of: {', '.join(sorted(VALID_STATUSES))}")
        filters.append(Customer.status == status)
    if source_app:
        filters.append(Customer.source_app == source_app)
    if date_from:
        filters.append(Customer.created_at >= datetime.combine(date_from, datetime.min.time()))
    if date_to:
        filters.append(Customer.created_at <= datetime.combine(date_to, datetime.max.time()))
    if department_id:
        filters.append(Customer.assigned_department_id == department_id)

    offset = (page - 1) * page_size
    rows = (await db.execute(
        select(Customer)
        .where(and_(*filters))
        .order_by(Customer.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )).scalars().all()

    return {
        "success": True,
        "page":    page,
        "data":    [_customer_dict(c) for c in rows],
    }


# ══════════════════════════════════════════════════════════════
# GET /{id} — customer detail with payment + pipeline summary
# ══════════════════════════════════════════════════════════════

@router.get("/{customer_id}")
async def get_customer(
    customer_id: uuid.UUID   = Path(...),
    db:          AsyncSession = Depends(get_db),
    caller:      User         = Depends(get_current_user),
):
    customer = (await db.execute(
        select(Customer)
        .where(
            Customer.id        == customer_id,
            Customer.tenant_id == caller.tenant_id,
            Customer.is_deleted == False,  # noqa: E712
        )
    )).scalar_one_or_none()
    if not customer:
        raise HTTPException(404, "Customer not found.")

    # Latest payment request
    pr = (await db.execute(
        select(PaymentRequest)
        .where(
            PaymentRequest.customer_id == customer_id,
            PaymentRequest.tenant_id   == caller.tenant_id,
        )
        .order_by(PaymentRequest.created_at.desc())
        .limit(1)
    )).scalar_one_or_none()

    # Linked project(s)
    projects = (await db.execute(
        select(Project.id, Project.ticket_number, Project.pipeline_status, Project.name)
        .where(
            Project.customer_id == customer_id,
            Project.tenant_id   == caller.tenant_id,
        )
        .limit(5)
    )).all()

    data = _customer_dict(customer, include_payment=True, payment=pr)
    data["projects"] = [
        {
            "id":              str(p.id),
            "ticket_number":   p.ticket_number,
            "pipeline_status": p.pipeline_status,
            "name":            p.name,
        }
        for p in projects
    ]
    return {"success": True, "data": data}


# ══════════════════════════════════════════════════════════════
# PATCH /{id}/fields — submit field values for a stage
# ══════════════════════════════════════════════════════════════

@router.patch("/{customer_id}/fields")
async def submit_fields(
    customer_id: uuid.UUID      = Path(...),
    body:        FieldSubmission = ...,
    db:          AsyncSession    = Depends(get_db),
    caller:      User            = Depends(get_current_user),
):
    # Confirm customer exists and belongs to tenant
    customer = (await db.execute(
        select(Customer.id)
        .where(
            Customer.id        == customer_id,
            Customer.tenant_id == caller.tenant_id,
            Customer.is_deleted == False,  # noqa: E712
        )
    )).scalar_one_or_none()
    if not customer:
        raise HTTPException(404, "Customer not found.")

    errors = await customer_service.submit_field_values(
        db          = db,
        tenant_id   = caller.tenant_id,
        customer_id = customer_id,
        caller      = caller,
        stage_order = body.stage_order,
        submitted   = body.fields,
    )
    if errors:
        raise HTTPException(422, detail={"field_errors": errors})

    await db.commit()
    return {"success": True, "message": f"{len(body.fields)} field(s) saved."}


# ══════════════════════════════════════════════════════════════
# GET /{id}/fields — visible fields with current values
# ══════════════════════════════════════════════════════════════

@router.get("/{customer_id}/fields")
async def get_customer_fields(
    customer_id: uuid.UUID   = Path(...),
    stage_order: int         = Query(1, ge=1),
    db:          AsyncSession = Depends(get_db),
    caller:      User         = Depends(get_current_user),
):
    exists = (await db.execute(
        select(Customer.id)
        .where(
            Customer.id        == customer_id,
            Customer.tenant_id == caller.tenant_id,
            Customer.is_deleted == False,  # noqa: E712
        )
    )).scalar_one_or_none()
    if not exists:
        raise HTTPException(404, "Customer not found.")

    fields = await customer_service.get_visible_fields(
        db          = db,
        tenant_id   = caller.tenant_id,
        customer_id = customer_id,
        caller      = caller,
        stage_order = stage_order,
    )
    return {"success": True, "data": fields}


# ══════════════════════════════════════════════════════════════
# POST /import — bulk import (JSON)
# ══════════════════════════════════════════════════════════════

class ImportRow(BaseModel):
    first_name:             str
    last_name:              str
    email:                  Optional[str] = None
    phone:                  Optional[str] = None
    address:                Optional[str] = None
    source_app:             str           = 'manual'
    external_ref_id:        Optional[str] = None
    assigned_department_id: Optional[uuid.UUID] = None
    amount:                 float         = 0.0
    currency:               str           = 'NGN'


class ImportRequest(BaseModel):
    rows: list[ImportRow]


@router.post("/import", status_code=200)
async def import_customers(
    body:   ImportRequest = ...,
    db:     AsyncSession  = Depends(get_db),
    caller: User          = Depends(get_current_user),
):
    if not body.rows:
        raise HTTPException(400, "No rows provided.")

    results = []
    for idx, row in enumerate(body.rows):
        try:
            customer, pr = await customer_service.create_customer(
                db                     = db,
                tenant_id              = caller.tenant_id,
                caller                 = caller,
                first_name             = row.first_name,
                last_name              = row.last_name,
                email                  = row.email,
                phone                  = row.phone,
                address                = row.address,
                source_app             = row.source_app,
                external_ref_id        = row.external_ref_id,
                assigned_department_id = row.assigned_department_id,
                amount                 = row.amount,
                currency               = row.currency,
            )
            results.append({"row": idx + 1, "status": "created", "customer_id": str(customer.id)})
        except Exception as exc:
            results.append({"row": idx + 1, "status": "error", "error": str(exc)})
            await db.rollback()

    await db.commit()
    created = sum(1 for r in results if r["status"] == "created")
    return {
        "success":     True,
        "total":       len(body.rows),
        "created":     created,
        "errors":      len(body.rows) - created,
        "row_results": results,
    }


# ══════════════════════════════════════════════════════════════
# GET /export — export CSV (role-respecting)
# ══════════════════════════════════════════════════════════════

@router.get("/export")
async def export_customers(
    request: Request,
    status:     Optional[str]  = Query(None, max_length=30),
    source_app: Optional[str]  = Query(None, max_length=80),
    db:         AsyncSession   = Depends(get_db),
    caller:     User           = Depends(check_permission("customers.export")),
    lease=Depends(export_guard),
):
    reject_unknown_query_params(request, {"status", "source_app"})
    if status is not None and status not in VALID_STATUSES:
        raise HTTPException(422, "Invalid status filter.")
    if source_app is not None and source_app not in VALID_SOURCE_APPS:
        raise HTTPException(422, "Invalid source_app filter.")

    filters = [
        Customer.tenant_id  == caller.tenant_id,
        Customer.is_deleted == False,  # noqa: E712
    ]
    if status:
        filters.append(Customer.status == status)
    if source_app:
        filters.append(Customer.source_app == source_app)

    await set_export_statement_timeout(db)
    try:
        rows = (await db.execute(select(Customer.id).where(and_(*filters))
            .order_by(Customer.created_at.desc(), Customer.id.desc())
            .limit(settings.EXPORT_MAX_ROWS + 1))).scalars().all()
        if len(rows) > settings.EXPORT_MAX_ROWS:
            raise HTTPException(413, "Export exceeds the configured row limit; narrow the filters.")
    except Exception:
        await lease.release()
        raise
    # Contact data requires its own grant. Role level 5 superadmins pass this
    # check through the existing permission dependency's admin rule.
    include_pii = False
    try:
        await check_permission("customers.export_pii")(db=db, caller=caller)
        include_pii = True
    except HTTPException as exc:
        if exc.status_code != 403:
            await lease.release()
            raise
    await db.commit()  # release the preflight connection before the streamed response

    # Explicit, role-authorized export columns only.
    columns = ["id", "first_name", "last_name", "status", "source_app", "created_at"]
    selected = [Customer.id, Customer.first_name, Customer.last_name, Customer.status,
                Customer.source_app, Customer.created_at]
    if include_pii:
        columns.extend(["email", "phone", "address", "external_ref_id"])
        selected.extend([Customer.email, Customer.phone, Customer.address, Customer.external_ref_id])
    statement = (select(*selected)
                 .where(and_(*filters), Customer.id.in_(rows))
                 .order_by(Customer.created_at.desc(), Customer.id.desc()))
    filename = datetime.now().strftime("customers_%Y%m%d_%H%M%S.csv")
    return leased_response(stream_csv(statement, columns, caller.tenant_id,
        lambda row: [str(row[0]), row[1], row[2], row[3], row[4],
                     row[5].isoformat() if row[5] else "", *[value or "" for value in row[6:]]], lease, request=request), lease,
        request=request, audit_resource="customers", audit_columns=columns, audit_rows=len(rows),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"',
                 "X-Content-Type-Options": "nosniff",
                 "Cache-Control": "no-store, no-cache, must-revalidate, private",
                 "Pragma": "no-cache"})
