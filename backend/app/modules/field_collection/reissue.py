"""Forms filled before an App User replacement (26C-L finding): which earlier assignment references a reissued
assignment also accepts.

Collect keeps forms that were filled or saved before a replacement; after the collector scans the new setup code
they are sent by the NEW App User but still name the OLD assignment. A reissued assignment accepts such a reference
only when all of these hold (user decision 25 Nov: automatic, strict):
- the submission comes from this assignment's App User (the submitter filter is unchanged elsewhere);
- that App User's identity replaced, through Opsyn's recorded replace chain, the App User the old assignment used;
- the old assignment is for the same collector, asset (target), connection and published form version.
The old assignment itself never captures these submissions: it accepts only its own (revoked) App User.
No schema change: the chain is fc_inbox.collector_identities.replaces.
"""
from sqlalchemy import text

MAX_PREDECESSORS = 20


async def previous_references(db, item) -> tuple[str, ...]:
    """Earlier assignment ids this work item accepts as a reported reference (never its own id)."""
    if not await db.scalar(text("SELECT to_regclass('fc_inbox.collector_identities') IS NOT NULL")):
        return ()
    rows = (await db.execute(text('''WITH RECURSIVE chain AS (
            SELECT i.id, i.replaces, i.central_actor_id, 0 AS depth FROM fc_inbox.collector_identities i
            WHERE i.tenant_id=:t AND i.connection_id=:c AND i.user_id=:u AND i.central_actor_id=:a
          UNION ALL
            SELECT p.id, p.replaces, p.central_actor_id, chain.depth + 1 FROM fc_inbox.collector_identities p
            JOIN chain ON p.id=chain.replaces
            WHERE p.tenant_id=:t AND p.connection_id=:c AND p.user_id=:u AND chain.depth < :limit)
        SELECT w.id::text FROM fc_inbox.work_items w
        WHERE w.tenant_id=:t AND w.connection_id=:c AND w.target_id=:target AND w.assigned_user_id=:u
          AND w.form_id=:f AND w.form_version=:v AND w.id<>:self
          AND w.central_actor_id IN (SELECT central_actor_id FROM chain WHERE depth > 0 AND central_actor_id IS NOT NULL)
        ORDER BY w.id LIMIT :limit'''),
        {'t': item['tenant_id'], 'c': item['connection_id'], 'u': item['assigned_user_id'], 'a': item['central_actor_id'],
         'target': item['target_id'], 'f': item['form_id'], 'v': item['form_version'], 'self': item['id'],
         'limit': MAX_PREDECESSORS})).scalars().all()
    return tuple(rows)
