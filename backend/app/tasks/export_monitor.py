"""Hourly export anomaly alerts and weekly export review digests."""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import uuid

from celery import shared_task
from sqlalchemy import extract, func, select

from app.core.config import settings

logger = logging.getLogger(__name__)


@shared_task(name="security.monitor_exports", bind=True, max_retries=2)
def monitor_exports(self):
    try:
        asyncio.run(_monitor_exports())
    except Exception as exc:
        logger.exception("Export security monitor failed")
        raise self.retry(exc=exc, countdown=120)


@shared_task(name="security.weekly_export_report", bind=True, max_retries=2)
def weekly_export_report(self):
    try:
        asyncio.run(_weekly_export_report())
    except Exception as exc:
        logger.exception("Weekly export report failed")
        raise self.retry(exc=exc, countdown=300)


def _record(tenant_id, actor_id, signal, count, row_count, latest, ip=None, role_level=None):
    from app.modules.audit.router import AuditLog
    return AuditLog(
        tenant_id=tenant_id, actor_id=actor_id, action="export.alert",
        target_type=signal, target_id=actor_id, role_level=role_level,
        endpoint="export-monitor", ip_address=ip,
        row_count=row_count, status="alert", created_at=latest,
        filters=None, columns=[], request_id=None,
        after_state={"event_count": int(count), "window": "1h"},
    )


async def _monitor_exports() -> None:
    from app.core.database import AsyncSessionLocal
    from app.modules.audit.router import AuditLog
    from app.modules.notifications.service import notification_service
    from app.modules.staff.models import User
    from app.modules.all_modules import Role, UserRoleHistory

    now = dt.datetime.utcnow()
    hour_ago = now - dt.timedelta(hours=1)
    day_ago = now - dt.timedelta(hours=24)
    signals: dict[tuple[uuid.UUID, uuid.UUID, str], dict] = {}

    async with AsyncSessionLocal() as db:
        base = select(
            AuditLog.tenant_id, AuditLog.actor_id, func.count().label("events"),
            func.max(AuditLog.row_count).label("max_rows"),
            func.max(AuditLog.created_at).label("latest"),
            func.max(AuditLog.ip_address).label("ip"),
            func.max(AuditLog.role_level).label("role_level"),
        ).where(
            AuditLog.action == "export.success", AuditLog.created_at >= hour_ago,
            AuditLog.tenant_id.is_not(None), AuditLog.actor_id.is_not(None),
        ).group_by(AuditLog.tenant_id, AuditLog.actor_id)

        async def add_rows(stmt, signal):
            for tenant_id, actor_id, count, max_rows, latest, ip, role_level in (await db.execute(stmt)).all():
                key = (tenant_id, actor_id, signal)
                signals[key] = {"count": int(count or 0), "rows": int(max_rows or 0),
                                "latest": latest or now, "ip": ip, "role": role_level}

        await add_rows(base.having(func.count() >= settings.EXPORT_ALERT_REPEAT_COUNT), "repeated_exports")
        await add_rows(base.having(func.max(AuditLog.row_count) >= settings.EXPORT_MAX_ROWS), "maximum_row_export")
        unusual = base.where(extract("hour", AuditLog.created_at).in_([0, 1, 2, 3, 4, 5, 22, 23]))
        await add_rows(unusual, "unusual_utc_hour")

        recent_accounts = base.join(User, User.id == AuditLog.actor_id).where(User.created_at >= day_ago)
        await add_rows(recent_accounts, "new_account_export")
        recent_roles = base.join(UserRoleHistory, UserRoleHistory.user_id == AuditLog.actor_id).where(
            UserRoleHistory.changed_at >= day_ago
        )
        await add_rows(recent_roles, "recent_role_change_export")

        for (tenant_id, actor_id, signal), detail in signals.items():
            duplicate = (await db.execute(select(AuditLog.id).where(
                AuditLog.tenant_id == tenant_id,
                AuditLog.actor_id == actor_id,
                AuditLog.action == "export.alert",
                AuditLog.target_type == signal,
                AuditLog.created_at >= day_ago,
            ).limit(1))).scalar_one_or_none()
            if duplicate:
                continue
            db.add(_record(tenant_id, actor_id, signal, detail["count"], detail["rows"],
                           detail["latest"], detail["ip"], detail["role"]))
            admins = (await db.execute(select(User.id).join(Role, Role.id == User.role_id).where(
                User.tenant_id == tenant_id, User.is_active.is_(True), Role.level >= 5,
            ))).scalars().all()
            for admin_id in admins:
                await notification_service.create_notification(
                    db=db, recipient_id=str(admin_id), tenant_id=str(tenant_id),
                    notif_type="security_alert", notification_category="security",
                    title="Suspicious export activity",
                    body=f"Actor {actor_id} triggered {signal.replace('_', ' ')}; "
                         f"{detail['count']} export(s), maximum {detail['rows']} rows. Review export audit events.",
                    action_url="/audit-logs/exports",
                )
        await db.commit()
    logger.info("Export monitor evaluated %d actor/signal combinations", len(signals))


async def _weekly_export_report() -> None:
    from app.core.database import AsyncSessionLocal
    from app.modules.audit.router import AuditLog
    from app.modules.notifications.service import notification_service
    from app.modules.staff.models import User
    from app.modules.all_modules import Role

    now = dt.datetime.utcnow()
    week_ago = now - dt.timedelta(days=7)
    async with AsyncSessionLocal() as db:
        digest_rows = (await db.execute(select(
            AuditLog.tenant_id, AuditLog.actor_id, AuditLog.target_type,
            func.count().label("exports"), func.coalesce(func.sum(AuditLog.row_count), 0).label("rows"),
        ).where(
            AuditLog.action == "export.success", AuditLog.created_at >= week_ago,
            AuditLog.tenant_id.is_not(None),
        ).group_by(AuditLog.tenant_id, AuditLog.actor_id, AuditLog.target_type))).all()
        by_tenant: dict[uuid.UUID, list] = {}
        for row in digest_rows:
            by_tenant.setdefault(row.tenant_id, []).append(row)
        for tenant_id, rows in by_tenant.items():
            duplicate = (await db.execute(select(AuditLog.id).where(
                AuditLog.tenant_id == tenant_id, AuditLog.action == "export.weekly_report",
                AuditLog.created_at >= week_ago,
            ).limit(1))).scalar_one_or_none()
            if duplicate:
                continue
            total_exports = sum(int(row.exports) for row in rows)
            total_rows = sum(int(row.rows or 0) for row in rows)
            top_rows = sorted(rows, key=lambda row: int(row.exports), reverse=True)[:10]
            digest = "; ".join(
                f"{row.target_type}: actor {row.actor_id or 'unknown'} — "
                f"{row.exports} export(s), {int(row.rows or 0)} row(s)"
                for row in top_rows
            ) or "No exports in this period."
            db.add(AuditLog(
                tenant_id=tenant_id, action="export.weekly_report", target_type="weekly_digest",
                endpoint="export-monitor", row_count=total_rows, status="sent",
                filters={"period_days": 7}, columns=[],
                after_state={"export_count": total_exports},
            ))
            admins = (await db.execute(select(User.id).join(Role, Role.id == User.role_id).where(
                User.tenant_id == tenant_id, User.is_active.is_(True), Role.level >= 5,
            ))).scalars().all()
            for admin_id in admins:
                await notification_service.create_notification(
                    db=db, recipient_id=str(admin_id), tenant_id=str(tenant_id),
                    notif_type="export_report", notification_category="security",
                    title="Weekly export activity report",
                    body=f"Previous 7 days: {total_exports} export(s), {total_rows} row(s). {digest}",
                    action_url="/audit-logs/exports",
                )
        await db.commit()
    logger.info("Weekly export report generated for %d tenants", len(by_tenant))
