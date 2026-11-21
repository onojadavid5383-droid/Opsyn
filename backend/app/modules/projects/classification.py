# ============================================================
# OPSYN — app/modules/projects/classification.py
# Chunk C.3 (classification addendum, DC-28): which projects are ENGINEERING
# projects (listed under Engineering › Projects) and which are task-workflow
# projects (listed under Tasks).
#
#   engineering = project_type in ENGINEERING_TYPES  OR  the project owns a design
#
# A computed rule, not a stored column: nothing is reclassified (DC-4 as
# amended), and a project becomes engineering the moment it gets a design.
# ============================================================

from __future__ import annotations

from sqlalchemy import ColumnElement, exists, or_, select

from app.modules.projects.models import Project

ENGINEERING_TYPES: tuple[str, ...] = ("infrastructure", "cable_upgrade", "olt_installation")
CATEGORIES: tuple[str, ...] = ("engineering", "tasks")


def owns_design() -> ColumnElement[bool]:
    from app.modules.design.models import Design   # local: design imports projects
    return exists(select(Design.id).where(Design.project_id == Project.id, Design.tenant_id == Project.tenant_id))


def is_engineering() -> ColumnElement[bool]:
    return or_(Project.project_type.in_(ENGINEERING_TYPES), owns_design())


def category_filter(category: str) -> ColumnElement[bool]:
    if category not in CATEGORIES:
        raise ValueError(f"category must be one of {CATEGORIES}")
    return is_engineering() if category == "engineering" else ~is_engineering()
