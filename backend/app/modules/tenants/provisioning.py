# ============================================================
# OPSYN TENANT PROVISIONING — app/modules/tenants/provisioning.py
# Creates an organisation and its first Admin. Shared by the
# platform-admin endpoint (POST /auth/register-tenant) and the
# operator bootstrap command (scripts/create_platform_admin.py),
# so the two can never provision differently.
#
# Runs on the system session (cross-tenant uniqueness checks; the
# new tenant has no RLS context yet). Never issues a session for
# the new admin: whoever provisions a tenant must not end up
# holding that tenant's credentials -- the new admin signs in with
# their own password. The caller commits.
# ============================================================

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.modules.staff.models import StaffProfile, User
from app.modules.tenants.models import Tenant
from app.modules.tenants.setup_service import apply_fttx_template


@dataclass
class ProvisionedTenant:
    tenant: Tenant
    admin: User


async def provision_tenant(
    db: AsyncSession, *, org_name: str, slug: str,
    first_name: str, last_name: str, email: str, password: str,
) -> ProvisionedTenant:
    if (await db.execute(select(Tenant.id).where(Tenant.slug == slug))).first():
        raise HTTPException(status_code=409, detail="Organisation slug already taken.")
    if (await db.execute(select(User.id).where(User.email == email))).first():
        raise HTTPException(status_code=409, detail="Email address already registered.")

    tenant = Tenant(id=uuid.uuid4(), name=org_name, slug=slug, plan="starter",
                    is_active=True, settings={})
    db.add(tenant)
    await db.flush()

    # The template needs the admin's id before the user row exists.
    admin_id = uuid.uuid4()
    await apply_fttx_template(db, tenant.id, admin_id)

    admin_role_row = (await db.execute(text(
        "SELECT id FROM roles WHERE tenant_id = :tid AND name = 'Admin' LIMIT 1"
    ), {"tid": tenant.id})).first()
    if not admin_role_row:
        raise HTTPException(status_code=500, detail="Role seeding failed.")
    mgmt_dept_row = (await db.execute(text(
        "SELECT id FROM departments WHERE tenant_id = :tid AND name = 'Management' LIMIT 1"
    ), {"tid": tenant.id})).first()

    admin = User(
        id=admin_id, tenant_id=tenant.id,
        username=f"{first_name.lower()}.{last_name.lower()}", email=email,
        password_hash=hash_password(password), role_id=admin_role_row[0], is_active=True,
    )
    db.add(admin)
    await db.flush()

    if mgmt_dept_row:
        db.add(StaffProfile(
            id=uuid.uuid4(), user_id=admin_id, tenant_id=tenant.id,
            staff_code=f"ADM-{str(tenant.id)[:8].upper()}",
            first_name=first_name, last_name=last_name,
            department_id=mgmt_dept_row[0], created_by=admin_id,
        ))
        await db.flush()

    return ProvisionedTenant(tenant=tenant, admin=admin)
