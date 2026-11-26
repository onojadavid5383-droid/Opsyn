# ============================================================
# OPSYN DEPLOYMENT FIELD PROGRESS — app/modules/deployment/field_progress.py
# Field collection & as-built capture, phase 10 (spec: "Team leads see progress across every project under them").
#
# Captured vs proposed, per street, per package and per project, for the packages in construction a person may see:
#   a field team lead      the packages assigned (now, or in a grace window) to a team they lead
#   a reviewer / approver  every package in construction (asbuilt.review, asbuilt.approve_design, fieldwork.assign)
#   anyone else            refused
# Counts are boxes (FDT, FAT, closure, pole, handhole) on the street where they sit:
#   proposed      released boxes (added ones are not proposed)
#   captured      with an accepted capture: installed, adjusted or not installed
#   not_installed / added   of those
#   waiting       captures awaiting review
# ============================================================

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

BOX_TYPES = ("FDT", "FAT", "CLOSURE", "POLE", "HANDHOLE")
SEE_ALL = ("asbuilt.review", "asbuilt.approve_design", "fieldwork.assign")


async def scope(db: AsyncSession, tid: uuid.UUID, caller: Any) -> tuple[str, list[uuid.UUID] | None]:
    """('all', None) or ('teams', the package ids under the caller's teams); refused for anyone else."""
    from app.modules.approval.service import can
    for feature in SEE_ALL:
        if await can(db, caller, feature):
            return "all", None
    led = (await db.execute(text("SELECT id FROM teams WHERE tenant_id = :t AND lead_user_id = :u"),
                            {"t": tid, "u": caller.id})).scalars().all()
    if not led:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Field progress is for team leads, reviewers and approvers")
    packages = (await db.execute(text("""
        SELECT DISTINCT deployment_id FROM package_assignments
        WHERE team_id = ANY(:teams) AND (ended_at IS NULL OR grace_until > clock_timestamp())
    """), {"teams": list(led)})).scalars().all()
    return "teams", list(packages)


def _zero() -> dict[str, int]:
    return {"proposed": 0, "captured": 0, "not_installed": 0, "added": 0, "waiting": 0}


def _add(into: dict[str, int], r: Any) -> None:
    for k in ("proposed", "captured", "not_installed", "added", "waiting"):
        into[k] += getattr(r, k)


async def progress(db: AsyncSession, tid: uuid.UUID, caller: Any) -> dict[str, Any]:
    seen, packages = await scope(db, tid, caller)
    rows = (await db.execute(text("""
        SELECT p.id AS project_id, p.name AS project_name, d.id AS package_id, d.package_number, d.label,
               g.id AS design_id, g.name AS design_name, a.street,
               count(*) FILTER (WHERE a.capture_status IS DISTINCT FROM 'ADDED') AS proposed,
               count(*) FILTER (WHERE a.capture_status IN ('INSTALLED', 'ADJUSTED', 'NOT_INSTALLED')) AS captured,
               count(*) FILTER (WHERE a.capture_status = 'NOT_INSTALLED') AS not_installed,
               count(*) FILTER (WHERE a.capture_status = 'ADDED') AS added,
               (SELECT count(*) FROM field_submissions s JOIN net_assets t ON t.id = s.target_id
                WHERE s.deployment_id = d.id AND s.kind = 'ASBUILT_CAPTURE' AND s.status = 'SUBMITTED'
                  AND t.street IS NOT DISTINCT FROM a.street) AS waiting
        FROM deployments d
        JOIN designs g ON g.id = d.design_id
        JOIN projects p ON p.id = g.project_id
        JOIN net_assets a ON a.deployment_id = d.id AND a.deleted_at IS NULL AND a.asset_type = ANY(:types)
        WHERE d.tenant_id = :t AND d.status = 'IN_PROGRESS'
          AND (CAST(:all AS boolean) OR d.id = ANY(CAST(:pkgs AS uuid[])))
        GROUP BY p.id, d.id, g.id, a.street
        ORDER BY p.name, d.package_number, a.street NULLS LAST
    """), {"t": tid, "types": list(BOX_TYPES), "all": seen == "all", "pkgs": packages or []})).all()
    # captures of added boxes not placed yet have no item: count them on their package
    unplaced = dict((await db.execute(text("""
        SELECT s.deployment_id, count(*) FROM field_submissions s
        WHERE s.tenant_id = :t AND s.kind = 'ASBUILT_CAPTURE' AND s.target_id IS NULL AND s.status = 'SUBMITTED'
        GROUP BY 1
    """), {"t": tid})).all())
    projects: dict[Any, dict[str, Any]] = {}
    for r in rows:
        proj = projects.setdefault(r.project_id, {"project_id": str(r.project_id), "project_name": r.project_name,
                                                  "totals": _zero(), "packages": {}})
        pkg = proj["packages"].setdefault(r.package_id, {
            "package_id": str(r.package_id), "package_number": r.package_number, "label": r.label,
            "design_id": str(r.design_id), "design_name": r.design_name, "totals": _zero(), "streets": []})
        pkg["streets"].append({"street": r.street, "proposed": r.proposed, "captured": r.captured,
                               "not_installed": r.not_installed, "added": r.added, "waiting": r.waiting})
        _add(pkg["totals"], r)
        _add(proj["totals"], r)
    out = []
    for proj in projects.values():
        pkgs = list(proj["packages"].values())
        for p in pkgs:
            extra = unplaced.get(uuid.UUID(p["package_id"]), 0)
            p["totals"]["waiting"] += extra
            proj["totals"]["waiting"] += extra
        out.append({**proj, "packages": pkgs})
    return {"scope": seen, "projects": out}
