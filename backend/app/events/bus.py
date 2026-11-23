# ============================================================
# OPSYN EVENT BUS — app/events/bus.py
# In-process async event emitter for domain events
# Triggers Celery tasks for email/notifications
# ============================================================

from __future__ import annotations
import asyncio
import contextvars
from typing import Callable, Any
from collections import defaultdict

from sqlalchemy import event as sa_event

_PENDING = "opsyn_pending_events"     # Session.info key: events waiting for this session's commit
_HOOKED = "opsyn_events_hooked"       # Session.info key: its commit and rollback are listened to (once per session)


def _committed(session: Any) -> None:
    for event, payload, ctx in session.info.pop(_PENDING, []):
        ctx.run(event_bus._dispatch, event, payload)       # the emitting request's context: its tenant


def _rolled_back(session: Any) -> None:
    """The transaction rolled back: what it would have announced didn't happen."""
    session.info.pop(_PENDING, None)


class AsyncEventBus:
    """
    Lightweight async publish/subscribe event bus (contract: app/events/contracts.py, chunk 6.4).

    Delivery is in-process and at most once. With `db=` (every call site since 6.4) an event is held until that
    session's transaction commits and dropped if it rolls back, so no handler acts on, or tells anyone about,
    something that never happened. Handlers run as background asyncio tasks, in a copy of the emitting request's
    context (its tenant), and their failures don't affect the caller. Nothing durable or external may depend on this
    bus: the handover outbox (deployment/outbox.py) is the durable channel.
    """
    def __init__(self):
        self._handlers: dict[str, list[Callable]] = defaultdict(list)
        self._default_handlers_registered = False

    def on(self, event: str, handler: Callable) -> None:
        """Register an async handler for an event."""
        self._handlers[event].append(handler)

    async def emit(self, event: str, payload: dict[str, Any], *, db: Any = None) -> None:
        """Emit an event to its registered handlers (non-blocking). With `db`, only once that session's transaction
        commits; a rollback drops it."""
        if db is None:
            self._dispatch(event, payload)
            return
        session = getattr(db, "sync_session", db)
        if not session.info.get(_HOOKED):     # listeners stay for the session's life; only the queue is per transaction
            sa_event.listen(session, "after_commit", _committed)
            sa_event.listen(session, "after_rollback", _rolled_back)
            session.info[_HOOKED] = True
        session.info.setdefault(_PENDING, []).append((event, payload, contextvars.copy_context()))

    def _dispatch(self, event: str, payload: dict[str, Any]) -> None:
        for handler in self._handlers.get(event, []):
            asyncio.create_task(self._safe_call(handler, payload))

    @staticmethod
    async def _safe_call(handler: Callable, payload: dict) -> None:
        try:
            await handler(payload)
        except Exception as e:
            import structlog
            structlog.get_logger().error("event_handler_failed",
                                          handler=handler.__name__, error=str(e))


event_bus = AsyncEventBus()


# ── Register all handlers on startup ──────────────────────────
def register_handlers():
    if event_bus._default_handlers_registered:
        return
    from app.events.handlers import staff_created, role_changed, outage_logged, onboarding_approved
    from app.events.handlers.project_stage_pushed_back import handle_project_stage_pushed_back
    event_bus.on("staff.created",             staff_created.handle)
    event_bus.on("staff.role_changed",        role_changed.handle)
    event_bus.on("outage.logged",             outage_logged.handle)
    event_bus.on("onboarding.approved",       onboarding_approved.handle)
    event_bus.on("project.stage_pushed_back", handle_project_stage_pushed_back)
    # chunk 6.4: project.stage_advanced and project.pipeline_started have no bus consumer. advance_stage and (now)
    # start_pipeline notify the receiving department themselves, in their own transaction; the old handler sent a
    # second notification on every advance, and nothing on a start (its payload names no department).
    event_bus._default_handlers_registered = True
