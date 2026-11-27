# ============================================================
# OPSYN DEPLOYMENT ASSIGNMENTS — app/modules/deployment/assignments.py
# Field collection & as-built capture, phase 3 (spec: "Assignment, duplicates and reassignment").
#
# Work is assigned by construction package, to a team (staff_profiles.team_id) or to one collector, by holders of
# fieldwork.assign (the data department). A collector holds every package assigned to them or to their team, across
# projects. Ending an assignment (reassignment) keeps access open for GRACE_HOURS: captures made before the end are
# accepted, everything arriving after it is flagged for the reviewer (phase 9 enforces the cut-off).
#
#   assign()        a team or a collector to a package in construction (an existing active one is returned)
#   end()           an assignment, with a reason; the grace window starts
#   standing()      ASSIGNED / GRACE / NONE for one user and one package -- what intake checks (phase 4)
#   item_standing() the same for the package an item was released in, refusing items outside the user's packages
#   collectors()    who may capture a package now (assigned, or in grace), for Central form access
#   my_packages()   the packages a user holds, across projects
# ============================================================

from __future__ import annotations

import datetime
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

GRACE_HOURS = 48
ASSIGNED, GRACE, NONE = "ASSIGNED", "GRACE", "NONE"

# a user's assignment rows: direct, or through the team on their staff profile
_HOLDS = """
    (pa.user_id = :u OR pa.team_id = (SELECT sp.team_id FROM staff_profiles sp WHERE sp.user_id = :u))
"""


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


async def _may_assign(db: AsyncSession, caller: Any) -> None:
    from app.modules.approval.service import can
    if not await can(db, caller, "fieldwork.assign"):
        raise _bad("Assigning field packages needs the 'fieldwork.assign' permission", status.HTTP_403_FORBIDDEN)


async def _package(db: AsyncSession, tid: uuid.UUID, deployment_id: Any, lock: bool = False) -> Any:
    row = (await db.execute(text("""
        SELECT d.id, d.design_id, d.package_number, d.status FROM deployments d
        WHERE d.tenant_id = :t AND d.id = :d""" + (" FOR UPDATE" if lock else "")),
        {"t": tid, "d": deployment_id})).first()
    if row is None:
        raise _bad("Construction package not found", status.HTTP_404_NOT_FOUND)
    return row


def _out(r: Any) -> dict[str, Any]:
    return {"id": str(r.id), "package_id": str(r.deployment_id),
            "team_id": str(r.team_id) if r.team_id else None, "team_name": getattr(r, "team_name", None),
            "user_id": str(r.user_id) if r.user_id else None, "user_name": getattr(r, "user_name", None),
            "assigned_by": str(r.assigned_by) if r.assigned_by else None, "assigned_at": r.assigned_at.isoformat(),
            "ended_at": r.ended_at.isoformat() if r.ended_at else None, "end_reason": r.end_reason,
            "grace_until": r.grace_until.isoformat() if r.grace_until else None,
            "expired_at": r.expired_at.isoformat() if r.expired_at else None,
            "access_revoked_at": r.access_revoked_at.isoformat() if r.access_revoked_at else None}


_LIST = """
    SELECT pa.*, t.name AS team_name, u.username AS user_name
    FROM package_assignments pa
    LEFT JOIN teams t ON t.id = pa.team_id
    LEFT JOIN users u ON u.id = pa.user_id
"""


async def listing(db: AsyncSession, tid: uuid.UUID, deployment_id: Any) -> list[dict[str, Any]]:
    await _package(db, tid, deployment_id)
    rows = (await db.execute(text(_LIST + " WHERE pa.tenant_id = :t AND pa.deployment_id = :d "
                                          "ORDER BY pa.ended_at IS NOT NULL, pa.assigned_at DESC"),
                             {"t": tid, "d": deployment_id})).all()
    return [_out(r) for r in rows]


async def assign(db: AsyncSession, tid: uuid.UUID, caller: Any, deployment_id: Any, *, team_id: Any = None,
                 user_id: Any = None) -> dict[str, Any]:
    from app.modules.approval.service import holders
    from app.modules.design import audit
    await _may_assign(db, caller)
    pkg = await _package(db, tid, deployment_id, lock=True)        # another tenant's package: 404 before anything else
    if (team_id is None) == (user_id is None):
        raise _bad("Assign a package to a team or to one collector")
    if pkg.status != "IN_PROGRESS":
        raise _bad(f"{pkg.package_number} is {pkg.status.lower()}: only packages in construction are assigned",
                   status.HTTP_409_CONFLICT)
    if team_id is not None:
        if (await db.execute(text("SELECT 1 FROM teams WHERE id = :i AND tenant_id = :t"),
                             {"i": team_id, "t": tid})).first() is None:
            raise _bad("Team not found", status.HTTP_404_NOT_FOUND)
    else:
        user = (await db.execute(text("SELECT id FROM users WHERE id = :u AND tenant_id = :t AND coalesce(is_active, true)"),
                                 {"u": user_id, "t": tid})).first()
        if user is None:
            raise _bad("Collector not found", status.HTTP_404_NOT_FOUND)
        if user.id not in await holders(db, tid, "asbuilt.capture"):
            raise _bad("That person can't capture as-built data (no 'asbuilt.capture' permission)", status.HTTP_409_CONFLICT)
    holder = "team_id" if team_id is not None else "user_id"
    existing = (await db.execute(text(_LIST + f" WHERE pa.deployment_id = :d AND pa.{holder} = :h AND pa.ended_at IS NULL"),
                                 {"d": pkg.id, "h": team_id if team_id is not None else user_id})).first()
    if existing is not None:
        return {**_out(existing), "reused": True}
    rid = (await db.execute(text(f"""
        INSERT INTO package_assignments (tenant_id, deployment_id, {holder}, assigned_by)
        VALUES (:t, :d, :h, :by) RETURNING id
    """), {"t": tid, "d": pkg.id, "h": team_id if team_id is not None else user_id, "by": caller.id})).scalar_one()
    row = (await db.execute(text(_LIST + " WHERE pa.id = :i"), {"i": rid})).one()
    await audit.summary(db, tid, pkg.design_id, "package_assigned", caller, None,
                        {"package": pkg.package_number, "team_id": str(team_id) if team_id else None,
                         "user_id": str(user_id) if user_id else None})
    return {**_out(row), "reused": False}


async def end(db: AsyncSession, tid: uuid.UUID, caller: Any, assignment_id: Any, reason: str | None) -> dict[str, Any]:
    from app.modules.design import audit
    await _may_assign(db, caller)
    why = (reason or "").strip()
    if not why:
        raise _bad("Say why the assignment ends (for example, who takes the package over)")
    row = (await db.execute(text("SELECT * FROM package_assignments WHERE id = :i AND tenant_id = :t FOR UPDATE"),
                            {"i": assignment_id, "t": tid})).first()
    if row is None:
        raise _bad("Assignment not found", status.HTTP_404_NOT_FOUND)
    if row.ended_at is not None:
        raise _bad("This assignment has already ended", status.HTTP_409_CONFLICT)
    await db.execute(text("""
        WITH t AS (SELECT clock_timestamp() AS now)          -- one instant: the window is exactly GRACE_HOURS
        UPDATE package_assignments SET ended_at = t.now, ended_by = :by, end_reason = :why,
               grace_until = t.now + make_interval(hours => :h)
        FROM t WHERE id = :i
    """), {"i": row.id, "by": caller.id, "why": why[:1000], "h": GRACE_HOURS})
    pkg = await _package(db, tid, row.deployment_id)
    await audit.summary(db, tid, pkg.design_id, "package_assignment_ended", caller, None,
                        {"package": pkg.package_number, "assignment": str(row.id), "reason": why[:1000]})
    out = (await db.execute(text(_LIST + " WHERE pa.id = :i"), {"i": row.id})).one()
    # ODK Collect can't show a custom message: Opsyn tells the collectors (in-app and email, decision D6)
    until = out.grace_until.strftime("%d %b %Y %H:%M UTC")
    await tell(db, tid, await holders_of(db, out), f"Package {pkg.package_number} reassigned",
               f"You no longer hold {pkg.package_number} ({why[:300]}). Your ODK access stays open until {until}: "
               f"send what you captured before now. Anything sent later goes to the reviewer marked "
               f"\"submitted after reassignment\"; after {until} it is refused.", caller)
    return _out(out)


async def holders_of(db: AsyncSession, row: Any) -> list[uuid.UUID]:
    """The people an assignment row covers: its collector, or its team's members."""
    if row.user_id is not None:
        return [row.user_id]
    return list((await db.execute(text("SELECT user_id FROM staff_profiles WHERE team_id = :t"),
                                  {"t": row.team_id})).scalars())


async def tell(db: AsyncSession, tid: uuid.UUID, users: list[Any], title: str, body: str, sender: Any = None) -> None:
    """In-app notification and an email for each person (the email is queued; a mail outage never blocks the change)."""
    import structlog

    from app.modules.notifications.service import NotificationService, send_plain_email
    svc = NotificationService()
    for uid in {u for u in users if u}:
        await svc.create_notification(db, str(uid), "field_assignment", title, body,
                                      action_url="/field-collection/my-packages", tenant_id=str(tid),
                                      notification_category="field_assignment",
                                      sender_id=str(sender.id) if getattr(sender, "id", None) else None)
        email = (await db.execute(text("SELECT email FROM users WHERE id = :u"), {"u": uid})).scalar()
        if email:
            try:
                send_plain_email.apply_async((email, title, body), retry=False)
            except Exception as exc:                                   # broker down: the in-app notice stands
                structlog.get_logger().warning("field_assignment_email_not_queued", error=type(exc).__name__)


async def expire(db: AsyncSession, now: datetime.datetime | None = None) -> int:
    """The grace-window sweep (phase 9; Celery beat, system role, every tenant): windows that closed are marked
    expired and their collectors told. Captures were already refused from the window's end (standing NONE); Central
    access is removed by the next access sync of the package (capture_publication.sync_access)."""
    rows = (await db.execute(text("""
        UPDATE package_assignments SET expired_at = clock_timestamp()
        WHERE expired_at IS NULL AND grace_until IS NOT NULL
          AND grace_until <= coalesce(CAST(:now AS timestamptz), clock_timestamp())
        RETURNING id, tenant_id, deployment_id, user_id, team_id
    """), {"now": now})).all()
    for r in rows:
        number = (await db.execute(text("SELECT package_number FROM deployments WHERE id = :d"),
                                   {"d": r.deployment_id})).scalar()
        await tell(db, r.tenant_id, await holders_of(db, r), f"Access to {number} closed",
                   f"The 48-hour window after {number} was reassigned has ended: its ODK form is no longer yours and "
                   f"anything sent for it is refused.")
    return len(rows)


async def standing(db: AsyncSession, user_id: Any, deployment_id: Any,
                   at: datetime.datetime | None = None) -> dict[str, Any]:
    """Whether this user may capture this package: ASSIGNED, GRACE (ended, window open; `ended_at` is when) or NONE."""
    rows = (await db.execute(text(f"""
        SELECT pa.ended_at, pa.grace_until FROM package_assignments pa
        WHERE pa.deployment_id = :d AND {_HOLDS}
          AND (pa.ended_at IS NULL OR pa.grace_until > coalesce(CAST(:at AS timestamptz), clock_timestamp()))
    """), {"d": deployment_id, "u": user_id, "at": at})).all()
    if any(r.ended_at is None for r in rows):
        return {"standing": ASSIGNED, "ended_at": None, "grace_until": None}
    if rows:
        last = max(rows, key=lambda r: r.ended_at)
        return {"standing": GRACE, "ended_at": last.ended_at, "grace_until": last.grace_until}
    return {"standing": NONE, "ended_at": None, "grace_until": None}


async def item_standing(db: AsyncSession, user_id: Any, design_id: Any, asset_id: Any) -> dict[str, Any]:
    """The standing for the package a box was released in; a box outside the user's packages is refused."""
    dep = (await db.execute(text("""
        SELECT deployment_id FROM net_assets WHERE id = :a AND design_id = :d AND deleted_at IS NULL
    """), {"a": asset_id, "d": design_id})).scalar()
    if dep is None:
        raise _bad("That item is not released in any package", status.HTTP_404_NOT_FOUND)
    out = await standing(db, user_id, dep)
    if out["standing"] == NONE:
        raise _bad("That item belongs to a package not assigned to you", status.HTTP_403_FORBIDDEN)
    return {**out, "package_id": dep}


async def collectors(db: AsyncSession, deployment_id: Any) -> list[uuid.UUID]:
    """Users who may capture this package now: assigned directly or by team, or still in a grace window."""
    return list((await db.execute(text("""
        SELECT DISTINCT u.id FROM package_assignments pa
        JOIN users u ON u.id = pa.user_id
                     OR u.id IN (SELECT sp.user_id FROM staff_profiles sp WHERE sp.team_id = pa.team_id)
        WHERE pa.deployment_id = :d AND coalesce(u.is_active, true)
          AND (pa.ended_at IS NULL OR pa.grace_until > clock_timestamp())
    """), {"d": deployment_id})).scalars())


async def my_packages(db: AsyncSession, tid: uuid.UUID, user_id: Any) -> list[dict[str, Any]]:
    rows = (await db.execute(text(f"""
        SELECT d.id, d.package_number, d.label, g.id AS design_id, g.name AS design_name, p.id AS project_id,
               p.name AS project_name, bool_or(pa.ended_at IS NULL) AS assigned, max(pa.grace_until) AS grace_until,
               (SELECT count(*) FROM net_assets a WHERE a.deployment_id = d.id AND a.deleted_at IS NULL
                  AND a.asset_type IN ('FDT', 'FAT', 'CLOSURE', 'POLE', 'HANDHOLE')) AS items,
               (SELECT count(*) FROM net_assets a WHERE a.deployment_id = d.id AND a.deleted_at IS NULL
                  AND a.asset_type IN ('FDT', 'FAT', 'CLOSURE', 'POLE', 'HANDHOLE')
                  AND a.capture_status IS NOT NULL) AS captured
        FROM package_assignments pa
        JOIN deployments d ON d.id = pa.deployment_id
        JOIN designs g ON g.id = d.design_id
        JOIN projects p ON p.id = g.project_id
        WHERE pa.tenant_id = :t AND d.status = 'IN_PROGRESS' AND {_HOLDS}
          AND (pa.ended_at IS NULL OR pa.grace_until > clock_timestamp())
        GROUP BY d.id, g.id, p.id
        ORDER BY p.name, d.package_number
    """), {"t": tid, "u": user_id})).all()
    return [{"package_id": str(r.id), "package_number": r.package_number, "label": r.label,
             "design_id": str(r.design_id), "design_name": r.design_name, "project_id": str(r.project_id),
             "project_name": r.project_name, "standing": ASSIGNED if r.assigned else GRACE,
             "grace_until": None if r.assigned else r.grace_until.isoformat(),
             "items": r.items, "captured": r.captured} for r in rows]
