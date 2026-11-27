# ============================================================
# OPSYN CELERY TASK — app/tasks/channel_dispatch.py
# Posts a notification to the tenant's configured Slack / Teams
# webhooks. Enqueued after commit by
# app.modules.notifications.channels.queue_channel_announcement.
# ============================================================

from __future__ import annotations

import asyncio
import uuid

import structlog

from app.core.celery_app import celery_app
from app.modules.notifications.channels import TASK_NAME

log = structlog.get_logger(__name__)


@celery_app.task(name=TASK_NAME, bind=True, max_retries=2, default_retry_delay=30)
def post_to_channels(self, tenant_id: str, title: str, body: str, action_url: str = "") -> dict:
    try:
        return asyncio.run(_post(tenant_id, title, body, action_url))
    except Exception as exc:
        log.warning("channel_dispatch_failed", tenant_id=tenant_id, error=str(exc))
        raise self.retry(exc=exc)


async def _post(tenant_id: str, title: str, body: str, action_url: str) -> dict:
    from sqlalchemy import text
    from app.core.config import settings
    from app.modules.notifications.channels import absolute_link, deliver
    from app.tasks._db import task_session

    async with task_session() as db:
        row = (await db.execute(
            text("SELECT settings FROM tenants WHERE id = :id AND is_active"),
            {"id": str(uuid.UUID(tenant_id))},
        )).fetchone()
    tenant_settings = (row[0] or {}) if row else {}
    link = absolute_link(action_url, settings.FRONTEND_URL)
    results = await deliver(tenant_settings, title, body, link)
    if results:
        log.info("channel_dispatch", tenant_id=tenant_id, results=results)
    return results
