#!/usr/bin/env python3
# ============================================================
# OPSYN — scripts/create_e2e_user.py
# The account the browser (Playwright) journeys log in as, in a dev or
# test database: e2e.engineer, Admin (level 5) of the target tenant (default
# the Development Tenant, where the FTTx reference fixture lives), with a
# staff profile in an "E2E Engineering" department (created if missing).
#
# The password is never printed. It is OPSYN_E2E_PASSWORD when set, else a
# random one; either way it is written only to the credentials file
# (OPSYN_E2E_CREDENTIALS, default .e2e-credentials.json beside this
# backend -- gitignored), which frontend/e2e reads. Re-running keeps an
# existing account and its password unless OPSYN_E2E_PASSWORD is given or
# the credentials file is missing (then the password is rotated).
#
# Usage: python -m scripts.create_e2e_user
# ============================================================

from __future__ import annotations

import asyncio
import json
import os
import secrets
import sys
import uuid
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

TENANT = uuid.UUID(os.environ.get("OPSYN_E2E_TENANT", "00000000-0000-0000-0000-000000000001"))
# A second account (chunk 4.3, DC-38: the FINAL inspection must be recorded by someone other than the acceptor) is the
# same script with OPSYN_E2E_USERNAME / OPSYN_E2E_EMAIL / OPSYN_E2E_NAME / OPSYN_E2E_CODE / OPSYN_E2E_CREDENTIALS set,
# e.g. e2e.inspector, written to .e2e-inspector-credentials.json (gitignored).
USERNAME = os.environ.get("OPSYN_E2E_USERNAME", "e2e.engineer")
EMAIL = os.environ.get("OPSYN_E2E_EMAIL", "e2e.engineer@opsyn.ng")   # a reserved domain (.local) fails the API's email validation
LAST_NAME = os.environ.get("OPSYN_E2E_NAME", "Engineer")
STAFF_CODE = os.environ.get("OPSYN_E2E_CODE", "E2E-001")
DEPARTMENT = "E2E Engineering"
CREDENTIALS = Path(os.environ.get("OPSYN_E2E_CREDENTIALS", Path(__file__).resolve().parent.parent / ".e2e-credentials.json"))


async def main() -> None:
    import main as _app  # noqa: F401 — registers every ORM mapper
    from sqlalchemy import select

    from app.core.database import SystemSessionLocal
    from app.core.security import hash_password
    from app.modules.all_modules import Role
    from app.modules.organisation.models import Department
    from app.modules.staff.models import StaffProfile, User
    from scripts._guard import ensure_seed_allowed

    ensure_seed_allowed("create_e2e_user")
    given = os.environ.get("OPSYN_E2E_PASSWORD")
    async with SystemSessionLocal() as db:
        role = (await db.execute(select(Role).where(Role.tenant_id == TENANT, Role.level == 5))).scalars().first()
        if role is None:
            sys.exit(f"create_e2e_user: tenant {TENANT} has no level-5 role")
        dept = (await db.execute(select(Department).where(Department.tenant_id == TENANT,
                                                          Department.name == DEPARTMENT))).scalars().first()
        if dept is None:
            dept = Department(name=DEPARTMENT, tenant_id=TENANT)
            db.add(dept)
            await db.flush()
        user = (await db.execute(select(User).where(User.username == USERNAME, User.tenant_id == TENANT))).scalars().first()
        clash = (await db.execute(select(User).where(User.email == EMAIL))).scalars().first()
        if clash is not None and clash is not user:
            sys.exit(f"create_e2e_user: {EMAIL} belongs to another account; refusing to take it over")
        if user is not None:
            user.email = EMAIL
        password = None
        if user is None:
            password = given or secrets.token_urlsafe(24)
            user = User(tenant_id=TENANT, username=USERNAME, email=EMAIL, password_hash=hash_password(password),
                        role_id=role.id, is_active=True)
            db.add(user)
            await db.flush()
            db.add(StaffProfile(user_id=user.id, tenant_id=TENANT, staff_code=STAFF_CODE, first_name="E2E",
                                last_name=LAST_NAME, job_title="Browser test account", department_id=dept.id,
                                status="active", employment_type="permanent", joined_at=date.today(),
                                created_by=user.id))
            state = "created"
        else:
            user.is_active, user.role_id = True, role.id
            if given or not CREDENTIALS.exists():
                password = given or secrets.token_urlsafe(24)
                user.password_hash = hash_password(password)
            state = "updated"
        await db.commit()
    if password is not None:
        CREDENTIALS.write_text(json.dumps({"email": EMAIL, "password": password}), encoding="utf-8")
        try:
            os.chmod(CREDENTIALS, 0o600)
        except OSError:
            pass
    print(f"E2E account {state}: {EMAIL} (tenant {TENANT}); credentials file: {CREDENTIALS.name}"
          + ("" if password is not None else " (unchanged)"))


if __name__ == "__main__":
    asyncio.run(main())
