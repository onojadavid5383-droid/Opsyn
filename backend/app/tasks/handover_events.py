"""Drain committed handover events using a fresh task-scoped system connection."""
import asyncio

from celery import shared_task


async def _dispatch() -> dict[str, int]:
    from app.modules.deployment.outbox import dispatch_pending
    from app.tasks._db import task_session
    async with task_session() as db:
        result = await dispatch_pending(db)
        await db.commit()
        return result


@shared_task(name="network.deliver_handover_events", bind=True, max_retries=3)
def deliver_handover_events(self):
    try:
        return asyncio.run(_dispatch())
    except Exception as exc:
        raise self.retry(exc=exc, countdown=30)
