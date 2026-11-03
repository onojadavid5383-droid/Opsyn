"""
POST /user-scopes against a real database.

The handler never set tenant_id, so every grant failed (NOT NULL, and RLS
under opsyn_app) and a Manager could never be given a department. A grant must
land in the caller's tenant and refuse references into another tenant. The
test session is the owner role (no RLS), so the handler's own tenant checks
are what is exercised here.
"""

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.modules.all_modules import AssignScopeRequest, UserScope, grant_scope
from tests.integration.test_staff_tenant_scoping import _make_tenant, db  # noqa: F401


@pytest.fixture
async def tenants(db):  # noqa: F811
    return await _make_tenant(db, "alpha"), await _make_tenant(db, "beta")


def _req(user, ref, scope_type="department"):
    return AssignScopeRequest(user_id=user.id, scope_type=scope_type, scope_reference_id=ref)


async def test_grant_lands_in_callers_tenant(db, tenants):  # noqa: F811
    a, _ = tenants
    result = await grant_scope(_req(a["staff"], a["dept"].id), db, a["admin"])
    scope = (await db.execute(
        select(UserScope).where(UserScope.id == uuid.UUID(result["data"]["id"])))).scalar_one()
    assert scope.tenant_id == a["tenant"].id
    assert scope.user_id == a["staff"].id
    assert scope.scope_reference_id == a["dept"].id
    assert scope.granted_by == a["admin"].id


async def test_cannot_grant_scope_to_other_tenants_user(db, tenants):  # noqa: F811
    a, b = tenants
    with pytest.raises(HTTPException) as exc:
        await grant_scope(_req(b["staff"], a["dept"].id), db, a["admin"])
    assert exc.value.status_code == 404


async def test_cannot_point_scope_at_other_tenants_department(db, tenants):  # noqa: F811
    a, b = tenants
    with pytest.raises(HTTPException) as exc:
        await grant_scope(_req(a["staff"], b["dept"].id), db, a["admin"])
    assert exc.value.status_code == 404


async def test_unknown_scope_type_rejected(db, tenants):  # noqa: F811
    a, _ = tenants
    with pytest.raises(HTTPException) as exc:
        await grant_scope(_req(a["staff"], a["dept"].id, "planet"), db, a["admin"])
    assert exc.value.status_code == 422
