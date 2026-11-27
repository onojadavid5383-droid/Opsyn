# ============================================================
# OPSYN FIELDWORK GRACE — app/tasks/fieldwork_grace.py
# Field collection & as-built capture, phase 9: every 10 minutes (Celery beat), reassignment grace windows that
# have closed are marked expired and their collectors told (deployment/assignments.expire). Captures are refused
# from the window's end regardless; the collectors' ODK Central access is removed by the API on the package's next
# access sync (any assignment change, publication or capture read) or by POST /field-collection/grace/close.
# ============================================================

import asyncio

from app.core.celery_app import celery_app


@celery_app.task(name="fieldwork.expire_grace", bind=True, max_retries=2)
def expire_grace(self):
    try:
        return asyncio.run(_expire())
    except Exception as exc:
        raise self.retry(exc=exc, countdown=120)


async def _expire() -> int:
    # A worker doesn't load every model the way the API does: the in-app notice's row (all_modules.Notification)
    # references these tables, so register them first (found in the Nov 26 E2E run: NoReferencedTableError 'tenants').
    from app.modules.organisation import models as _organisation  # noqa: F401
    from app.modules.projects import models as _projects  # noqa: F401
    from app.modules.staff import models as _staff  # noqa: F401
    from app.modules.tasks import models as _tasks  # noqa: F401
    from app.modules.tenants import models as _tenants  # noqa: F401
    from app.modules.deployment import assignments
    from app.tasks._db import task_session

    async with task_session() as db:
        n = await assignments.expire(db)
        await db.commit()
        return n
