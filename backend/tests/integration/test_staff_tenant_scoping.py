"""
Staff service tenant scoping, against a real database.

Two tenants are built side by side; an Admin of tenant A must not be able to
list, read, change or delete tenant B's staff, nor point an A profile at B's
roles/departments. Each test runs inside an outer transaction that is rolled
back, so the service's own commit() only releases a savepoint.
"""

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.all_modules import Role
from app.modules.organisation.models import Department
from app.modules.staff.models import StaffProfile, User
from app.modules.staff.schemas import UpdateStaffRequest
from app.modules.staff.service import staff_service
from app.modules.tenants.models import Tenant


@pytest.fixture
async def db(db_engine):
    async with db_engine.connect() as conn:
        outer = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False,
                               join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()


async def _make_tenant(db: AsyncSession, label: str) -> dict:
    tag = uuid.uuid4().hex[:8]
    tenant = Tenant(id=uuid.uuid4(), name=f"{label} {tag}", slug=f"{label}-{tag}",
                    plan="starter", is_active=True, settings={})
    db.add(tenant)
    await db.flush()
    admin_role = Role(tenant_id=tenant.id, name="Admin", level=5, is_system_role=True)
    staff_role = Role(tenant_id=tenant.id, name="Staff", level=1, is_system_role=True)
    dept = Department(tenant_id=tenant.id, name=f"Ops {tag}")
    db.add_all([admin_role, staff_role, dept])
    await db.flush()

    users = {}
    for kind, role in (("admin", admin_role), ("staff", staff_role)):
        user = User(tenant_id=tenant.id, username=f"{kind}-{tag}",
                    email=f"{kind}-{tag}@{label}.test", password_hash="x",
                    role_id=role.id, is_active=True)
        db.add(user)
        await db.flush()
        db.add(StaffProfile(tenant_id=tenant.id, user_id=user.id,
                            staff_code=f"{kind[:3].upper()}-{tag}", first_name=kind,
                            last_name=label, department_id=dept.id, created_by=user.id))
        users[kind] = user
    await db.flush()
    caller = (await db.execute(
        select(User).where(User.id == users["admin"].id)
        .options(selectinload(User.role), selectinload(User.staff_profile),
                 selectinload(User.scopes))
    )).scalar_one()
    return {"tenant": tenant, "admin": caller, "staff": users["staff"],
            "staff_role": staff_role, "dept": dept}


@pytest.fixture
async def tenants(db):
    return await _make_tenant(db, "alpha"), await _make_tenant(db, "beta")


async def test_list_returns_only_callers_tenant(db, tenants):
    a, b = tenants
    result = await staff_service.list(db, a["admin"], size=100)
    ids = {item["id"] for item in result["items"]}
    assert str(a["staff"].id) in ids
    assert str(b["staff"].id) not in ids
    assert str(b["admin"].id) not in ids


@pytest.mark.parametrize("action", ["get", "update_status", "delete", "update"])
async def test_other_tenants_staff_is_not_found(db, tenants, action):
    a, b = tenants
    target = b["staff"].id
    calls = {
        "get":           lambda: staff_service.get(db, target, a["admin"]),
        "update_status": lambda: staff_service.update_status(db, target, "suspended", a["admin"]),
        "delete":        lambda: staff_service.delete(db, target, a["admin"]),
        "update":        lambda: staff_service.update(db, target, UpdateStaffRequest(job_title="x"),
                                                      a["admin"]),
    }
    with pytest.raises(HTTPException) as exc:
        await calls[action]()
    assert exc.value.status_code == 404


@pytest.mark.parametrize("field", ["role_id", "department_id", "manager_user_id"])
async def test_update_rejects_references_into_other_tenant(db, tenants, field):
    a, b = tenants
    foreign = {"role_id": b["staff_role"].id, "department_id": b["dept"].id,
               "manager_user_id": b["admin"].id}[field]
    with pytest.raises(HTTPException) as exc:
        await staff_service.update(db, a["staff"].id, UpdateStaffRequest(**{field: foreign}),
                                   a["admin"])
    assert exc.value.status_code == 422
    assert exc.value.detail == f"Invalid {field}."


async def test_update_within_own_tenant_still_works(db, tenants):
    a, _ = tenants
    out = await staff_service.update(db, a["staff"].id,
                                     UpdateStaffRequest(job_title="Splicer"), a["admin"])
    assert out["staff_profile"]["job_title"] == "Splicer"
