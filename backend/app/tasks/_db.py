# ============================================================
# OPSYN TASK DB HELPER — app/tasks/_db.py
#
# Creates a FRESH async engine + session for each Celery task
# invocation. This prevents the "Future attached to a different
# loop" / "Event loop is closed" errors that occur when the
# global FastAPI engine (bound to the parent process loop) is
# reused inside a forked worker's asyncio.run() loop.
#
# Usage:
#   engine, db = await make_task_session()
#   try:
#       ...work...
#   finally:
#       await db.close()
#       await engine.dispose()
# ============================================================

from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.core.config import settings as cfg


async def make_task_session():
    """
    Return a (engine, session) pair scoped to this task invocation.

    Tasks connect as the system role: they sweep every tenant on purpose, and
    under deny-by-default RLS the application role would see no rows at all.
    """
    engine = create_async_engine(
        cfg.SYSTEM_DB_URL,
        pool_size=2,
        max_overflow=0,
        connect_args={"timeout": 10},
    )
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, Session()


@asynccontextmanager
async def task_session():
    """`async with task_session() as db:` -- make_task_session() with cleanup.
    Never use the app's global SessionLocal in a task: its pool is bound to the
    first asyncio.run() loop and every later invocation in the same worker
    process fails with "'NoneType' object has no attribute 'send'"."""
    engine, db = await make_task_session()
    try:
        yield db
    finally:
        await db.close()
        await engine.dispose()
