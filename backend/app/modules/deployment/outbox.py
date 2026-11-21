"""Committed handover events. Delivery and its marker commit together; failures remain retryable.

Event contract v1: network.handover.completed, stable batch_id, design/project/actor IDs and publication summary.
Consumers must dedupe by batch_id. This consumer writes only transactional in-app notifications; external integrations
must not use the fire-and-forget event bus as a durable acknowledgement (integration contracts continue in 6.4).
"""
from types import SimpleNamespace
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def deliver(db: AsyncSession, event) -> None:
    from app.modules.approval.service import _notify, holders
    from app.modules.design.models import Design
    payload = event.payload
    summary = payload["summary"]
    design = await db.get(Design, UUID(payload["design_id"]))
    if design is None or design.tenant_id != event.tenant_id:
        raise RuntimeError("Handover event does not reference its tenant's design")
    caller = SimpleNamespace(id=UUID(payload["actor_id"]))
    await _notify(db, event.tenant_id, await holders(db, event.tenant_id, "network.view"),
                  f"In service: {payload['design_name']}",
                  f"{summary['assets']} devices and {round(summary['cable_m'] / 1000, 2)} km of cable from {payload['design_name']} are now live.",
                  design, caller)


async def dispatch_pending(db: AsyncSession, limit: int = 25) -> dict[str, int]:
    """Caller commits. SKIP LOCKED supports concurrent workers; a failing event doesn't block other packages."""
    rows = (await db.execute(text("""
        SELECT * FROM handover_outbox WHERE delivered_at IS NULL AND next_attempt_at <= clock_timestamp()
        ORDER BY created_at, id LIMIT :n FOR UPDATE SKIP LOCKED
    """), {"n": min(max(limit, 1), 100)})).all()
    delivered = failed = 0
    for row in rows:
        try:
            async with db.begin_nested():
                await deliver(db, row)
                await db.execute(text("UPDATE handover_outbox SET delivered_at = clock_timestamp(), attempts = attempts + 1, last_error = NULL WHERE id = :id"),
                                 {"id": row.id})
            delivered += 1
        except Exception as exc:
            await db.execute(text("""
                UPDATE handover_outbox SET attempts = attempts + 1, last_error = :err,
                    next_attempt_at = clock_timestamp() + interval '1 minute' WHERE id = :id
            """), {"id": row.id, "err": type(exc).__name__[:100]})
            failed += 1
    return {"delivered": delivered, "failed": failed}
