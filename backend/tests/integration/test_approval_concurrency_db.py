# ============================================================
# OPSYN — tests/integration/test_approval_concurrency_db.py
# Chunk 1.2 against real PostGIS:
#   - two reviewers deciding the SAME step at the same moment (two real
#     connections): exactly one decision lands, the other gets 409
#   - a decision on a request whose design version is no longer current
#     (the design was reopened) is refused (409) and changes nothing
#   - reopening withdraws the superseded version's pending BOQ request, so the
#     next approved version's BOQ can be submitted (chunk 3.7: it used to stay
#     PENDING forever and the resubmission failed with a unique-constraint 500)
# The concurrency case needs committed data visible to both connections:
# it builds its own project and design and deletes them afterwards.
# ============================================================

import asyncio
import os
import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.design import operations, service
from app.modules.design.schemas import DesignCreate
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
PROJECT = uuid.UUID("0c000000-0000-4000-8000-0000000000c2")


async def _design_under_review(db, name: str) -> tuple[uuid.UUID, str]:
    """A small hand-built design (FDT, FAT, box-to-box cable), submitted for review. → (design id, request id)."""
    eng = await ref.person(db, ref.ENGINEER)
    await db.execute(text("""
        INSERT INTO projects (id, tenant_id, name, project_type, pipeline_status, auto_generated, updated_at)
        VALUES (:p, :t, 'Approval concurrency test project', 'internal', 'not_started', false, now()) ON CONFLICT (id) DO NOTHING
    """), {"p": PROJECT, "t": T})
    out = await service.create_design(db, T, eng, str(PROJECT), DesignCreate(name=name))
    d = await service.load_design(db, T, out.id)
    op = lambda **b: operations.apply_operation(db, T, eng, d, b)  # noqa: E731
    fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=ref.X0 + 0.0003, lat=ref.Y0 + ref.D + 0.00004))["operation"]["asset_id"]
    fat = (await op(op="ADD_ASSET", asset_type="FAT", lng=ref.X0 + 0.0009, lat=ref.Y0 + ref.D + 0.00004))["operation"]["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
    r = await approval.submit_design(db, T, eng, await service.load_design(db, T, out.id), None)
    return uuid.UUID(out.id), r["id"]


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def engine():
    e = create_async_engine(DB_URL)
    yield e
    await e.dispose()


async def test_two_simultaneous_decisions_on_one_step_only_one_lands(engine):
    async with AsyncSession(engine, expire_on_commit=False) as setup:
        design_id, request_id = await _design_under_review(setup, "Concurrency " + uuid.uuid4().hex[:6])
        admin = await ref.person(setup, ref.ADMIN)
        await setup.commit()
    try:
        async def reviewer() -> str:
            async with AsyncSession(engine, expire_on_commit=False) as s:
                try:
                    await approval.decide(s, T, admin, request_id, "APPROVE", None, step_no=1)
                    await s.commit()
                    return "decided"
                except HTTPException as exc:
                    await s.rollback()
                    return f"{exc.status_code}"

        # return_exceptions: both reviewers finish before any assertion or cleanup runs
        results = await asyncio.gather(reviewer(), reviewer(), return_exceptions=True)
        unexpected = [r for r in results if isinstance(r, BaseException)]
        assert not unexpected, unexpected
        outcomes = sorted(results)
        assert outcomes == ["409", "decided"], outcomes

        async with AsyncSession(engine) as check:
            steps = (await check.execute(text("""
                SELECT s.step_no, s.status FROM approval_steps s JOIN approval_requests r ON r.id = s.request_id
                WHERE r.id = :r ORDER BY s.step_no
            """), {"r": uuid.UUID(request_id)})).all()
            assert [(s.step_no, s.status) for s in steps] == [(1, "APPROVED"), (2, "PENDING")]
    finally:
        async with AsyncSession(engine) as cleanup:
            # Only the design: the fixed test project is reused (ON CONFLICT DO NOTHING) and the approval
            # workflow's notifications reference it, so deleting it would fail and roll this cleanup back
            await cleanup.execute(text("DELETE FROM designs WHERE id = :d"), {"d": design_id})
            await cleanup.commit()


async def test_a_request_for_an_earlier_version_is_refused(engine):
    async with engine.connect() as conn:
        trans = await conn.begin()
        db = AsyncSession(bind=conn, expire_on_commit=False)
        try:
            eng, admin = await ref.person(db, ref.ENGINEER), await ref.person(db, ref.ADMIN)
            design_id, request_id = await _design_under_review(db, "Stale request")
            for _ in range(2):
                await approval.decide(db, T, admin, request_id, "APPROVE", None)
            boq = await approval.submit_boq(db, T, eng, await service.load_design(db, T, str(design_id)), None)
            await approval.reopen(db, T, eng, await service.load_design(db, T, str(design_id)))   # a new current version
            with pytest.raises(HTTPException) as exc:
                await approval.decide(db, T, admin, boq["id"], "APPROVE", None)
            assert exc.value.status_code == 409, exc.value.detail
            status_ = (await db.execute(text("SELECT status FROM approval_requests WHERE id = :r"),
                                        {"r": uuid.UUID(boq["id"])})).scalar_one()
            assert status_ == "WITHDRAWN"                                  # superseded by the reopen, never approved
            baseline = (await db.execute(text("SELECT boq_status FROM project_boq WHERE approval_request_id = :r"),
                                         {"r": uuid.UUID(boq["id"])})).scalar_one()
            assert baseline == "withdrawn"
            # the next approved version's BOQ can be submitted and decided
            d = await service.load_design(db, T, str(design_id))
            again = await approval.submit_design(db, T, eng, d, "after reopening")
            for _ in range(2):
                await approval.decide(db, T, admin, again["id"], "APPROVE", None)
            boq2 = await approval.submit_boq(db, T, eng, await service.load_design(db, T, str(design_id)), None)
            for _ in range(2):
                await approval.decide(db, T, admin, boq2["id"], "APPROVE", None)
            assert (await approval.gate(db, T, await service.load_design(db, T, str(design_id))))["boq"] == "APPROVED"
        finally:
            await db.close()
            await trans.rollback()
