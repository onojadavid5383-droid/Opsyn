"""Opt-in pytest mutation checks for chunk 3.6. ONLY the disposable opsyn_gis_test database is accepted.

Run with -p scripts.handover_red_checks and HANDOVER_RED_MODE=retries|stale|visibility|rls.
Never imported by the app or normal CI. Mutations are restored by pytest; RLS is restored in finally.
"""
import os
from types import SimpleNamespace

import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.deployment import service

if os.environ.get("ENVIRONMENT") != "testing" or not os.environ.get("NETWORK_GIS_DB_URL", "").endswith("/opsyn_gis_test"):
    raise RuntimeError("Handover mutations require ENVIRONMENT=testing and the disposable opsyn_gis_test database")


@pytest_asyncio.fixture(autouse=True, loop_scope="module")
async def mutate_handover_guard(prepared, request, monkeypatch):
    engine, designs, admin, _ = prepared
    async with AsyncSession(engine) as db:
        assert (await db.execute(text("SELECT current_database()"))).scalar_one() == "opsyn_gis_test"
    mode = os.environ["HANDOVER_RED_MODE"]
    if mode == "retries":
        real_open = service.open_deployment

        async def forget_result(db, design_id):
            row = await real_open(db, design_id)
            return SimpleNamespace(**{**row._mapping, "status": "ACCEPTED"}) if row and row.status == "PROMOTED" else row

        monkeypatch.setattr(service, "open_deployment", forget_result)
    elif mode == "stale":
        async def ignore_staleness(*args):
            return None
        monkeypatch.setattr(service, "_require_reused_assets", ignore_staleness)
        monkeypatch.setattr(service, "APPLY_MODIFY_SQL", service.APPLY_MODIFY_SQL.replace(
            "AND a.updated_at IS NOT DISTINCT FROM r.base_updated_at", ""))
    elif mode == "visibility":
        real_promote = service.promote

        async def publish_before_caller_commits(db, *args):
            result = await real_promote(db, *args)
            await db.commit()
            return result

        monkeypatch.setattr(service, "promote", publish_before_caller_commits)
    elif mode == "rls":
        from app.modules.design.service import load_design
        from scripts.seed_fttx_reference import TENANT_A
        async with AsyncSession(engine, expire_on_commit=False) as db:
            await service.promote(db, TENANT_A, admin, await load_design(db, TENANT_A, str(designs[0])))
            await db.commit()
        async with AsyncSession(engine) as db:
            for table in ("handover_batches", "handover_outbox"):
                await db.execute(text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"))
            await db.commit()
    else:
        raise AssertionError("Unknown red-check mode")
    try:
        yield
    finally:
        if mode == "rls":
            async with AsyncSession(engine) as db:
                for table in ("handover_batches", "handover_outbox"):
                    await db.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
                    await db.execute(text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
                await db.commit()
