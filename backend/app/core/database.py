# ============================================================
# OPSYN DATABASE — app/core/database.py
# Async SQLAlchemy engine, session factory, Base, get_db()
# Tenant isolation: every transaction gets app.tenant_id from
# tenant_id_ctx (set by TenantMiddleware per request).
# ============================================================

from sqlalchemy.ext.asyncio import (
    create_async_engine,
    AsyncSession,
    async_sessionmaker,
)
from sqlalchemy.orm import DeclarativeBase, Session
from sqlalchemy import event, text

from app.core.config import settings


# ── Declarative base (all ORM models extend this) ────────────
class Base(DeclarativeBase):
    pass


# ── Async engine ─────────────────────────────────────────────
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
)

# ── Session factory ───────────────────────────────────────────
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)

# ── System engine (privileged, BYPASSRLS) ─────────────────────
# Only for work that crosses tenants on purpose. Every use is an explicit
# get_system_db()/SystemSessionLocal() call, so a grep finds all of them.
system_engine = (
    create_async_engine(settings.SYSTEM_DB_URL, echo=settings.DEBUG,
                        pool_size=5, max_overflow=5, pool_pre_ping=True)
    if settings.SYSTEM_DB_URL != settings.DATABASE_URL else engine
)

SystemSessionLocal = async_sessionmaker(
    system_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


# ── Tenant context for Row Level Security ─────────────────────
# app.tenant_id is transaction-local, so it is applied every time a
# transaction begins rather than once per session: services commit mid-request,
# and a once-per-session SET LOCAL left everything after the first commit
# unscoped. Listening on Session covers every session in the process (request,
# event handler, task), and the value is always written -- '' when there is no
# tenant -- so nothing can depend on what a pooled connection last held.
@event.listens_for(Session, "after_begin")
def _apply_tenant_context(session, transaction, connection) -> None:
    from app.core.context import tenant_id_ctx
    tenant_id = tenant_id_ctx.get()
    connection.execute(
        text("SELECT set_config('app.tenant_id', :tid, true)"),
        {"tid": str(tenant_id) if tenant_id else ""},
    )


async def set_tenant_context(session: AsyncSession, tenant_id) -> None:
    """
    Scope `session` to `tenant_id` from here on, including the transaction
    already in progress. For unauthenticated entry points (webhooks) that learn
    the tenant from the request itself; setting tenant_id_ctx alone would only
    take effect at the next transaction.
    """
    from app.core.context import tenant_id_ctx
    tenant_id_ctx.set(tenant_id)
    await session.execute(
        text("SELECT set_config('app.tenant_id', :tid, true)"),
        {"tid": str(tenant_id) if tenant_id else ""},
    )


# ── FastAPI dependencies ──────────────────────────────────────
async def _session_scope(factory):
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def get_db():
    """
    Yields an async database session. Tenant RLS context comes from
    tenant_id_ctx (set by TenantMiddleware) via _apply_tenant_context.
    """
    async for session in _session_scope(AsyncSessionLocal):
        yield session


async def get_system_db():
    """
    Yields a session on the privileged system role, which bypasses RLS.
    Only for endpoints that must work before a tenant is known (login,
    token refresh, account activation, password reset, registration).
    """
    async for session in _session_scope(SystemSessionLocal):
        yield session


# ── Startup guard ─────────────────────────────────────────────
async def verify_db_roles() -> None:
    """
    Refuse to start with a role setup that silently disables tenant isolation:
    the application role must not bypass RLS, and the system role must (or
    login and background jobs would see nothing). ENVIRONMENT=testing is
    exempt because the test harness connects as a superuser on purpose.
    """
    query = text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
    async with engine.connect() as conn:
        app_bypasses = (await conn.execute(query)).scalar()
    async with system_engine.connect() as conn:
        system_bypasses = (await conn.execute(query)).scalar()

    if settings.ENVIRONMENT == "testing":
        return
    if app_bypasses:
        raise RuntimeError(
            "DATABASE_URL connects as a superuser or BYPASSRLS role, which disables "
            "row-level security for every API query. Point it at the restricted "
            "application role (opsyn_app) and put the owner role in SYSTEM_DATABASE_URL."
        )
    if not system_bypasses:
        raise RuntimeError(
            "SYSTEM_DATABASE_URL must connect as a role with BYPASSRLS (or superuser); "
            "login, registration and background jobs cannot work without it."
        )


# ── Health ping ───────────────────────────────────────────────
async def ping_db() -> bool:
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
