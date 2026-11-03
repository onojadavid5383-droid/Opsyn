"""
End-to-end tenant isolation as the restricted application role.

Everything else in the suite connects as a superuser, which skips RLS. These
tests connect as opsyn_app (migration 0108) through the same session machinery
the API uses, so they prove the database backstop itself: a query that forgets
its tenant filter still sees only the current tenant, and no tenant sees nothing.

Set OPSYN_TEST_APP_DATABASE_URL to an opsyn_app connection string to run them.
"""

import os
import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core import database
from app.core.config import settings
from app.core.context import tenant_scope
from app.modules.all_modules import Role
from app.modules.staff.models import User
from app.modules.tenants.models import Tenant

APP_URL = os.environ.get("OPSYN_TEST_APP_DATABASE_URL")
pytestmark = pytest.mark.skipif(not APP_URL, reason="OPSYN_TEST_APP_DATABASE_URL not set")


@pytest.fixture
async def app_session_factory():
    engine = create_async_engine(APP_URL, poolclass=NullPool)
    yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def two_tenants(db_engine):
    """Committed rows (the app-role connection cannot see an open transaction),
    removed again afterwards through the superuser connection."""
    factory = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    ids = []
    async with factory() as db:
        for label in ("alpha", "beta"):
            tag = uuid.uuid4().hex[:8]
            tenant = Tenant(id=uuid.uuid4(), name=f"{label} {tag}", slug=f"{label}-{tag}",
                            plan="starter", is_active=True, settings={})
            db.add(tenant)
            await db.flush()
            role = Role(tenant_id=tenant.id, name="Staff", level=1, is_system_role=True)
            db.add(role)
            await db.flush()
            user = User(tenant_id=tenant.id, username=f"u-{tag}", email=f"u-{tag}@{label}.test",
                        password_hash="x", role_id=role.id, is_active=True)
            db.add(user)
            await db.flush()
            ids.append((tenant.id, role.id, user.id))
        await db.commit()
    yield ids
    async with factory() as db:
        for tenant_id, role_id, user_id in ids:
            await db.execute(text("DELETE FROM users WHERE id = :i"), {"i": user_id})
            await db.execute(text("DELETE FROM roles WHERE id = :i"), {"i": role_id})
            await db.execute(text("DELETE FROM tenants WHERE id = :i"), {"i": tenant_id})
        await db.commit()


async def test_app_role_is_not_privileged(app_session_factory):
    async with app_session_factory() as db:
        row = (await db.execute(text(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"
        ))).one()
    assert tuple(row) == (False, False)


@pytest.mark.parametrize("statement", ["SELECT * FROM auth_token_redemptions",
                                       "DELETE FROM auth_token_redemptions"])
async def test_app_role_cannot_access_token_registry(app_session_factory, statement):
    async with app_session_factory() as db:
        with pytest.raises(DBAPIError, match="permission denied"):
            await db.execute(text(statement))
        await db.rollback()


async def test_unfiltered_query_sees_only_current_tenant(app_session_factory, two_tenants):
    (a_tenant, _, a_user), (b_tenant, _, b_user) = two_tenants
    with tenant_scope(a_tenant):
        async with app_session_factory() as db:
            # Deliberately no tenant filter: RLS alone must scope this.
            seen = set((await db.execute(select(User.id))).scalars())
            tenants = set((await db.execute(select(Tenant.id))).scalars())
            await db.commit()
            # A new transaction after commit is still scoped (chunk 1.3).
            after_commit = set((await db.execute(select(User.id))).scalars())
    assert a_user in seen and b_user not in seen
    assert tenants == {a_tenant}
    assert after_commit == seen


async def test_no_tenant_context_sees_nothing(app_session_factory, two_tenants):
    with tenant_scope(None):
        async with app_session_factory() as db:
            users = (await db.execute(select(func.count()).select_from(User))).scalar()
            tenants = (await db.execute(select(func.count()).select_from(Tenant))).scalar()
    assert (users, tenants) == (0, 0)


async def test_cross_tenant_update_touches_nothing(app_session_factory, two_tenants):
    (a_tenant, _, _), (_, _, b_user) = two_tenants
    with tenant_scope(a_tenant):
        async with app_session_factory() as db:
            result = await db.execute(
                text("UPDATE users SET is_active = false WHERE id = :i"), {"i": b_user})
            await db.rollback()
    assert result.rowcount == 0


@pytest.mark.parametrize("has_context", [True, False])
async def test_insert_outside_context_is_denied(app_session_factory, two_tenants, has_context):
    (a_tenant, _, _), (b_tenant, b_role, _) = two_tenants
    tag = uuid.uuid4().hex
    with tenant_scope(a_tenant if has_context else None):
        async with app_session_factory() as db:
            with pytest.raises(DBAPIError, match="row-level security"):
                await db.execute(text(
                    "INSERT INTO users (id, tenant_id, username, email, password_hash, role_id) "
                    "VALUES (:id, :tenant, :name, :email, 'unusable', :role)"
                ), {"id": uuid.uuid4(), "tenant": b_tenant, "name": tag,
                    "email": f"{tag}@rls.test", "role": b_role})
            await db.rollback()


async def test_cannot_move_own_row_to_another_tenant(app_session_factory, two_tenants):
    (a_tenant, _, a_user), (b_tenant, _, _) = two_tenants
    with tenant_scope(a_tenant):
        async with app_session_factory() as db:
            with pytest.raises(DBAPIError, match="row-level security"):
                await db.execute(text("UPDATE users SET tenant_id = :tenant WHERE id = :id"),
                                 {"tenant": b_tenant, "id": a_user})
            await db.rollback()


async def test_startup_guard_rejects_privileged_app_role(monkeypatch, db_engine):
    """DATABASE_URL as a superuser must stop the API from starting."""
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(database, "engine", db_engine)        # superuser
    monkeypatch.setattr(database, "system_engine", db_engine)
    with pytest.raises(RuntimeError, match="DATABASE_URL connects as a superuser"):
        await database.verify_db_roles()


async def test_startup_guard_rejects_unprivileged_system_role(monkeypatch):
    """SYSTEM_DATABASE_URL without BYPASSRLS would leave login seeing nothing."""
    app_engine = create_async_engine(APP_URL, poolclass=NullPool)
    try:
        monkeypatch.setattr(settings, "ENVIRONMENT", "production")
        monkeypatch.setattr(database, "engine", app_engine)
        monkeypatch.setattr(database, "system_engine", app_engine)
        with pytest.raises(RuntimeError, match="SYSTEM_DATABASE_URL must connect"):
            await database.verify_db_roles()
    finally:
        await app_engine.dispose()


async def test_startup_guard_accepts_correct_split(monkeypatch, db_engine):
    app_engine = create_async_engine(APP_URL, poolclass=NullPool)
    try:
        monkeypatch.setattr(settings, "ENVIRONMENT", "production")
        monkeypatch.setattr(database, "engine", app_engine)
        monkeypatch.setattr(database, "system_engine", db_engine)
        await database.verify_db_roles()
    finally:
        await app_engine.dispose()
