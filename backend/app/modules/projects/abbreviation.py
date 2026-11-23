# ============================================================
# OPSYN — app/modules/projects/abbreviation.py
# Chunk C.9 (user, 2026-11-21): a project's abbreviation identifies
# its devices (FAT-KKO-0001), like the auto run's project tag.
#   - optional; 2-10 capital letters or digits (typed in any case)
#   - unique within the organisation while the project holds it: a
#     second project typing it is told it already exists (the database's
#     partial unique index refuses it too, so concurrent creates can't
#     both win)
#   - freed once all of the project's designs are handed over: the value
#     stays on the project as history, another project may then use it
#   - nothing to do with BOQ or package numbers (they keep the ticket
#     number)
# ============================================================

from __future__ import annotations

import re
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

PATTERN = re.compile(r"^[A-Z0-9]{2,10}$")
RULE = "2 to 10 letters or digits, no spaces or symbols"
# Designs that no longer count towards "all handed over": they will never be built
NOT_BUILDING = ("REJECTED", "SUPERSEDED")


def normalise(value: Any) -> str | None:
    """The stored form: trimmed and in capitals; blank is no abbreviation."""
    if value is None:
        return None
    v = str(value).strip().upper()
    return v or None


def check(value: Any) -> str | None:
    v = normalise(value)
    if v is not None and not PATTERN.match(v):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"The abbreviation must be {RULE}.")
    return v


async def holder(db: AsyncSession, tid: Any, value: str, exclude: Any = None) -> Any:
    """The project holding this abbreviation in the tenant now, if any."""
    return (await db.execute(text("""
        SELECT id, name, ticket_number FROM projects
        WHERE tenant_id = :t AND abbreviation = :v AND abbreviation_released_at IS NULL
          AND (CAST(:x AS uuid) IS NULL OR id <> CAST(:x AS uuid))
    """), {"t": tid, "v": value, "x": str(exclude) if exclude else None})).first()


def taken(value: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT,
                         {"code": "ABBREVIATION_EXISTS",
                          "message": f"The abbreviation {value} already exists in your organisation. Choose another."})


async def ensure_available(db: AsyncSession, tid: Any, value: str | None, exclude: Any = None) -> None:
    if value is not None and await holder(db, tid, value, exclude) is not None:
        raise taken(value)


async def availability(db: AsyncSession, tid: Any, raw: Any, exclude: Any = None) -> dict[str, Any]:
    """For the form, while typing: valid? free? Never refuses; it says why."""
    v = normalise(raw)
    if v is None:
        return {"value": None, "valid": True, "available": True, "message": None}
    if not PATTERN.match(v):
        return {"value": v, "valid": False, "available": False, "message": f"Use {RULE}."}
    if await holder(db, tid, v, exclude) is not None:
        return {"value": v, "valid": True, "available": False,
                "message": f"The abbreviation {v} already exists in your organisation."}
    return {"value": v, "valid": True, "available": True, "message": None}


async def held(db: AsyncSession, project_id: Any) -> str | None:
    """The abbreviation the project holds now (None when it has none or it was released)."""
    if project_id is None:
        return None
    return (await db.execute(text("""
        SELECT abbreviation FROM projects WHERE id = :p AND abbreviation_released_at IS NULL
    """), {"p": project_id})).scalar()


async def in_use(db: AsyncSession, project_id: Any, value: str) -> bool:
    """Whether the project's design devices or cables already carry codes with this abbreviation."""
    pat = f"^[A-Z0-9_]+-{re.escape(value)}-"
    return (await db.execute(text("""
        SELECT EXISTS (SELECT 1 FROM net_assets WHERE project_id = :p AND asset_code ~ :pat)
            OR EXISTS (SELECT 1 FROM net_cables WHERE project_id = :p AND asset_code ~ :pat)
    """), {"p": project_id, "pat": pat})).scalar_one()


async def release_if_handed_over(db: AsyncSession, project_id: Any) -> bool:
    """Free the abbreviation once every design of the project that is still to be built has been handed over
    (DEPLOYED). Called in the handover's transaction. True if it was released now."""
    if project_id is None:
        return False
    r = (await db.execute(text("""
        UPDATE projects p SET abbreviation_released_at = clock_timestamp()
        WHERE p.id = :p AND p.abbreviation IS NOT NULL AND p.abbreviation_released_at IS NULL
          AND EXISTS (SELECT 1 FROM designs d WHERE d.project_id = p.id AND d.status = 'DEPLOYED')
          AND NOT EXISTS (SELECT 1 FROM designs d WHERE d.project_id = p.id
                          AND d.status <> 'DEPLOYED' AND d.status <> ALL(CAST(:skip AS text[])))
        RETURNING p.id
    """), {"p": project_id, "skip": list(NOT_BUILDING)})).first()
    return r is not None

