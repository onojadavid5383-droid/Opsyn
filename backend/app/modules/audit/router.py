# ============================================================
# OPSYN AUDIT MODULE — service.py + router.py
# Immutable append-only audit log — no UPDATE, no DELETE
# ============================================================

import uuid
import datetime
import csv
import io
from typing import Optional, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, String, Text, ForeignKey, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from fastapi import APIRouter, Depends, Query, Request, HTTPException

from app.core.database import Base, get_db
from app.core.config import settings
from app.core.export_security import (export_guard, leased_response, stream_csv,
                                      reject_unknown_query_params, set_export_statement_timeout)
from app.dependencies.permissions import check_permission
from app.dependencies.auth import require_role
from app.modules.staff.models import User


# ── ORM Model ─────────────────────────────────────────────────
class AuditLog(Base):
    __tablename__ = "audit_logs"

    id:           Mapped[uuid.UUID]        = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id:    Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tenants.id"), nullable=True)
    actor_id:     Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action:       Mapped[str]              = mapped_column(String(100), nullable=False)
    target_type:  Mapped[str | None]       = mapped_column(String(80))
    target_id:    Mapped[uuid.UUID | None]
    before_state: Mapped[dict | None]      = mapped_column(JSONB)
    after_state:  Mapped[dict | None]      = mapped_column(JSONB)
    ip_address:   Mapped[str | None]       = mapped_column(String(45))
    user_agent:   Mapped[str | None]       = mapped_column(Text)
    request_id:   Mapped[str | None]       = mapped_column(String(100))
    role_level:   Mapped[int | None]       = mapped_column(Integer())
    endpoint:     Mapped[str | None]       = mapped_column(String(255))
    filters:      Mapped[dict | None]      = mapped_column(JSONB)
    columns:      Mapped[list | None]      = mapped_column(JSONB)
    row_count:    Mapped[int | None]       = mapped_column(Integer())
    status:       Mapped[str | None]       = mapped_column(String(20))
    created_at:   Mapped[datetime.datetime] = mapped_column(
        default=datetime.datetime.utcnow, index=True
    )


# ── Service ───────────────────────────────────────────────────
class AuditService:
    """
    Append-only audit service.
    All writes use db.add() only — no updates, no deletes ever.
    password_hash is scrubbed before writing JSONB snapshots.
    """

    async def log(
        self,
        db:          AsyncSession,
        actor_id:    uuid.UUID,
        action:      str,
        target_type: str,
        target_id:   Optional[uuid.UUID] = None,
        before_state: Optional[dict[str, Any]] = None,
        after_state:  Optional[dict[str, Any]] = None,
        ip_address:   Optional[str] = None,
        user_agent:   Optional[str] = None,
        tenant_id:    Optional[uuid.UUID] = None,
    ) -> AuditLog:
        entry = AuditLog(
            tenant_id=tenant_id,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            before_state=self._scrub(before_state),
            after_state=self._scrub(after_state),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        # Use a savepoint so a failed flush doesn't poison the caller's session
        sp = await db.begin_nested()
        try:
            db.add(entry)
            await db.flush()
            await sp.commit()
        except Exception:
            await sp.rollback()
            raise
        return entry

    async def query(
        self,
        db:        AsyncSession,
        actor_id:  Optional[uuid.UUID] = None,
        action:    Optional[str] = None,
        from_dt:   Optional[datetime.datetime] = None,
        to_dt:     Optional[datetime.datetime] = None,
        page:      int = 1,
        size:      int = 50,
        *,
        tenant_id: uuid.UUID,
    ) -> dict:
        q = select(AuditLog).where(AuditLog.tenant_id == tenant_id).order_by(AuditLog.created_at.desc())
        if actor_id: q = q.where(AuditLog.actor_id == actor_id)
        if action:   q = q.where(AuditLog.action == action)
        if from_dt:  q = q.where(AuditLog.created_at >= from_dt)
        if to_dt:    q = q.where(AuditLog.created_at <= to_dt)
        total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
        items = (await db.execute(q.offset((page - 1) * size).limit(size))).scalars().all()
        return {"items": items, "total": total, "page": page, "size": size,
                "total_pages": max(1, -(-total // size))}

    async def export_csv(self, db: AsyncSession, **filters) -> io.StringIO:
        result = await self.query(db, **filters, size=10000)
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["timestamp", "actor_id", "action", "target_type", "target_id", "ip_address"])
        for row in result["items"]:
            writer.writerow([
                row.created_at.isoformat(), str(row.actor_id or ""),
                row.action, row.target_type or "", str(row.target_id or ""),
                row.ip_address or "",
            ])
        output.seek(0)
        return output

    @staticmethod
    def _scrub(state: Optional[dict]) -> Optional[dict]:
        """Remove password_hash before writing to JSONB."""
        if not state:
            return state
        clean = dict(state)
        for key in ("password_hash", "password", "token", "secret"):
            if key in clean:
                clean[key] = "***"
        return clean


    async def log_event(
        self,
        actor_id:    uuid.UUID,
        action:      str,
        target_type: str,
        target_id:   Optional[str] = None,
        before_state: Optional[dict[str, Any]] = None,
        after_state:  Optional[dict[str, Any]] = None,
        ip_address:   Optional[str] = None,
        tenant_id:    Optional[uuid.UUID] = None,
    ) -> None:
        """Fire-and-forget audit log that opens its own DB session.
        Used by pipeline_service and other callers without a shared session."""
        from app.core.context import tenant_id_ctx, tenant_scope
        from app.core.database import AsyncSessionLocal
        # Own session: scope it to the entry's tenant, then restore the caller's.
        with tenant_scope(tenant_id or tenant_id_ctx.get()):
            async with AsyncSessionLocal() as db:
                try:
                    await self.log(
                        db=db,
                        actor_id=actor_id,
                        action=action,
                        target_type=target_type,
                        target_id=uuid.UUID(target_id) if target_id else None,
                        before_state=before_state,
                        after_state=after_state,
                        ip_address=ip_address,
                        tenant_id=tenant_id,
                    )
                    await db.commit()
                except Exception:
                    await db.rollback()


audit_service = AuditService()


# ── Router ────────────────────────────────────────────────────
router = APIRouter()


@router.get("")
async def list_audit_logs(
    actor_id: Optional[uuid.UUID] = None,
    action:   Optional[str] = None,
    from_dt:  Optional[datetime.datetime] = None,
    to_dt:    Optional[datetime.datetime] = None,
    page:     int = Query(1, ge=1),
    size:     int = Query(50, ge=1, le=200),
    db:       AsyncSession = Depends(get_db),
    caller:   User = Depends(check_permission("settings.admin")),
):
    result = await audit_service.query(db, actor_id, action, from_dt, to_dt, page, size, tenant_id=caller.tenant_id)
    return {"success": True, "data": result}


@router.get("/exports")
async def list_export_audit_events(
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    caller: User = Depends(check_permission("settings.admin")),
):
    """Tenant-admin review of export metadata; exported contents are never stored here."""
    q = select(AuditLog).where(
        AuditLog.tenant_id == caller.tenant_id,
        AuditLog.action.in_(["export.success", "export.denied", "export.failed", "export.alert"]),
    )
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (await db.execute(q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * size).limit(size))).scalars().all()
    return {"success": True, "data": {
        "items": [{
            "id": str(row.id), "actor_id": str(row.actor_id) if row.actor_id else None,
            "role_level": row.role_level, "ip_address": row.ip_address,
            "user_agent": row.user_agent, "endpoint": row.endpoint,
            "filters": row.filters, "columns": row.columns, "row_count": row.row_count,
            "status": row.status, "request_id": row.request_id,
            "created_at": row.created_at.isoformat(), "action": row.action,
            "target_type": row.target_type,
        } for row in rows], "total": total, "page": page, "size": size,
    }}


@router.get("/export")
async def export_audit_csv(
    request: Request,
    actor_id: Optional[uuid.UUID] = Query(None),
    action:   Optional[str] = Query(None, max_length=100, pattern=r"^[A-Za-z0-9_.:-]+$"),
    db:       AsyncSession = Depends(get_db),
    caller:   User = Depends(check_permission("audit.export")),
    __:       User = Depends(require_role(5)),
    lease=Depends(export_guard),
):
    reject_unknown_query_params(request, {"actor_id", "action"})
    q = select(AuditLog).where(AuditLog.tenant_id == caller.tenant_id)
    if actor_id:
        q = q.where(AuditLog.actor_id == actor_id)
    if action:
        q = q.where(AuditLog.action == action)
    q = q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    try:
        await set_export_statement_timeout(db)
        rows = (await db.execute(q.with_only_columns(AuditLog.id).limit(settings.EXPORT_MAX_ROWS + 1))).scalars().all()
        if len(rows) > settings.EXPORT_MAX_ROWS:
            raise HTTPException(413, "Export exceeds the configured row limit; narrow the filters.")
    except Exception:
        await lease.release()
        raise
    await db.commit()  # release the preflight connection before the streamed response
    filename = datetime.datetime.now(datetime.timezone.utc).strftime("opsyn_audit_%Y%m%d_%H%M%S.csv")
    statement = select(AuditLog.created_at, AuditLog.actor_id, AuditLog.action,
                       AuditLog.target_type, AuditLog.target_id, AuditLog.ip_address).where(
        AuditLog.tenant_id == caller.tenant_id, AuditLog.id.in_(rows)
    )
    if actor_id:
        statement = statement.where(AuditLog.actor_id == actor_id)
    if action:
        statement = statement.where(AuditLog.action == action)
    statement = statement.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    return leased_response(stream_csv(statement,
        ["timestamp", "actor_id", "action", "target_type", "target_id", "ip_address"], caller.tenant_id,
        lambda row: [row[0].isoformat(), str(row[1] or ""), row[2],
                     row[3] or "", str(row[4] or ""), row[5] or ""], lease, request=request),
        lease, request=request, audit_resource="audit_logs",
        audit_columns=["timestamp", "actor_id", "action", "target_type", "target_id", "ip_address"],
        audit_rows=len(rows), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"',
                 "X-Content-Type-Options": "nosniff",
                 "Cache-Control": "no-store, no-cache, must-revalidate, private",
                 "Pragma": "no-cache"})
