# ============================================================
# OPSYN — app/dependencies/tenant_guard.py
# Chunk 6.1 (tenant boundary sweep): a router-level guard for routes whose path names a tenant-owned record.
#
# The tasks, activity and projects routes load a task or project by its id alone, and several of their child tables
# (task_comments, task_audit_entries, task_dependencies, project_stage_comments, ...) carry no tenant_id, so row-level
# security can't stand in for a missing filter there. Before any such route runs, the guard checks that the record
# named in the path belongs to the caller's tenant; otherwise "not found" -- the same answer as a record that does
# not exist, so another tenant's ids can't even be confirmed.
#
#   router = APIRouter(dependencies=[Depends(owned(task_id="tasks", project_id="projects"))])
# ============================================================

from __future__ import annotations

import uuid
from typing import Any, Callable

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies.auth import get_current_user

TABLES = frozenset({"tasks", "projects"})          # each has a tenant_id


def owned(**params: str) -> Callable[..., Any]:
    """A dependency: each named path parameter must be a record of that table in the caller's tenant (else 404)."""
    assert set(params.values()) <= TABLES, params

    async def guard(request: Request, db: AsyncSession = Depends(get_db), caller=Depends(get_current_user)) -> None:
        for param, table in params.items():
            raw = request.path_params.get(param)
            if raw is None:
                continue
            try:
                rid = uuid.UUID(str(raw))
            except (TypeError, ValueError):
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found") from None
            found = (await db.execute(text(f"SELECT 1 FROM {table} WHERE id = :i AND tenant_id = :t"),
                                      {"i": rid, "t": caller.tenant_id})).first()
            if found is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")

    return guard
