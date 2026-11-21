# ============================================================
# OPSYN — tests/integration/test_tenant_sweep_db.py
# Chunk 6.1: the tenant boundary, swept over the whole schema rather than table by table.
#   - every table with a tenant_id (public and fc_inbox) has row-level security enabled AND forced, and a policy that
#     filters both reads and writes on app.tenant_id -- a new table that forgets any of it fails here
#   - the tables without a tenant_id are a reviewed list, each with why it is safe; a new one fails here until reviewed
#   - as the application role (opsyn_app): with no tenant set, every tenant table reads empty; with tenant A set, each
#     reads exactly tenant A's rows (compared with the superuser's count) -- whatever rows the database holds
# The catalogue checks need only the migrated test database; the role checks need OPSYN_TEST_APP_DATABASE_URL.
# ============================================================

import os

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.context import tenant_scope

APP_URL = os.environ.get("OPSYN_TEST_APP_DATABASE_URL")
SCHEMAS = ("public", "fc_inbox")

# Tables without a tenant_id, each reviewed (chunk 6.1). Child rows are reached only through a parent that has one.
NO_TENANT_COLUMN = {
    "public.alembic_version": "migration bookkeeping, no tenant data",
    "public.spatial_ref_sys": "PostGIS reference data, no tenant data",
    "public.tenants": "the tenants themselves (RLS on id = app.tenant_id)",
    "public.feature_permissions": "the global catalogue of permission keys, no tenant data",
    "public.auth_token_redemptions": "single-use token registry; the application role has no access at all (0108)",
    "public._rls_policy_backup_0107": "a migration's backup of policy definitions, no tenant data",
    "public.task_comments": "child of tasks: read and written only through a task of the caller's tenant",
    "public.task_audit_entries": "child of tasks: read only through a task of the caller's tenant",
    "public.task_dependencies": "child of tasks: both ends are tasks of the caller's tenant",
    "public.task_tags": "child of tasks: read and written only through a task of the caller's tenant",
    "public.project_pipeline_stages": "child of projects: reached through a project of the caller's tenant",
    "public.project_stage_comments": "child of projects: reached through a project of the caller's tenant",
    "public.pipeline_template_stages": "child of pipeline templates: reached through a template of the caller's tenant",
    "public.dept_workflow_edges": "child of departments: reached through a department of the caller's tenant",
    "public.user_role_history": "child of users: reached through a user of the caller's tenant",
}

TENANT_TABLES = """
    SELECT n.nspname AS schema, c.relname AS name, c.relrowsecurity AS rls, c.relforcerowsecurity AS forced,
           coalesce(bool_or(coalesce(pg_get_expr(p.polqual, p.polrelid), '') LIKE '%app.tenant_id%'), false) AS reads,
           coalesce(bool_or(coalesce(pg_get_expr(p.polwithcheck, p.polrelid), pg_get_expr(p.polqual, p.polrelid), '')
                            LIKE '%app.tenant_id%' AND p.polcmd IN ('*', 'a')), false) AS writes
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
    LEFT JOIN pg_policy p ON p.polrelid = c.oid
    WHERE n.nspname = ANY(:schemas) AND c.relkind IN ('r', 'p')
      AND EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid AND a.attname = 'tenant_id' AND NOT a.attisdropped)
    GROUP BY n.nspname, c.relname, c.relrowsecurity, c.relforcerowsecurity
    ORDER BY 1, 2
"""


async def _tenant_tables(engine):
    async with engine.connect() as conn:
        return (await conn.execute(text(TENANT_TABLES), {"schemas": list(SCHEMAS)})).all()


async def test_every_tenant_table_is_forced_rls_on_reads_and_writes(db_engine):
    rows = await _tenant_tables(db_engine)
    assert len(rows) > 100                                       # the sweep is looking at the real schema
    gaps = [f"{r.schema}.{r.name}: " + ", ".join(w for w, ok in (("RLS off", r.rls), ("not forced", r.forced),
                                                               ("reads not filtered", r.reads),
                                                               ("writes not filtered", r.writes)) if not ok)
            for r in rows if not (r.rls and r.forced and r.reads and r.writes)]
    assert gaps == [], "Tenant tables without a complete tenant policy:\n" + "\n".join(gaps)


async def test_tables_without_a_tenant_column_are_the_reviewed_ones(db_engine):
    async with db_engine.connect() as conn:
        found = set((await conn.execute(text("""
            SELECT n.nspname || '.' || c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = ANY(:schemas) AND c.relkind IN ('r', 'p')
              AND NOT EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid AND a.attname = 'tenant_id'
                              AND NOT a.attisdropped)
        """), {"schemas": list(SCHEMAS)})).scalars())
    unreviewed = sorted(found - set(NO_TENANT_COLUMN))
    assert unreviewed == [], ("Tables with no tenant_id that nobody has reviewed (add a tenant_id with RLS, or review "
                              "and list them in NO_TENANT_COLUMN with why they are safe): " + ", ".join(unreviewed))


@pytest.mark.skipif(not APP_URL, reason="OPSYN_TEST_APP_DATABASE_URL not set")
async def test_the_application_role_sees_nothing_without_a_tenant_and_only_its_own_with_one(db_engine):
    tables = [f'"{r.schema}"."{r.name}"' for r in await _tenant_tables(db_engine)]
    async with db_engine.connect() as conn:                        # the superuser's view: every tenant's rows
        tenant = (await conn.execute(text("SELECT tenant_id FROM users GROUP BY 1 ORDER BY count(*) DESC LIMIT 1"))).scalar()
        truth = {}
        for t in tables:
            truth[t] = (await conn.execute(text(f"SELECT count(*), count(*) FILTER (WHERE tenant_id = :t) FROM {t}"),
                                           {"t": tenant})).one()
    app = create_async_engine(APP_URL, poolclass=NullPool)
    factory = async_sessionmaker(app, class_=AsyncSession, expire_on_commit=False)
    leaks, no_access, checked = [], [], 0
    try:
        for scope, want in ((None, lambda t: 0), (tenant, lambda t: truth[t][1])):
            with tenant_scope(scope):
                async with factory() as db:
                    for t in tables:
                        try:
                            async with db.begin_nested():
                                seen = (await db.execute(text(f"SELECT count(*) FROM {t}"))).scalar()
                        except DBAPIError as exc:
                            if "permission denied" in str(exc):
                                no_access.append(t)             # the role can't read it at all: nothing to leak
                                continue
                            raise
                        checked += 1
                        if seen != want(t):
                            leaks.append(f"{t} with tenant {scope}: sees {seen}, should see {want(t)} "
                                         f"(holds {truth[t][0]})")
    finally:
        await app.dispose()
    assert leaks == [], "\n".join(leaks)
    assert checked + len(no_access) == 2 * len(tables)          # both passes covered every tenant table
